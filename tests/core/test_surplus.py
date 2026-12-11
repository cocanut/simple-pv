"""Surplus loads core (test cases agreed in the project thread, 11 Dec 2026).

Numbers as in the user's YAML package: buffer 200 W, on after 3 minutes, at
most one switch-on every 3 minutes, off at once after 1 minute of battery
discharge or grid import above 100 W, off after 3 minutes below 50 W
(-50 W when the battery gets full for sure), minimum run 10 and pause 5
minutes, smart priority after 5 minutes.
"""

from __future__ import annotations

from datetime import datetime, timedelta

from custom_components.simple_pv.core.surplus import (
    Inputs,
    Load,
    Reason,
    Strategy,
    SurplusController,
    SurplusSettings,
    free_power,
    learned_rated_power,
)

M = timedelta(minutes=1)
T0 = datetime(2026, 6, 1, 10, 0)
LONG_AGO = T0 - timedelta(hours=2)


def heater(**kw: object) -> Load:
    args: dict = {
        "id": "heater",
        "priority": 1,
        "rated_w": 2000,
        "switch_on": False,
        "changed": LONG_AGO,
        "power_w": 0.0,
        "auto": True,
    }
    args.update(kw)
    return Load(**args)


def rod(**kw: object) -> Load:
    args: dict = {
        "id": "rod",
        "priority": 2,
        "rated_w": 2000,
        "switch_on": False,
        "changed": LONG_AGO,
        "power_w": 0.0,
        "auto": True,
    }
    args.update(kw)
    return Load(**args)


def surplus(
    export: float,
    *,
    charge: float = 0,
    discharge: float = 0,
    grid: float = 0,
    full: bool = False,
) -> Inputs:
    return Inputs(
        export_w=export,
        import_w=grid,
        charge_w=charge,
        discharge_w=discharge,
        surely_full=full,
    )


def run(ctrl: SurplusController, minutes: int, inputs: Inputs, loads: list[Load]):  # type: ignore[no-untyped-def]
    """Step minute by minute from T0; return the decision of the last minute."""
    decision = None
    for i in range(minutes + 1):
        decision = ctrl.step(T0 + i * M, inputs, loads)
    return decision


class TestFreePower:
    def test_charging_counts_only_when_the_battery_gets_full_for_sure(self) -> None:
        assert free_power(surplus(1000, charge=2000)) == 1000
        assert free_power(surplus(1000, charge=2000, full=True)) == 3000
        assert free_power(surplus(0, discharge=300, grid=200, full=True)) == -500

    def test_unavailable_input(self) -> None:
        assert free_power(Inputs(None, 0, 0, 0)) is None


class TestSwitchOn:
    def test_1_enough_surplus_for_three_minutes(self) -> None:
        """2200 W free (2000 W + 200 W buffer) for 3 minutes: heater on."""
        ctrl = SurplusController()
        loads = [heater()]
        assert run(ctrl, 2, surplus(2200), loads).turn_on is None
        d = run(SurplusController(), 3, surplus(2200), loads)
        assert d.turn_on == "heater"
        assert run(SurplusController(), 5, surplus(2199), loads).turn_on is None

    def test_2_battery_not_surely_full_charging_is_not_free(self) -> None:
        d = run(SurplusController(), 5, surplus(0, charge=4000), [heater()])
        assert d.turn_on is None
        assert d.reasons["heater"] is Reason.NOT_ENOUGH

    def test_3_battery_surely_full_charging_is_free(self) -> None:
        d = run(SurplusController(), 3, surplus(0, charge=4000, full=True), [heater()])
        assert d.turn_on == "heater"

    def test_strict_priority(self) -> None:
        """Strict: the most important load first; the other waits its turn."""
        loads = [heater(), rod()]
        d = run(SurplusController(), 3, surplus(5000), loads)
        assert d.turn_on == "heater"
        assert d.reasons["rod"] is Reason.PRIORITY

    def test_strict_priority_waits_for_a_load_that_does_not_fit(self) -> None:
        loads = [heater(rated_w=3000), rod(rated_w=1000)]
        d = run(SurplusController(), 10, surplus(1500), loads)
        assert d.turn_on is None
        assert d.reasons["rod"] is Reason.PRIORITY

    def test_smart_priority_lets_a_smaller_load_go_first_after_5_minutes(self) -> None:
        settings = SurplusSettings(strategy=Strategy.SMART)
        loads = [heater(rated_w=3000), rod(rated_w=1000)]
        assert run(SurplusController(settings), 4, surplus(1500), loads).turn_on is None
        d = run(SurplusController(settings), 5, surplus(1500), loads)
        assert d.turn_on == "rod"

    def test_at_most_one_switch_on_every_3_minutes(self) -> None:
        loads = [heater(switch_on=True, power_w=2000, changed=T0 + M), rod()]
        d = run(SurplusController(), 3, surplus(2500), loads)
        assert d.turn_on is None
        assert d.reasons["rod"] is Reason.INTERVAL
        assert run(SurplusController(), 4, surplus(2500), loads).turn_on == "rod"

    def test_5_minimum_pause_after_switching_off(self) -> None:
        loads = [heater(changed=T0)]
        d = run(SurplusController(), 4, surplus(3000), loads)
        assert d.turn_on is None
        assert d.reasons["heater"] is Reason.PAUSE
        assert run(SurplusController(), 5, surplus(3000), loads).turn_on == "heater"

    def test_no_switch_on_while_the_battery_discharges(self) -> None:
        d = run(SurplusController(), 3, surplus(2500, discharge=200), [heater()])
        assert d.turn_on is None


