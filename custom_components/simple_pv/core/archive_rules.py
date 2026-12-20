"""Rules of the learning archive, free of Home Assistant (agreed 20 Dec 2026).

The archive keeps only what changed: a forecast slot that has the same values
as in the previous snapshot, a device that stays at home or a household count
that stays the same is not written again.

- ``changed_values``: which keys of a snapshot differ from what is known.
- ``SlotActuals``: measured PV per 30-minute slot with flags that exclude the
  slot from learning (curtailed, outage, snow on the modules).
- ``Presence``: arrivals and departures; absences shorter than 30 minutes are
  Wi-Fi drop-outs and are not recorded.
- ``GuestBook``: which Wi-Fi devices belong to guests, the estimated number of
  guests and the number the user confirmed.
"""

from __future__ import annotations

import math
from collections.abc import Hashable, Iterable, Mapping
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import IntFlag, StrEnum
from typing import Any

# ------------------------------------------------------------------ changes


def changed_values[K: Hashable, V](
    known: Mapping[K, V], snapshot: Mapping[K, V]
) -> dict[K, V]:
    """Return the entries of ``snapshot`` that are new or differ from ``known``."""
    return {k: v for k, v in snapshot.items() if k not in known or known[k] != v}


def rounded(value: float | None, digits: int = 3) -> float | None:
    """Round a measured or forecast value; None and non-finite stay None."""
    if value is None or not math.isfinite(value):
        return None
    return round(value, digits)


# ------------------------------------------------------------- PV actuals


class SlotFlag(IntFlag):
    """Why a slot must not be used for learning."""

    NONE = 0
    CURTAILED = 1  # battery full and feed-in limit reached, or PV at its maximum
    OUTAGE = 2  # PV sensor unavailable or frozen
    SNOW = 4  # modules probably covered with snow


# Feed-in counts as "at the limit" from 50 W below it (agreed 20 Dec 2026)
LIMIT_TOLERANCE_KW = 0.05
# PV counts as "at its maximum" from 98 % of the max. PV power
PV_MAX_SHARE = 0.98
# A PV value that does not change for 2 hours while PV is forecast is frozen
FROZEN_AFTER = timedelta(hours=2)
# The forecast must be at least this high for a slot to count as frozen/snow
DAYLIGHT_KW = 0.2
SNOW_MIN_FORECAST_KW = 1.0
SNOW_START_SHARE = 0.2
SNOW_END_SHARE = 0.6
SNOW_MAX_TEMP_C = 1.0
SNOW_MEMORY = timedelta(hours=48)
SNOW_CONDITIONS = frozenset({"snowy", "snowy-rainy", "snow", "sleet"})


def is_curtailed(
    soc: float | None,
    full_soc: float,
    export_kw: float | None,
    feed_in_limit_kw: float | None,
    pv_kw: float | None,
    pv_max_kw: float,
) -> bool:
    """Return whether PV is limited by a full battery or the system maximum."""
    if pv_kw is not None and pv_kw >= pv_max_kw * PV_MAX_SHARE:
        return True
    if feed_in_limit_kw is None or soc is None or soc < full_soc:
        return False
    return export_kw is not None and export_kw >= feed_in_limit_kw - LIMIT_TOLERANCE_KW


@dataclass
class SlotRow:
    """Means of one 30-minute slot; None = no valid minute."""

    start: datetime
    pv_kw: float | None
    export_kw: float | None
    soc: float | None
    flags: SlotFlag


