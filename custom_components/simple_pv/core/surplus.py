"""PV surplus control: switch controllable loads by free power.

Rules:
1. Loads never drain the battery or draw from the grid.
2. Export as little as possible: if the battery will surely be full today,
   its charging power counts as free.
3. Priority: loads earlier in the list are switched on first and off last.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import timedelta
from enum import StrEnum

from .forecast import FULL_SOC

RUNNING_W = 100.0
STRESS_DELAY = timedelta(minutes=1)
ENOUGH_DELAY = timedelta(minutes=3)
TOO_LITTLE_DELAY = timedelta(minutes=3)
GAP_AFTER_SWITCH = timedelta(minutes=1)
GAP_BEFORE_SWITCH_ON = timedelta(minutes=3)
TOO_LITTLE_W = 50.0


def free_power(
    export_w: float,
    charge_w: float,
    discharge_w: float,
    import_w: float,
    *,
    surely_full: bool,
) -> float:
    """Additional power the loads may use without touching battery or grid."""
    free = export_w + (charge_w if surely_full else 0.0) - discharge_w - import_w
    return round(free)


def enough_power(free_w: float, device_w: float, buffer_w: float) -> bool:
    """Return whether the free power is enough for one more load."""
    return free_w >= device_w + buffer_w


def too_little_power(free_w: float | None, soc: float, *, surely_full: bool) -> bool:
    """Return whether running loads take charge the battery still needs."""
    if free_w is None:
        return True
    if surely_full or soc >= FULL_SOC:
        return free_w < -TOO_LITTLE_W
    return free_w < TOO_LITTLE_W


def battery_stressed(discharge_w: float, import_w: float, limit_w: float) -> bool:
    """Battery discharges or grid import above the allowed limit."""
    return discharge_w > limit_w or import_w > limit_w


@dataclass(frozen=True, slots=True)
class Load:
    """State of one controllable load, in priority order (first = highest)."""

    key: str
    automatic: bool
    is_on: bool
    power_w: float
    since_change: timedelta


@dataclass(frozen=True, slots=True)
class Conditions:
    """How long each condition has held (None = not true now)."""

    stressed_for: timedelta | None
    too_little_for: timedelta | None
    enough_for: timedelta | None


class Action(StrEnum):
    """Switching action."""

    TURN_ON = "turn_on"
    TURN_OFF = "turn_off"


@dataclass(frozen=True, slots=True)
class Decision:
    """Switch one load, with the reason for the log and observe mode."""

    key: str
    action: Action
    reason: str


def _held(duration: timedelta | None, needed: timedelta) -> bool:
    return duration is not None and duration >= needed


def decide(
    loads: Sequence[Load],
    cond: Conditions,
    *,
    min_runtime: timedelta,
    min_pause: timedelta,
) -> Decision | None:
    """Return at most one switching decision for this minute."""
    running = [
        load
        for load in loads
        if load.automatic and load.is_on and load.power_w > RUNNING_W
    ]
    since_last = min((load.since_change for load in loads), default=timedelta.max)

    if running and since_last >= GAP_AFTER_SWITCH:
        last = running[-1]
        if _held(cond.stressed_for, STRESS_DELAY):
            return Decision(last.key, Action.TURN_OFF, "battery_or_grid_used")
        if (
            _held(cond.too_little_for, TOO_LITTLE_DELAY)
            and last.since_change >= min_runtime
        ):
            return Decision(last.key, Action.TURN_OFF, "too_little_surplus")

    candidate = next(
        (load for load in loads if load.automatic and not load.is_on), None
    )
    if (
        candidate is not None
        and _held(cond.enough_for, ENOUGH_DELAY)
        and not _held(cond.stressed_for, STRESS_DELAY)
        and since_last >= GAP_BEFORE_SWITCH_ON
        and candidate.since_change >= min_pause
    ):
        return Decision(candidate.key, Action.TURN_ON, "enough_surplus")
    return None
