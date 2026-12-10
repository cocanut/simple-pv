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

    Surplus above the maximum charging power cannot go into the battery and
    is free for loads in any case. It is added only if the battery gets full,
    so it never hides that the battery stays below full.
    """
    energy = 0.0
    above_limit = 0.0
    for slot in slots:
        if slot.start.date() != now.date() or slot.start + SLOT <= now:
            continue
        pv = slot.pv(quantile)
        if pv <= 0:
            continue
        hours = SLOT_HOURS * _remaining_share(slot.start, now)
        net = pv - load.load_kw(slot.start.hour)
        if net > 0:
            charged = min(net, battery.max_charge_kw)
            energy += charged * battery.charge_efficiency * hours
            above_limit += (net - charged) * hours
        else:
            drawn = min(-net, battery.max_discharge_kw)
            energy -= drawn / battery.discharge_efficiency * hours
    missing = (100 - soc) / 100 * battery.capacity_kwh
    reserve = energy - missing
    if reserve >= 0:
        reserve += above_limit
    return round(reserve, 2)


def surely_full(
    reserve: float,
    buffer: float,
    soc: float,
    *,
    currently_on: bool,
    full_soc: float = FULL_SOC,
    hysteresis: float | None = None,
) -> bool:
    """Return whether the battery will be full today for sure.

    Switches on at ``reserve >= buffer`` and off below ``buffer - hysteresis``
    (default: half the buffer), so a reserve that hovers around the buffer
    does not switch loads on and off. Always on from ``full_soc`` (98 %).
    """
    if soc >= full_soc:
        return True
    if hysteresis is None:
        hysteresis = buffer / 2
    return reserve >= (buffer - hysteresis if currently_on else buffer)


def minutes_until_full(soc: float, battery: Battery, charge_kw: float) -> int | None:
    """Minutes until 100 % at the current charging power, or None."""
    if charge_kw <= 0 or battery.capacity_kwh <= 0:
        return None
    minutes = int((100 - soc) / 100 * battery.capacity_kwh / charge_kw * 60)
    return minutes if minutes > 0 else None


def usable_soc(soc: float, empty_soc: float) -> float:
    """State of charge without the part below the discharge limit, 0 to 100 %.

    Same as (SoC - 10) * 10/9 for a battery whose BMS always keeps 10 %.
    """
    if empty_soc >= 100:
        return 0.0
    usable = (soc - empty_soc) / (100 - empty_soc) * 100
    return round(min(max(usable, 0.0), 100.0), 1)


def usable_kwh(soc: float, battery: Battery) -> float:
    """Energy left above the lowest allowed state of charge."""
    return max(soc - battery.min_soc, 0.0) / 100 * battery.capacity_kwh


def minutes_until_empty(
    soc: float, battery: Battery, discharge_kw: float
) -> int | None:
    """Minutes until the emergency reserve at the current discharge, or None."""
    if discharge_kw <= 0 or battery.capacity_kwh <= 0:
        return None
    minutes = int(usable_kwh(soc, battery) / discharge_kw * 60)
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
        hours = SLOT_HOURS * share
        if net > 0:
            into = min(net, battery.max_charge_kw * hours)
            charged = min(
                into, (battery.capacity_kwh - stored) / battery.charge_efficiency
            )
            stored += charged * battery.charge_efficiency
            unused = into - charged
            export = net - charged
        else:
            drawn = (
                min(-net, battery.max_discharge_kw * hours)
                / battery.discharge_efficiency
            )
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
