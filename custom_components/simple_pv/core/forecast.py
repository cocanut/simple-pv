"""Battery forecast: reserve, state-of-charge simulation, time to full/empty.

All datetimes must be timezone aware and in local time, because the load
profile is keyed by the local hour.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta

from .models import (
    SLOT,
    SLOT_HOURS,
    Battery,
    ForecastSlot,
    LoadModel,
    Quantile,
    RunningProgram,
)

FULL_SOC = 98.0


def _remaining_share(slot_start: datetime, now: datetime) -> float:
    """Share of a slot that lies in the future (0 to 1)."""
    if slot_start >= now:
        return 1.0
    return max((slot_start + SLOT - now) / SLOT, 0.0)


def reserve_today(
    slots: Iterable[ForecastSlot],
    now: datetime,
    soc: float,
    battery: Battery,
    load: LoadModel,
    quantile: Quantile = Quantile.P10,
) -> float:
    """Return the PV energy (kWh) left over today once the battery is full.

    Positive means surplus for appliances, negative means the battery will
    not be full today. Only remaining slots of today with PV are counted;
    the current slot counts with its remaining share.
    """
    energy = 0.0
    for slot in slots:
        if slot.start.date() != now.date() or slot.start + SLOT <= now:
            continue
        pv = slot.pv(quantile)
        if pv <= 0:
            continue
        hours = SLOT_HOURS * _remaining_share(slot.start, now)
        net = pv - load.load_kw(slot.start.hour)
        if net > 0:
            energy += min(net, battery.max_power_kw) * battery.efficiency * hours
        else:
            energy -= min(-net, battery.max_power_kw) / battery.efficiency * hours
    missing = (100 - soc) / 100 * battery.capacity_kwh
    return round(energy - missing, 2)


def surely_full(
    reserve: float,
    buffer: float,
    soc: float,
    *,
    currently_on: bool,
    full_soc: float = FULL_SOC,
) -> bool:
    """Return whether the battery will be full today for sure.

    Switches on at ``reserve >= buffer`` and off below half the buffer
    (hysteresis). Always on from ``full_soc`` (default 98 %).
    """
    if soc >= full_soc:
        return True
    return reserve >= (buffer / 2 if currently_on else buffer)


def minutes_until_full(soc: float, battery: Battery, charge_kw: float) -> int | None:
    """Minutes until 100 % at the current charging power, or None."""
    if charge_kw <= 0 or battery.capacity_kwh <= 0:
        return None
    minutes = int((100 - soc) / 100 * battery.capacity_kwh / charge_kw * 60)
    return minutes if minutes > 0 else None


def minutes_until_empty(
    soc: float, battery: Battery, discharge_kw: float
) -> int | None:
    """Minutes until the emergency reserve at the current discharge, or None."""
    if discharge_kw <= 0 or battery.capacity_kwh <= 0:
        return None
    usable = (soc - battery.min_soc) / 100 * battery.capacity_kwh
    minutes = int(usable / discharge_kw * 60)
    return minutes if minutes > 0 else None


@dataclass(frozen=True, slots=True)
class SimSlot:
    """Result of one simulated slot.

    ``soc_kwh``: battery energy at the end of the slot.
    ``unused_kwh``: PV that no longer fits into the full battery (within the
    battery's power limit), usable to refill a gap.
    ``export_kwh``: energy fed into the grid.
    """

    start: datetime
    soc_kwh: float
    unused_kwh: float
    export_kwh: float


def _running_energy(
    programs: Sequence[RunningProgram], start: datetime, now: datetime
) -> float:
    """Energy (kWh) that running programs draw within one slot."""
    total = 0.0
    for program in programs:
        span = program.ends - now
        if span <= timedelta(0):
            continue
        overlap = min(start + SLOT, program.ends) - max(start, now)
        if overlap > timedelta(0):
            total += program.remaining_kwh * (overlap / span)
    return total


def simulate(
    slots: Iterable[ForecastSlot],
    now: datetime,
    soc: float,
    battery: Battery,
    load: LoadModel,
    quantile: Quantile = Quantile.P50,
    running: Sequence[RunningProgram] = (),
) -> list[SimSlot]:
    """Simulate the battery from now in 30-minute slots over all given days."""
    stored = max(soc / 100 * battery.capacity_kwh, battery.min_kwh)
    result: list[SimSlot] = []
    for slot in slots:
        if slot.start + SLOT <= now:
            continue
        share = _remaining_share(slot.start, now)
        pv = slot.pv(quantile)
        net = (pv - load.load_kw(slot.start.hour)) * SLOT_HOURS * share
        net -= _running_energy(running, slot.start, now)
        limit = battery.max_power_kw * SLOT_HOURS * share
        if net > 0:
            into = min(net, limit)
            charged = min(into, (battery.capacity_kwh - stored) / battery.efficiency)
            stored += charged * battery.efficiency
            unused = into - charged
            export = net - charged
        else:
            drawn = min(-net, limit) / battery.efficiency
            stored = max(stored - drawn, battery.min_kwh)
            unused = 0.0
            export = 0.0
        result.append(
            SimSlot(
                start=max(slot.start, now),
                soc_kwh=round(stored, 3),
                unused_kwh=round(unused, 3),
                export_kwh=round(export, 3),
            )
        )
    return result


@dataclass(frozen=True, slots=True)
class DayOutlook:
    """Outlook for one day from a simulation."""

    full: bool
    reserve_kwh: float


def day_outlook(
    sim: Sequence[SimSlot],
    day: datetime,
    battery: Battery,
    full_soc: float = FULL_SOC,
) -> DayOutlook | None:
    """Return whether the battery gets full on ``day`` and the reserve.

    Reserve: energy exported after the battery is full, or (negative) the
    energy missing to a full battery at its highest point. None if the
    simulation has no slot on that day.
    """
    on_day = [s for s in sim if s.start.date() == day.date()]
    if not on_day:
        return None
    highest = max(s.soc_kwh for s in on_day)
    full = highest >= battery.capacity_kwh * full_soc / 100
    if full:
        reserve = sum(s.export_kwh for s in on_day)
    else:
        reserve = highest - battery.capacity_kwh
    return DayOutlook(full=full, reserve_kwh=round(reserve, 2))
