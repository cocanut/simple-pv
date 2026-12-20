"""Collect the learning data once a minute and write the changes to the archive.

What is collected (concept of 20 Dec 2026, phase 1):

- A: every new PV forecast snapshot, 30-minute slots for 48 h and day sums for
  day 3 onwards; for Solcast also the undamped values.
- B: hourly weather forecasts for 48 h from a weather entity and, optionally,
  from Bright Sky (DWD, Germany only).
- D: measured PV per 30-minute slot with flags: curtailed, outage, snow.
- G: arrivals and departures of residents and Wi-Fi devices, guests.
- H: SimplePV's own state of charge forecast, every full hour.

Control always comes first: an error here is logged and never stops the
battery forecast or the surplus control. While Home Assistant makes a backup,
writes wait in memory and follow afterwards.
"""

from __future__ import annotations

import asyncio
import hashlib
import logging
from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Any

from homeassistant.components import persistent_notification
from homeassistant.const import STATE_HOME
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.util import dt as dt_util

from .archive_db import ArchiveDb, Quantiles, WeatherRow, encode_weather
from .const import (
    ARCHIVE_FILE,
    BRIGHT_SKY_URL,
    CONF_BRIGHT_SKY,
    CONF_FEED_IN_LIMIT,
    CONF_FORECAST_P50,
    CONF_GRID_EXPORT_POWER,
    CONF_PV_POWER,
    CONF_RESIDENTS,
    CONF_WEATHER,
    CONF_WIFI_PRESENCE,
    DOMAIN,
    Setting,
)
from .core.archive_rules import (
    GuestBook,
    Presence,
    SlotActuals,
    changed_values,
    is_curtailed,
    rounded,
)
from .core.models import ForecastSlot

if TYPE_CHECKING:
    from .coordinator import ForecastData, Problem, SimplePvCoordinator

_LOGGER = logging.getLogger(__name__)

HORIZON = timedelta(hours=48)
STATS_INTERVAL = timedelta(minutes=10)
SAVE_INTERVAL = timedelta(minutes=10)
ALL_AWAY = timedelta(hours=12)
SOLCAST = "solcast_solar"
WIFI_PLATFORM = "fritz"
OWN_SOURCE = "simple_pv"
GUEST_NOTIFICATION = f"{DOMAIN}_guests"

# Hourly weather values kept from a weather entity and from Bright Sky
WEATHER_FIELDS = (
    "condition",
    "temperature",
    "cloud_coverage",
    "precipitation",
    "precipitation_probability",
    "humidity",
    "dew_point",
    "wind_speed",
    "uv_index",
)
# Bright Sky name -> stored name
BRIGHT_SKY_FIELDS = {
    "condition": "condition",
    "temperature": "temperature",
    "cloud_cover": "cloud_coverage",
    "solar": "solar",
    "sunshine": "sunshine",
    "precipitation": "precipitation",
    "precipitation_probability": "precipitation_probability",
    "visibility": "visibility",
    "dew_point": "dew_point",
    "relative_humidity": "humidity",
    "wind_speed": "wind_speed",
}


def archive_path(hass: HomeAssistant) -> Path:
    """Return where the archive file lives."""
    return Path(hass.config.path(*ARCHIVE_FILE))


def _snapshot(
    slots: list[ForecastSlot], start: datetime, end: datetime
) -> dict[datetime, Quantiles]:
    """Slots from ``start`` to ``end`` as UTC times with rounded values."""
    return {
        dt_util.as_utc(s.start): (rounded(s.p10), rounded(s.p50), rounded(s.p90))
        for s in slots
        if start <= s.start < end
    }


def _day_sums(slots: list[ForecastSlot], first_day: Any) -> dict[str, float | None]:
    """Median kWh per local day from ``first_day`` on (days 3 to 7)."""
    sums: dict[str, float] = {}
    for s in slots:
        day = dt_util.as_local(s.start).date()
        if day >= first_day:
            sums[day.isoformat()] = sums.get(day.isoformat(), 0.0) + s.p50 * 0.5
    return {day: rounded(kwh) for day, kwh in sums.items()}


def _weather_value(value: Any) -> Any:
    if isinstance(value, bool) or value is None or isinstance(value, str):
        return value
    if isinstance(value, int | float):
        return rounded(float(value), 2)
    return None


