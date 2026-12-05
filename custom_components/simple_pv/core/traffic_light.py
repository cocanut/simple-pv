"""Appliance traffic light: when an appliance can run without grid power."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum

from .forecast import SimSlot
from .models import Battery

NOW_TOLERANCE = timedelta(minutes=5)
_EPSILON = 0.001


class Color(StrEnum):
    """Traffic light colour."""

    GREEN = "green"  # switch on now (or running)
    YELLOW = "yellow"  # wait, later today
    ORANGE = "orange"  # wait, within the allowed number of days
    BLUE = "blue"  # waiting does not help: switch on, grid power needed


class Advice(StrEnum):
    """What the display text says. Translated in the user interface."""

    RUNNING = "running"
    NOW = "now"
    TODAY = "today"
    TOMORROW = "tomorrow"
    DAY_AFTER_TOMORROW = "day_after_tomorrow"
    WEEKDAY = "weekday"
    GRID_NEEDED = "grid_needed"


@dataclass(frozen=True, slots=True)
class Recommendation:
    """Result for one appliance. ``start`` is None if no grid-free start."""

    start: datetime | None
    color: Color
    advice: Advice


def earliest_start(
    sim: Sequence[SimSlot], energy_kwh: float, battery: Battery
) -> datetime | None:
    """Return the first slot start from which the appliance can run grid-free.

    Assumption: the appliance takes its energy from the battery at the
    start. A start is valid if the battery does not drop below the emergency
    reserve before unused PV has refilled the gap.
    """
    for i, slot in enumerate(sim):
        gap = energy_kwh / battery.discharge_efficiency
        ok = True
        for later in sim[i:]:
            if later.soc_kwh - gap < battery.min_kwh - _EPSILON:
                ok = False
                break
            gap -= later.unused_kwh * battery.charge_efficiency
            if gap <= 0:
                break
        if ok:
            return slot.start
    return None


def recommend(
    start: datetime | None,
    now: datetime,
    max_wait_days: int,
    *,
    running: bool = False,
) -> Recommendation:
    """Turn an earliest start into colour and advice (local time)."""
    if running:
        return Recommendation(now, Color.GREEN, Advice.RUNNING)
    if start is None:
        return Recommendation(None, Color.BLUE, Advice.GRID_NEEDED)
    if start <= now + NOW_TOLERANCE:
        return Recommendation(start, Color.GREEN, Advice.NOW)
    days = (start.date() - now.date()).days
    if days == 0:
        return Recommendation(start, Color.YELLOW, Advice.TODAY)
    color = Color.ORANGE if days <= max_wait_days else Color.BLUE
    advice = {1: Advice.TOMORROW, 2: Advice.DAY_AFTER_TOMORROW}.get(
        days, Advice.WEEKDAY
    )
    return Recommendation(start, color, advice)