@dataclass
class SlotActuals:
    """Collect one value per minute and close a row at each slot boundary."""

    start: datetime | None = None
    pv: list[float] = field(default_factory=list)
    export: list[float] = field(default_factory=list)
    soc: list[float] = field(default_factory=list)
    minutes: int = 0
    missing_pv: int = 0
    flags: SlotFlag = SlotFlag.NONE
    last_pv: float | None = None
    pv_since: datetime | None = None
    snow_seen: datetime | None = None
    snow_cover: bool = False

    @staticmethod
    def slot_of(now: datetime) -> datetime:
        """Start of the 30-minute slot that contains ``now``."""
        return now.replace(minute=0 if now.minute < 30 else 30, second=0, microsecond=0)

    def add(
        self,
        now: datetime,
        *,
        pv_kw: float | None,
        export_kw: float | None,
        soc: float | None,
        forecast_kw: float | None,
        curtailed: bool,
        condition: str | None = None,
        temperature_c: float | None = None,
    ) -> SlotRow | None:
        """Add the values of this minute; return the finished row of a past slot."""
        finished: SlotRow | None = None
        slot = self.slot_of(now)
        if self.start is not None and slot != self.start:
            finished = self._close()
        if self.start != slot:
            self._reset(slot)
        self.minutes += 1
        if pv_kw is None:
            self.missing_pv += 1
        else:
            self.pv.append(pv_kw)
            if pv_kw != self.last_pv:
                self.last_pv, self.pv_since = pv_kw, now
        if export_kw is not None:
            self.export.append(export_kw)
        if soc is not None:
            self.soc.append(soc)
        if curtailed:
            self.flags |= SlotFlag.CURTAILED
        daylight = forecast_kw is not None and forecast_kw >= DAYLIGHT_KW
        frozen = (
            daylight
            and pv_kw is not None
            and self.pv_since is not None
            and now - self.pv_since >= FROZEN_AFTER
        )
        if frozen:
            self.flags |= SlotFlag.OUTAGE
        self._snow(now, pv_kw, forecast_kw, condition, temperature_c)
        if self.snow_cover:
            self.flags |= SlotFlag.SNOW
        return finished

    def _snow(
        self,
        now: datetime,
        pv_kw: float | None,
        forecast_kw: float | None,
        condition: str | None,
        temperature_c: float | None,
    ) -> None:
        """Snow cover starts after snowfall below 1 °C and a weak yield.

        It ends as soon as PV reaches 60 % of the forecast again.
        """
        cold = temperature_c is None or temperature_c < SNOW_MAX_TEMP_C
        if condition in SNOW_CONDITIONS and cold:
            self.snow_seen = now
        if pv_kw is None or forecast_kw is None or forecast_kw < SNOW_MIN_FORECAST_KW:
            return
        share = pv_kw / forecast_kw
        if self.snow_cover:
            if share > SNOW_END_SHARE:
                self.snow_cover = False
            return
        recent = self.snow_seen is not None and now - self.snow_seen <= SNOW_MEMORY
        if recent and share < SNOW_START_SHARE:
            self.snow_cover = True

    def _reset(self, slot: datetime) -> None:
        self.start = slot
        self.pv, self.export, self.soc = [], [], []
        self.minutes = self.missing_pv = 0
        self.flags = SlotFlag.NONE

    def _close(self) -> SlotRow:
        assert self.start is not None
        flags = self.flags
        if self.minutes and self.missing_pv * 2 > self.minutes:
            flags |= SlotFlag.OUTAGE
        return SlotRow(
            start=self.start,
            pv_kw=_mean(self.pv),
            export_kw=_mean(self.export),
            soc=_mean(self.soc, 1),
            flags=flags,
        )


def _mean(values: list[float], digits: int = 3) -> float | None:
    return round(sum(values) / len(values), digits) if values else None


# -------------------------------------------------------------- presence

# Absences shorter than this are Wi-Fi drop-outs (agreed 20 Dec 2026)
DROP_OUT = timedelta(minutes=30)


@dataclass
class Presence:
    """Debounced home/away state of one person or device."""

    home: bool | None = None
    away_since: datetime | None = None

    def update(self, home: bool, now: datetime) -> tuple[datetime, bool] | None:
        """Return (time, home) when the debounced state changes, else None.

        Arrivals count at once. A departure counts only after 30 minutes away;
        it is recorded with the time the device left.
        """
        if self.home is None:
            self.home = home
            return now, home
        if home:
            self.away_since = None
            if not self.home:
                self.home = True
                return now, True
            return None
        if not self.home:
            return None
        if self.away_since is None:
            self.away_since = now
        if now - self.away_since >= DROP_OUT:
            left, self.away_since, self.home = self.away_since, None, False
            return left, False
        return None


# ------------------------------------------------------------------ guests

# A guest's visit lasts at most 4 days and ends after 10 days away
GUEST_MAX_VISIT = timedelta(days=4)
VISIT_GAP = timedelta(days=10)
# A confirmed number falls back to the estimate when no guest device has been
# home for 12 hours
CONFIRMED_HOLD = timedelta(hours=12)
HINT_INTERVAL = timedelta(days=1)
DEFAULT_DEVICES_PER_GUEST = 1.5
LEARN_RATE = 0.2


class DeviceStatus(StrEnum):
    """Role of a Wi-Fi device."""

    GUEST = "guest"
    PERMANENT = "permanent"