class LearningArchive:
    """Collector of the learning data of one SimplePV entry."""

    def __init__(self, hass: HomeAssistant, coordinator: SimplePvCoordinator) -> None:
        """Prepare; ``async_start`` opens the file."""
        self.hass = hass
        self.coordinator = coordinator
        entry = coordinator.config_entry
        self._salt = entry.entry_id
        self.db = ArchiveDb(archive_path(hass))
        self.enabled = True
        self.away = False
        self.ready = False
        # set by the switch "Collect learning data" once restored
        self.restored = False
        self.stats: dict[str, Any] = {}
        self.book = GuestBook()
        self.residents_home: int | None = None
        self._paused = False
        self._pending: list[Callable[[], Any]] = []
        self._known: dict[tuple[str, str], dict[datetime, Quantiles]] = {}
        self._known_days: dict[tuple[str, str], dict[str, float | None]] = {}
        self._known_weather: dict[str, dict[datetime, WeatherRow]] = {}
        self._own_hour: datetime | None = None
        self._weather_hour: datetime | None = None
        self._current_weather: dict[str, Any] = {}
        self._actuals = SlotActuals()
        self._presence: dict[str, Presence] = {}
        self._all_away_since: datetime | None = None
        self._household: tuple[Any, ...] | None = None
        self._purged_on: Any = None
        self._stats_at: datetime | None = None
        self._saved_at: datetime | None = None
        self._lock = asyncio.Lock()
        self._task: asyncio.Task[None] | None = None
        self._shown: tuple[Any, ...] | None = None

    @property
    def config(self) -> dict[str, Any]:
        """The entry's configuration."""
        return self.coordinator.config

    def subject(self, entity_id: str) -> str:
        """Short hash of an entity: no names or addresses in the archive."""
        return hashlib.sha256(f"{self._salt}:{entity_id}".encode()).hexdigest()[:12]

    # ------------------------------------------------------------ lifecycle

    async def async_start(self) -> None:
        """Open the archive and restore the guest book."""
        try:
            await self.hass.async_add_executor_job(self.db.open)
            stored = await self.hass.async_add_executor_job(
                self.db.get_meta, "guest_book"
            )
            if stored is not None:
                self.book = GuestBook.from_dict(stored)
            elif self.config.get(CONF_WIFI_PRESENCE):
                self.book.baseline(
                    [self.subject(e) for e in self._wifi_trackers()], dt_util.utcnow()
                )
            self.ready = True
        except Exception:
            _LOGGER.exception("Could not open the learning archive")

    async def async_stop(self) -> None:
        """Save the guest book and close the file."""
        if not self.ready:
            return
        if self._task is not None and not self._task.done():
            await asyncio.wait([self._task], timeout=30)
        await self._async_flush()
        await self._async_write(self.db.set_meta, "guest_book", self.book.as_dict())
        await self.hass.async_add_executor_job(self.db.close)
        self.ready = False

    async def async_pause(self) -> None:
        """Backup starts: keep writes in memory from now on."""
        async with self._lock:
            self._paused = True

    async def async_resume(self) -> None:
        """Backup done: write what waited."""
        self._paused = False
        await self._async_flush()

    async def _async_write(self, func: Callable[..., Any], *args: Any) -> None:
        if not self.enabled:
            return
        self._pending.append(lambda: func(*args))
        await self._async_flush()

    async def _async_flush(self) -> None:
        if self._paused or not self.ready:
            return
        async with self._lock:
            while self._pending:
                job = self._pending.pop(0)
                try:
                    await self.hass.async_add_executor_job(job)
                except Exception:
                    _LOGGER.exception("Could not write to the learning archive")

    # ------------------------------------------------------------------ step

    def schedule_step(self, now: datetime, data: ForecastData) -> None:
        """Run this minute's step as a background task, one at a time."""
        if self._task is not None and not self._task.done():
            return
        self._task = self.coordinator.config_entry.async_create_background_task(
            self.hass, self.async_step(now, data), f"{DOMAIN} learning archive"
        )

    async def async_step(self, now: datetime, data: ForecastData) -> None:
        """Collect this minute's data; never raises."""
        if not self.ready or not self.restored:
            return
        utc = dt_util.as_utc(now)
        steps: tuple[Callable[[], Any], ...] = (
            lambda: self._async_forecast(utc, now),
            lambda: self._async_own_forecast(utc, data),
            lambda: self._async_weather(utc),
            lambda: self._async_pv(utc, data),
            lambda: self._async_presence(utc),
            lambda: self._async_upkeep(utc),
        )
        for step in steps:
            try:
                await step()
            except Exception:
                _LOGGER.exception("Learning archive step failed")
        shown = (
            self.residents_home,
            self.book.estimated,
            self.book.guests,
            repr(self.stats),
        )
        if shown != self._shown:
            self._shown = shown
            self.coordinator.async_update_listeners()

    # --------------------------------------------------------------- A: PV

    def _source_name(self) -> str:
        entity_id = self.config.get(CONF_FORECAST_P50, "")
        entry = er.async_get(self.hass).async_get(entity_id)
        return entry.platform if entry is not None else str(entity_id)

    async def _async_known(
        self, source: str, variant: str, since: datetime
    ) -> dict[datetime, Quantiles]:
        key = (source, variant)
        if key not in self._known:
            self._known[key] = await self.hass.async_add_executor_job(
                self.db.latest_slots, source, variant, since
            )
            self._known_days[key] = await self.hass.async_add_executor_job(
                self.db.latest_days, source, variant
            )
        return self._known[key]

    async def _async_store_snapshot(
        self,
        utc: datetime,
        source: str,
        variant: str,
        slots: list[ForecastSlot],
        note: str | None = None,
    ) -> bool:
        """Store the changed slots and day sums; return whether anything changed."""
        start = SlotActuals.slot_of(utc)
        known = await self._async_known(source, variant, start)
        snapshot = _snapshot(slots, start, utc + HORIZON)
        changed = changed_values(known, snapshot)
        first_day = (dt_util.as_local(utc) + timedelta(days=2)).date()
        days = _day_sums(slots, first_day)
        changed_days = changed_values(self._known_days[(source, variant)], days)
        if not changed and not changed_days:
            return False
        known.update(changed)
        self._known_days[(source, variant)].update(changed_days)
        await self._async_write(
            self.db.add_forecast_run,
            utc,
            source,
            variant,
            changed,
            changed_days,
            note,
        )
        return True

    async def _async_forecast(self, utc: datetime, now: datetime) -> None:
        slots = self.coordinator.slots
        if not slots:
            return
        source = self._source_name()
        changed = await self._async_store_snapshot(utc, source, "default", slots)
        if changed and source == SOLCAST:
            undamped = await self._async_undamped(now)
            if undamped:
                await self._async_store_snapshot(utc, source, "undamped", undamped)

    async def _async_undamped(self, now: datetime) -> list[ForecastSlot]:
        """Solcast's forecast without damping, via its query action."""
        if not self.hass.services.has_service(SOLCAST, "query_forecast_data"):
            return []
        from .forecast_source import slots_from_detailed  # noqa: PLC0415

        try:
            response = await self.hass.services.async_call(
                SOLCAST,
                "query_forecast_data",
                {
                    "start_date_time": dt_util.as_utc(now).isoformat(),
                    "end_date_time": dt_util.as_utc(now + HORIZON).isoformat(),
                    "undampened": True,
                },
                blocking=True,
                return_response=True,
            )
        except Exception:
            _LOGGER.debug("Solcast has no undamped forecast", exc_info=True)
            return []
        entries = (response or {}).get("data")
        if not isinstance(entries, list):
            return []
        return slots_from_detailed(e for e in entries if isinstance(e, dict))

    # ----------------------------------------------------- H: own forecast

    async def _async_own_forecast(self, utc: datetime, data: ForecastData) -> None:
        """Every full hour: the state of charge forecast at the full hours.

        Hourly points keep the archive small (agreed 20 Dec 2026: below 30 MB
        a year) and are enough to rate the forecast by lead time.
        """
        hour = utc.replace(minute=0, second=0, microsecond=0)
        if hour == self._own_hour or not data.curve:
            return
        self._own_hour = hour
        known = await self._async_known(OWN_SOURCE, "soc", hour)
        snapshot = {
            when: (rounded(p.p10, 1), rounded(p.p50, 1), rounded(p.p90, 1))
            for p in data.curve
            if (when := dt_util.as_utc(p.time)).minute == 0
            and hour <= when < utc + HORIZON
        }
        changed = changed_values(known, snapshot)
        if changed:
            known.update(changed)
            await self._async_write(
                self.db.add_forecast_run, utc, OWN_SOURCE, "soc", changed, None, None
            )

    # ----------------------------------------------------------- B: weather

    async def _async_weather(self, utc: datetime) -> None:
        hour = utc.replace(minute=0, second=0, microsecond=0)
        if hour == self._weather_hour:
            return
        self._weather_hour = hour
        if entity_id := self.config.get(CONF_WEATHER):
            hours = await self._async_weather_entity(entity_id, hour)
            await self._async_store_weather(utc, entity_id, hours)
            self._current_weather = hours.get(hour, self._current_weather)
        if self.config.get(CONF_BRIGHT_SKY):
            hours = await self._async_bright_sky(hour)
            await self._async_store_weather(utc, "bright_sky", hours)
            if hour in hours:
                self._current_weather = hours[hour]

    async def _async_store_weather(
        self, utc: datetime, source: str, hours: dict[datetime, Any]
    ) -> None:
        if not hours:
            return
        if source not in self._known_weather:
            self._known_weather[source] = await self.hass.async_add_executor_job(
                self.db.latest_weather, source, utc.replace(minute=0, second=0)
            )
        known = self._known_weather[source]
        changed = changed_values(
            known, {hour: encode_weather(values) for hour, values in hours.items()}
        )
        if changed:
            known.update(changed)
            await self._async_write(self.db.add_weather_run, utc, source, changed)

    async def _async_weather_entity(
        self, entity_id: str, hour: datetime
    ) -> dict[datetime, Any]:
        try:
            response = await self.hass.services.async_call(
                "weather",
                "get_forecasts",
                {"entity_id": entity_id, "type": "hourly"},
                blocking=True,
                return_response=True,
            )
        except Exception:
            _LOGGER.debug("No hourly forecast from %s", entity_id, exc_info=True)
            return {}
        forecast = (response or {}).get(entity_id, {})
        entries = forecast.get("forecast") if isinstance(forecast, dict) else None
        return self._hours(entries, "datetime", {f: f for f in WEATHER_FIELDS}, hour)

    async def _async_bright_sky(self, hour: datetime) -> dict[datetime, Any]:
        params = {
            # about 1 km: the nearest DWD station is chosen anyway
            "lat": f"{self.hass.config.latitude:.2f}",
            "lon": f"{self.hass.config.longitude:.2f}",
            "date": hour.isoformat(),
            "last_date": (hour + HORIZON).isoformat(),
            "tz": "UTC",
        }
        try:
            session = async_get_clientsession(self.hass)
            async with asyncio.timeout(30):
                response = await session.get(BRIGHT_SKY_URL, params=params)
                response.raise_for_status()
                body = await response.json()
        except Exception:
            _LOGGER.debug("Bright Sky did not answer", exc_info=True)
            return {}
        entries = body.get("weather") if isinstance(body, dict) else None
        return self._hours(entries, "timestamp", BRIGHT_SKY_FIELDS, hour)

    @staticmethod
    def _hours(
        entries: Any, time_key: str, fields: dict[str, str], hour: datetime
    ) -> dict[datetime, Any]:
        hours: dict[datetime, Any] = {}
        if not isinstance(entries, list):
            return hours
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            when = dt_util.parse_datetime(str(entry.get(time_key, "")))
            if when is None:
                continue
            when = dt_util.as_utc(when)
            if not hour <= when < hour + HORIZON:
                continue
            hours[when] = {
                stored: _weather_value(entry.get(name))
                for name, stored in fields.items()
                if name in entry
            }
        return hours

    # --------------------------------------------------------- D: PV actual

    async def _async_pv(self, utc: datetime, data: ForecastData) -> None:
        if not self.config.get(CONF_PV_POWER):
            return
        c = self.coordinator
        ignored: dict[str, Problem] = {}
        pv = c.power_kw(CONF_PV_POWER, ignored)
        export = c.power_kw(CONF_GRID_EXPORT_POWER, ignored)
        current = SlotActuals.slot_of(utc)
        forecast = next(
            (s.p50 for s in c.slots if dt_util.as_utc(s.start) == current), None
        )
        limit = self.config.get(CONF_FEED_IN_LIMIT)
        curtailed = is_curtailed(
            data.soc,
            float(c.settings[Setting.FULL_SOC]),
            export,
            None if limit is None else float(limit),
            pv,
            float(c.settings[Setting.PV_MAX_POWER]),
        )
        temperature = self._current_weather.get("temperature")
        row = self._actuals.add(
            utc,
            pv_kw=pv,
            export_kw=export,
            soc=data.soc,
            forecast_kw=forecast,
            curtailed=curtailed,
            condition=self._current_weather.get("condition"),
            temperature_c=temperature if isinstance(temperature, float) else None,
        )
        if row is not None:
            await self._async_write(self.db.add_pv_slot, row)

    # ---------------------------------------------------------- G: presence

    def _wifi_trackers(self) -> list[str]:
        registry = er.async_get(self.hass)
        return sorted(
            e.entity_id
            for e in registry.entities.values()
            if e.platform == WIFI_PLATFORM and e.domain == "device_tracker"
        )

    def _home(self, entity_id: str) -> bool | None:
        state = self.hass.states.get(entity_id)
        if state is None or state.state in ("unknown", "unavailable"):
            return None
        return state.state == STATE_HOME

    async def _async_presence(self, utc: datetime) -> None:
        events: list[tuple[datetime, str, str, bool]] = []
        residents = list(self.config.get(CONF_RESIDENTS) or [])
        for entity_id in residents:
            if (home := self._home(entity_id)) is None:
                continue
            subject = self.subject(entity_id)
            change = self._presence.setdefault(subject, Presence()).update(home, utc)
            if change is not None:
                events.append((change[0], subject, "resident", change[1]))
        tracked = [
            p.home for s, p in self._presence.items() if s in self._resident_subjects()
        ]
        self.residents_home = sum(bool(h) for h in tracked) if residents else None
        if self.config.get(CONF_WIFI_PRESENCE):
            for entity_id in self._wifi_trackers():
                if (home := self._home(entity_id)) is None:
                    continue
                subject = self.subject(entity_id)
                presence = self._presence.setdefault(subject, Presence())
                change = presence.update(home, utc)
                if change is not None:
                    events.append((change[0], subject, "device", change[1]))
                    self.book.update(subject, change[1], change[0])
            self.book.tick(utc)
            if self.book.hint_due(utc):
                self._notify_guests()
        await self._async_write(self.db.add_presence, events)
        if residents and self.residents_home == 0:
            self._all_away_since = self._all_away_since or utc
        else:
            self._all_away_since = None
        away = self.away or (
            self._all_away_since is not None and utc - self._all_away_since >= ALL_AWAY
        )
        household = (
            self.residents_home,
            self.book.estimated,
            self.book.confirmed,
            away,
        )
        if household != self._household:
            self._household = household
            await self._async_write(self.db.add_household, utc, *household)

    def _resident_subjects(self) -> set[str]:
        return {self.subject(e) for e in self.config.get(CONF_RESIDENTS) or []}

    def _notify_guests(self) -> None:
        german = str(self.hass.config.language).startswith("de")
        estimate = self.book.estimated
        if german:
            title = "SimplePV: Gäste prüfen"
            message = (
                f"Im WLAN sind neue Geräte. Geschätzt sind {estimate} Gäste da. "
                "Stimmt das? Trage die richtige Zahl bei „Gäste tatsächlich“ ein."
            )
        else:
            title = "SimplePV: check guests"
            message = (
                f"New devices are in the Wi-Fi. Estimated guests: {estimate}. "
                "Is that right? Enter the real number at “Guests confirmed”."
            )
        persistent_notification.async_create(
            self.hass, message, title=title, notification_id=GUEST_NOTIFICATION
        )

    async def async_confirm_guests(self, guests: int) -> None:
        """Take over the real number of guests the user entered."""
        self.book.confirm(guests, dt_util.utcnow())
        persistent_notification.async_dismiss(self.hass, GUEST_NOTIFICATION)
        await self._async_write(self.db.set_meta, "guest_book", self.book.as_dict())

    # ------------------------------------------------------------- upkeep

    async def _async_upkeep(self, utc: datetime) -> None:
        if self._saved_at is None or utc - self._saved_at >= SAVE_INTERVAL:
            self._saved_at = utc
            await self._async_write(self.db.set_meta, "guest_book", self.book.as_dict())
        today = dt_util.as_local(utc).date()
        if self._purged_on != today:
            self._purged_on = today
            years = float(self.coordinator.settings[Setting.ARCHIVE_YEARS])
            await self._async_write(
                self.db.purge, utc - timedelta(days=round(years * 365.25))
            )
        if self._stats_at is None or utc - self._stats_at >= STATS_INTERVAL:
            self._stats_at = utc
            await self._async_flush()
            self.stats = await self.hass.async_add_executor_job(self.db.stats)
