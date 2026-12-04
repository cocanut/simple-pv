"""Program learning core."""

from __future__ import annotations

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from custom_components.simple_pv.core.learning import (
    Run,
    finish_run,
    typical_duration,
    typical_energy,
)

TZ = ZoneInfo("Europe/Berlin")
T0 = datetime(2026, 6, 1, 8, 0, tzinfo=TZ)


def run(e: float, d: int) -> Run:
    return Run(e, d, T0)


def test_finished_run_is_added_without_quiet_time() -> None:
    runs = finish_run(
        [],
        started=T0,
        ended=T0 + timedelta(minutes=150),
        start_kwh=10.0,
        end_kwh=10.85,
        quiet_min=30,
    )
    assert runs == [Run(0.85, 120, T0 + timedelta(minutes=150))]


def test_short_or_tiny_runs_are_ignored() -> None:
    tiny = finish_run(
        [],
        started=T0,
        ended=T0 + timedelta(minutes=90),
        start_kwh=1,
        end_kwh=1.04,
        quiet_min=30,
    )
    short = finish_run(
        [],
        started=T0,
        ended=T0 + timedelta(minutes=39),
        start_kwh=1,
        end_kwh=2,
        quiet_min=30,
    )
    assert tiny == short == []


def test_keeps_last_ten_runs() -> None:
    runs = [run(1.0, 60 + i) for i in range(10)]
    runs = finish_run(
        runs,
        started=T0,
        ended=T0 + timedelta(minutes=100),
        start_kwh=0,
        end_kwh=2,
        quiet_min=30,
    )
    assert len(runs) == 10
    assert runs[0].duration_min == 61
    assert runs[-1].energy_kwh == 2


def test_defaults_until_three_runs() -> None:
    runs = [run(1.0, 100), run(2.0, 200)]
    assert typical_energy(runs, 0.8) == 0.8
    assert typical_duration(runs, 150) == 150


def test_energy_is_mean() -> None:
    assert typical_energy([run(1.0, 1), run(1.2, 1), run(0.8, 1)], 0) == 1.0


def test_duration_three_of_four_runs_are_shorter() -> None:
    runs = [run(1, d) for d in (100, 120, 130, 180)]
    assert typical_duration(runs, 0) == 180  # index ceil(3 * 0.75) = 3
    runs = [run(1, d) for d in (90, 100, 110, 120, 130)]
    assert typical_duration(runs, 0) == 120  # index ceil(4 * 0.75) = 3
