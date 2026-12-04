"""PV surplus control core."""

from __future__ import annotations

from datetime import timedelta

from custom_components.simple_pv.core.surplus import (
    Action,
    Conditions,
    Load,
    battery_stressed,
    decide,
    enough_power,
    free_power,
    too_little_power,
)

M = timedelta(minutes=1)
LONG = timedelta(hours=1)
NONE = Conditions(None, None, None)


def load(
    key: str, *, on: bool, w: float = 0, auto: bool = True, since: timedelta = LONG
) -> Load:
    return Load(key, auto, on, w, since)


def decide_(loads: list[Load], cond: Conditions):  # type: ignore[no-untyped-def]
    return decide(loads, cond, min_runtime=10 * M, min_pause=5 * M)


class TestPower:
    def test_free_power_counts_charging_only_if_surely_full(self) -> None:
        assert free_power(1000, 2000, 0, 0, surely_full=False) == 1000
        assert free_power(1000, 2000, 0, 0, surely_full=True) == 3000
        assert free_power(0, 0, 300, 200, surely_full=True) == -500

    def test_enough_power(self) -> None:
        assert enough_power(2200, 2000, 200)
        assert not enough_power(2199, 2000, 200)

    def test_too_little_power(self) -> None:
        assert too_little_power(40, 50, surely_full=False)
        assert not too_little_power(40, 50, surely_full=True)
        assert too_little_power(-60, 98, surely_full=False)
        assert too_little_power(None, 50, surely_full=False)

    def test_battery_stressed(self) -> None:
        assert battery_stressed(101, 0, 100)
        assert battery_stressed(0, 101, 100)
        assert not battery_stressed(100, 100, 100)


class TestDecide:
    heater = load("heater", on=True, w=2000)
    rod = load("rod", on=True, w=2000)

    def test_stress_turns_off_lowest_priority_after_one_minute(self) -> None:
        d = decide_([self.heater, self.rod], Conditions(M, None, None))
        assert d is not None
        assert (d.key, d.action) == ("rod", Action.TURN_OFF)
        assert decide_([self.heater, self.rod], Conditions(M / 2, None, None)) is None

    def test_thermostat_off_load_is_not_running(self) -> None:
        idle_rod = load("rod", on=True, w=0)
        d = decide_([self.heater, idle_rod], Conditions(M, None, None))
        assert d is not None and d.key == "heater"

    def test_too_little_respects_min_runtime(self) -> None:
        young = load("rod", on=True, w=2000, since=5 * M)
        assert decide_([young], Conditions(None, 3 * M, None)) is None
        d = decide_([self.rod], Conditions(None, 3 * M, None))
        assert d is not None and d.action is Action.TURN_OFF

    def test_turn_on_by_priority(self) -> None:
        loads = [load("heater", on=False), load("rod", on=False)]
        d = decide_(loads, Conditions(None, None, 3 * M))
        assert d is not None
        assert (d.key, d.action) == ("heater", Action.TURN_ON)

    def test_turn_on_waits_three_minutes_after_any_switch(self) -> None:
        loads = [load("heater", on=True, w=2000, since=2 * M), load("rod", on=False)]
        assert decide_(loads, Conditions(None, None, 3 * M)) is None

    def test_turn_on_respects_min_pause(self) -> None:
        loads = [load("heater", on=False, since=4 * M)]
        assert decide_(loads, Conditions(None, None, 5 * M)) is None

    def test_manual_loads_are_left_alone(self) -> None:
        loads = [
            load("heater", on=True, w=2000, auto=False),
            load("rod", on=False, auto=False),
        ]
        assert decide_(loads, Conditions(M, None, 3 * M)) is None

    def test_no_turn_on_while_stressed(self) -> None:
        loads = [load("heater", on=False)]
        assert decide_(loads, Conditions(M, None, 3 * M)) is None

    def test_nothing_to_do(self) -> None:
        assert decide_([self.heater], NONE) is None