class TestSwitchOff:
    def test_battery_discharge_switches_off_at_once_lowest_priority_first(self) -> None:
        loads = [
            heater(switch_on=True, power_w=2000),
            rod(switch_on=True, power_w=2000),
        ]
        assert (
            run(SurplusController(), 0, surplus(0, discharge=150), loads).turn_off
            is None
        )
        d = run(SurplusController(), 1, surplus(0, discharge=150), loads)
        assert d.turn_off == "rod"
        assert d.reasons["rod"] is Reason.BATTERY

    def test_grid_import_switches_off_at_once(self) -> None:
        loads = [heater(switch_on=True, power_w=2000, changed=T0)]
        d = run(SurplusController(), 1, surplus(0, grid=150), loads)
        assert d.turn_off == "heater"
        assert d.reasons["heater"] is Reason.GRID

    def test_limits_are_exclusive(self) -> None:
        loads = [heater(switch_on=True, power_w=2000)]
        assert (
            run(
                SurplusController(), 5, surplus(300, discharge=100, grid=100), loads
            ).turn_off
            is None
        )

    def test_4_too_little_surplus_waits_for_the_minimum_run_time(self) -> None:
        young = [heater(switch_on=True, power_w=2000, changed=T0 - 5 * M)]
        d = run(SurplusController(), 3, surplus(40), young)
        assert d.turn_off is None
        assert d.reasons["heater"] is Reason.MIN_RUN
        d = run(SurplusController(), 5, surplus(40), young)
        assert d.turn_off == "heater"
        assert d.reasons["heater"] is Reason.TOO_LITTLE

    def test_too_little_needs_3_minutes(self) -> None:
        loads = [heater(switch_on=True, power_w=2000)]
        assert run(SurplusController(), 2, surplus(40), loads).turn_off is None
        assert run(SurplusController(), 3, surplus(40), loads).turn_off == "heater"

    def test_surely_full_switches_off_only_below_minus_50_w(self) -> None:
        loads = [heater(switch_on=True, power_w=2000)]
        assert (
            run(SurplusController(), 5, surplus(0, full=True), loads).turn_off is None
        )
        d = run(SurplusController(), 5, surplus(0, grid=60, full=True), loads)
        assert d.turn_off == "heater"

    def test_thermostat_off_load_is_not_running_and_blocks_nothing(self) -> None:
        loads = [heater(switch_on=True, power_w=2000), rod(switch_on=True, power_w=0)]
        d = run(SurplusController(), 1, surplus(0, discharge=150), loads)
        assert d.turn_off == "heater"
        assert d.reasons["rod"] is Reason.IDLE

    def test_one_switching_per_minute(self) -> None:
        loads = [heater(switch_on=True, power_w=2000, changed=T0 + 1 * M)]
        assert run(SurplusController(), 1, surplus(0, grid=500), loads).turn_off is None


class TestModesAndInputs:
    def test_7_manual_loads_are_never_switched_but_get_a_recommendation(self) -> None:
        loads = [heater(auto=False)]
        d = run(SurplusController(), 3, surplus(2500), loads)
        assert d.turn_on is None
        assert d.recommended["heater"] is True
        assert d.reasons["heater"] is Reason.SWITCH_ON
        on = [heater(auto=False, switch_on=True, power_w=2000)]
        d = run(SurplusController(), 1, surplus(0, grid=500), on)
        assert d.turn_off is None
        assert d.recommended["heater"] is False

    def test_manual_load_does_not_block_an_automatic_one(self) -> None:
        loads = [heater(auto=False), rod()]
        assert run(SurplusController(), 3, surplus(2500), loads).turn_on == "rod"

    def test_9_unavailable_input_switches_nothing_on(self) -> None:
        inputs = Inputs(export_w=None, import_w=0, charge_w=0, discharge_w=0)
        d = run(SurplusController(), 5, inputs, [heater()])
        assert d.turn_on is None
        assert d.reasons["heater"] is Reason.NO_DATA
        running = [heater(switch_on=True, power_w=2000)]
        assert run(SurplusController(), 3, inputs, running).turn_off == "heater"

    def test_load_without_power_sensor_counts_with_its_rated_power(self) -> None:
        """No sensor: switched on = running with the rated power."""
        load = heater(power_w=None, switch_on=True)
        assert load.running
        assert load.need_w == 2000
        d = run(SurplusController(), 1, surplus(0, discharge=150), [load])
        assert d.turn_off == "heater"

    def test_equal_priority_older_load_first(self) -> None:
        loads = [rod(priority=1, order=1), heater(priority=1, order=0)]
        assert run(SurplusController(), 3, surplus(5000), loads).turn_on == "heater"


class TestLearning:
    def test_rated_power_is_the_median_in_10_w_steps(self) -> None:
        assert learned_rated_power([1980.0] * 5 + [2030.0] * 6) == 2030
        assert learned_rated_power([1984.0] * 10) == 1980

    def test_needs_10_measurements(self) -> None:
        assert learned_rated_power([2000.0] * 9) is None
