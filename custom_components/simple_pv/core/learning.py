"""Learning energy and duration of appliance programs."""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

MAX_RUNS = 10
MIN_RUNS = 3
MIN_ENERGY_KWH = 0.05
MIN_DURATION_MIN = 10


@dataclass(frozen=True, slots=True)
class Run:
    """One finished program: energy in kWh, duration in minutes, end time."""

    energy_kwh: float
    duration_min: int
    ended: datetime


def finish_run(
    runs: Sequence[Run],
    *,
    started: datetime,
    ended: datetime,
    start_kwh: float,
    end_kwh: float,
    quiet_min: float,
) -> list[Run]:
    """Return the run list with a finished program added, if it counts.

    ``ended`` is when the program sensor switched off, which happens
    ``quiet_min`` after the appliance stopped drawing power. Runs under
    0.05 kWh or 10 minutes are ignored. Only the last 10 runs are kept.
    """
    energy = round(end_kwh - start_kwh, 2)
    duration = round((ended - started).total_seconds() / 60 - quiet_min)
    if energy < MIN_ENERGY_KWH or duration < MIN_DURATION_MIN:
        return list(runs)
    return [*runs, Run(energy, duration, ended)][-MAX_RUNS:]


def typical_energy(runs: Sequence[Run], default_kwh: float) -> float:
    """Mean energy of the learned runs, or the default below 3 runs."""
    if len(runs) < MIN_RUNS:
        return default_kwh
    return round(sum(r.energy_kwh for r in runs) / len(runs), 2)


def typical_duration(runs: Sequence[Run], default_min: int) -> int:
    """Duration that 3 of 4 runs do not exceed, or the default below 3 runs."""
    if len(runs) < MIN_RUNS:
        return default_min
    durations = sorted(r.duration_min for r in runs)
    return durations[math.ceil((len(durations) - 1) * 0.75)]