@dataclass
class Device:
    """What the guest book knows about one Wi-Fi device."""

    status: DeviceStatus
    first_seen: datetime
    visit_start: datetime
    last_seen: datetime
    home: bool = False
    confirmed: bool = False

    def as_dict(self) -> dict[str, Any]:
        """Return a JSON-friendly copy."""
        return {
            "status": self.status.value,
            "first_seen": self.first_seen.isoformat(),
            "visit_start": self.visit_start.isoformat(),
            "last_seen": self.last_seen.isoformat(),
            "home": self.home,
            "confirmed": self.confirmed,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> Device:
        """Restore from ``as_dict``."""
        return cls(
            status=DeviceStatus(data["status"]),
            first_seen=datetime.fromisoformat(data["first_seen"]),
            visit_start=datetime.fromisoformat(data["visit_start"]),
            last_seen=datetime.fromisoformat(data["last_seen"]),
            home=bool(data["home"]),
            confirmed=bool(data["confirmed"]),
        )


@dataclass
class GuestBook:
    """Guest devices, estimated and confirmed number of guests."""

    devices: dict[str, Device] = field(default_factory=dict)
    devices_per_guest: float = DEFAULT_DEVICES_PER_GUEST
    confirmed: int | None = None
    confirmed_at: datetime | None = None
    guests_last_home: datetime | None = None
    last_hint: datetime | None = None
    hinted_devices: frozenset[str] = frozenset()

    def baseline(self, device_ids: Iterable[str], now: datetime) -> None:
        """First start: every device known so far belongs to the household."""
        for device_id in device_ids:
            self.devices.setdefault(
                device_id,
                Device(DeviceStatus.PERMANENT, now, now, now),
            )

    def update(self, device_id: str, home: bool, now: datetime) -> None:
        """Take over the debounced state of one device."""
        device = self.devices.get(device_id)
        if device is None:
            # an unknown device counts as a guest until its visit decides
            device = Device(DeviceStatus.GUEST, now, now, now)
            self.devices[device_id] = device
        elif home and not device.home and now - device.last_seen >= VISIT_GAP:
            device.visit_start, device.confirmed = now, False
        if device.home and not home and device.status is DeviceStatus.GUEST:
            self.guests_last_home = now
        device.home = home
        if home:
            device.last_seen = now

    def tick(self, now: datetime) -> None:
        """Advance the rules once a minute."""
        for device in self.devices.values():
            if device.home:
                device.last_seen = now
            long_visit = now - device.visit_start > GUEST_MAX_VISIT
            if (
                device.status is DeviceStatus.GUEST
                and device.home
                and long_visit
                and not device.confirmed
            ):
                device.status = DeviceStatus.PERMANENT
        if self.guest_devices_home():
            self.guests_last_home = now
        if self.confirmed is not None:
            since = max(
                t for t in (self.confirmed_at, self.guests_last_home) if t is not None
            )
            if not self.guest_devices_home() and now - since >= CONFIRMED_HOLD:
                self.confirmed, self.confirmed_at = None, None

    def guest_devices_home(self) -> list[str]:
        """IDs of the guest devices at home now."""
        return sorted(
            k
            for k, d in self.devices.items()
            if d.home and d.status is DeviceStatus.GUEST
        )

    @property
    def estimated(self) -> int:
        """Guest devices divided by the learned devices per guest, rounded."""
        count = len(self.guest_devices_home())
        if not count:
            return 0
        return max(1, round(count / self.devices_per_guest))

    @property
    def guests(self) -> int:
        """The confirmed number if there is one, else the estimate."""
        return self.estimated if self.confirmed is None else self.confirmed

    def confirm(self, guests: int, now: datetime) -> None:
        """Take over the real number of guests the user entered.

        Confirmed guest devices stay guests for the rest of their visit; a 0
        makes the guest devices at home permanent. The ratio of devices to
        guests is learned from every confirmation above 0.
        """
        home = self.guest_devices_home()
        if guests == 0:
            for device_id in home:
                self.devices[device_id].status = DeviceStatus.PERMANENT
        else:
            for device_id in home:
                self.devices[device_id].confirmed = True
            if home:
                ratio = len(home) / guests
                self.devices_per_guest = round(
                    (1 - LEARN_RATE) * self.devices_per_guest + LEARN_RATE * ratio, 3
                )
        self.confirmed, self.confirmed_at = guests, now
        self.hinted_devices = frozenset(home)

    def hint_due(self, now: datetime) -> bool:
        """Return whether to ask the user to check the number of guests.

        Asks when the guest devices at home changed since the last answer or
        hint and the estimate differs from the number in use, once a day at most.
        """
        home = frozenset(self.guest_devices_home())
        if home == self.hinted_devices:
            return False
        if self.confirmed is not None and self.estimated == self.confirmed:
            return False
        if self.confirmed is None and not home:
            return False
        if self.last_hint is not None and now - self.last_hint < HINT_INTERVAL:
            return False
        self.last_hint, self.hinted_devices = now, home
        return True

    def as_dict(self) -> dict[str, Any]:
        """Return a JSON-friendly copy for storage."""
        return {
            "devices": {k: d.as_dict() for k, d in self.devices.items()},
            "devices_per_guest": self.devices_per_guest,
            "confirmed": self.confirmed,
            "confirmed_at": _iso(self.confirmed_at),
            "guests_last_home": _iso(self.guests_last_home),
            "last_hint": _iso(self.last_hint),
            "hinted_devices": sorted(self.hinted_devices),
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> GuestBook:
        """Restore from ``as_dict``."""
        return cls(
            devices={k: Device.from_dict(v) for k, v in data["devices"].items()},
            devices_per_guest=float(data["devices_per_guest"]),
            confirmed=data["confirmed"],
            confirmed_at=_parse(data["confirmed_at"]),
            guests_last_home=_parse(data["guests_last_home"]),
            last_hint=_parse(data["last_hint"]),
            hinted_devices=frozenset(data["hinted_devices"]),
        )


def _iso(value: datetime | None) -> str | None:
    return None if value is None else value.isoformat()


def _parse(value: str | None) -> datetime | None:
    return None if value is None else datetime.fromisoformat(value)
