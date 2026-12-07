"""Battery forecast core (test cases agreed in the project thread, 5 Dec 2026)."""

from __future__ import annotations

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from custom_components.simple_pv.core.forecast import (
    day_outlook,
    minutes_until_empty,
    minutes_until_full,
    reserve_today,
    simulate,
    surely_full,
    usable_kwh,
)
from custom_components.simple_pv.core.models import (
    Battery,
    ForecastSlot,
    LoadModel,
    Quantile,
    RunningProgram,
)

TZ = ZoneInfo("Europe/Berlin")
NOON = datetime(2026, 6, 1, 12, 0, tzinfo=TZ)
BATTERY = Battery(capacity_kwh=10.0)
FLAT_1KW = LoadModel(profile_w={h: 1000 for h in range(24)}, factor=1.25)
NO_LOAD = LoadModel(profile_w={h: 0 for h in range(24)}, factor=1.0)


def slot(start: datetime, p50: float, **kw: float) -> ForecastSlot:
    return ForecastSlot(start=start, p50=p50, **kw)


class TestReserveToday:
    def test_surplus_slot(self) -> None:
        # 1: PV 4 kW, load 1 kW x 1.25 -> 2.75 kW x 0.95 x 0.5 h
        r = reserve_today(
            [slot(NOON, 4.0, p10=4.0)], NOON, 100, BATTERY, FLAT_1KW, Quantile.P10
        )
        assert r == pytest.approx(1.31, abs=0.006)

    def test_surplus_above_charging_power_is_free(self) -> None:
        # 2: 9 kW net: 5 kW into the battery (with loss), 4 kW free for loads
        r = reserve_today([slot(NOON, 9.0)], NOON, 100, BATTERY, NO_LOAD, Quantile.P50)
        assert r == pytest.approx(5 * 0.95 * 0.5 + 4 * 0.5, abs=0.006)

    def test_surplus_above_charging_power_does_not_hide_empty_battery(self) -> None:
        # SOC 50 %: 5 kWh missing, 1 hour at 9 kW fills only 4.75 kWh.
        # The 4 kW above the limit must not make the reserve positive.
        slots = [slot(NOON, 9.0), slot(NOON + timedelta(minutes=30), 9.0)]
        r = reserve_today(slots, NOON, 50, BATTERY, NO_LOAD, Quantile.P50)
        assert r == pytest.approx(4.75 - 5, abs=0.006)

    def test_separate_charge_and_discharge_values(self) -> None:
        battery = Battery(
            capacity_kwh=10,
            charge_efficiency=0.9,
            discharge_efficiency=0.8,
            max_charge_kw=3,
            max_discharge_kw=2,
        )
        surplus = reserve_today([slot(NOON, 4.0)], NOON, 100, battery, NO_LOAD)
        assert surplus == pytest.approx(3 * 0.9 * 0.5 + 1 * 0.5, abs=0.006)
        load = LoadModel(profile_w={12: 3000}, factor=1.0)
        deficit = reserve_today([slot(NOON, 0.001)], NOON, 100, battery, load)
        assert deficit == pytest.approx(-2 / 0.8 * 0.5, abs=0.006)

    def test_deficit_slot(self) -> None:
        # 3: PV tiny, load 1 kW -> about -1 / 0.95 x 0.5 h
        load = LoadModel(profile_w={12: 1000}, factor=1.0)
        r = reserve_today([slot(NOON, 0.001)], NOON, 100, BATTERY, load, Quantile.P50)
        assert r == pytest.approx(-0.53, abs=0.006)

    def test_slots_without_pv_are_skipped(self) -> None:
        r = reserve_today([slot(NOON, 0.0)], NOON, 100, BATTERY, FLAT_1KW)
        assert r == 0

    def test_current_slot_counts_remaining_share(self) -> None:
        # 4: 15 of 30 minutes left -> half
        now = NOON + timedelta(minutes=15)
        r = reserve_today([slot(NOON, 2.0)], now, 100, BATTERY, NO_LOAD, Quantile.P50)
        assert r == pytest.approx(2 * 0.95 * 0.25, abs=0.006)

    def test_past_slots_and_other_days_ignored(self) -> None:
        slots = [
            slot(NOON - timedelta(hours=1), 3.0),
            slot(NOON + timedelta(days=1), 3.0),
        ]
        assert reserve_today(slots, NOON, 100, BATTERY, NO_LOAD) == 0

    def test_missing_charge_is_subtracted(self) -> None:
        # 5: SOC 60 %, 10 kWh -> -4 kWh
        assert reserve_today([], NOON, 60, BATTERY, NO_LOAD) == -4.0

    def test_missing_profile_hour_uses_fallback(self) -> None:
        # 6: hour 12 missing -> fallback 500 W
        load = LoadModel(profile_w={}, fallback_w=500, factor=1.0)
        r = reserve_today([slot(NOON, 1.5)], NOON, 100, BATTERY, load, Quantile.P50)
        assert r == pytest.approx(1.0 * 0.95 * 0.5, abs=0.006)

    def test_missing_quantile_falls_back_to_median(self) -> None:
        # 7: P10 chosen but not in the slot -> P50
        r = reserve_today([slot(NOON, 2.0)], NOON, 100, BATTERY, NO_LOAD, Quantile.P10)
        assert r == pytest.approx(2 * 0.95 * 0.5, abs=0.006)


class TestSurelyFull:
    # 8: on from buffer, off below half the buffer, always on from 98 %
    @pytest.mark.parametrize(
        ("reserve", "soc", "was_on", "expected"),
        [
            (1.0, 50, False, True),
            (0.9, 50, False, False),
            (0.6, 50, True, True),
            (0.4, 50, True, False),
            (-5.0, 98, False, True),
        ],
    )
    def test_hysteresis(
        self, reserve: float, soc: float, was_on: bool, expected: bool
    ) -> None:
        assert surely_full(reserve, 1.0, soc, currently_on=was_on) is expected

    def test_hysteresis_is_a_setting(self) -> None:
        assert surely_full(0.9, 1.0, 50, currently_on=True, hysteresis=0) is False
        assert surely_full(0.8, 1.0, 50, currently_on=True, hysteresis=0.3) is True
        assert surely_full(0.6, 1.0, 50, currently_on=True, hysteresis=0.3) is False

    def test_buffer_and_full_soc_are_settings(self) -> None:
        assert surely_full(1.5, 2.0, 50, currently_on=False) is False
        assert surely_full(2.0, 2.0, 50, currently_on=False) is True
        assert surely_full(-5, 1.0, 96, currently_on=False, full_soc=95) is True
        assert surely_full(-5, 1.0, 98, currently_on=False, full_soc=99) is False


class TestTimeTo:
    def test_full(self) -> None:
        # 9
        assert minutes_until_full(50, BATTERY, 2.5) == 120
        assert minutes_until_full(50, BATTERY, 0) is None
        assert minutes_until_full(100, BATTERY, 2.0) is None

    def test_empty_stops_at_emergency_reserve(self) -> None:
        # 10
        assert minutes_until_empty(50, BATTERY, 1.0) == 240
        assert minutes_until_empty(50, BATTERY, 0) is None
        assert minutes_until_empty(10, BATTERY, 1.0) is None


class TestSimulate:
    def test_charges_until_full_then_exports(self) -> None:
        slots = [slot(NOON + i * timedelta(minutes=30), 4.0) for i in range(4)]
        sim = simulate(slots, NOON, 80, BATTERY, NO_LOAD, Quantile.P50)
        # +1.9 kWh per slot until 10 kWh
        assert [s.soc_kwh for s in sim] == [9.9, 10.0, 10.0, 10.0]
        assert sim[1].export_kwh == pytest.approx(2.0 - 0.1 / 0.95, abs=0.001)
        assert sim[2].unused_kwh == 2.0

    def test_never_below_emergency_reserve(self) -> None:
        slots = [slot(NOON + i * timedelta(minutes=30), 0.0) for i in range(10)]
        sim = simulate(slots, NOON, 20, BATTERY, FLAT_1KW, Quantile.P50)
        assert sim[-1].soc_kwh == 1.0

    def test_running_program_draws_remaining_energy(self) -> None:
        prog = RunningProgram("washer", 1.0, NOON + timedelta(hours=1))
        slots = [slot(NOON + i * timedelta(minutes=30), 0.0) for i in range(2)]
        sim = simulate(slots, NOON, 50, BATTERY, NO_LOAD, running=[prog])
        assert sim[0].soc_kwh == pytest.approx(5 - 0.5 / 0.95, abs=0.001)
        assert sim[1].soc_kwh == pytest.approx(5 - 1.0 / 0.95, abs=0.001)

    def test_day_outlook(self) -> None:
        tomorrow = NOON + timedelta(days=1)
        slots = [slot(tomorrow + i * timedelta(minutes=30), 4.0) for i in range(4)]
        sim = simulate(slots, NOON, 80, BATTERY, NO_LOAD)
        outlook = day_outlook(sim, tomorrow, BATTERY)
        assert outlook is not None
        assert outlook.full is True
        assert outlook.reserve_kwh == pytest.approx(
            sum(s.export_kwh for s in sim), abs=0.01
        )
        assert day_outlook(sim, NOON, BATTERY) is None

    def test_day_outlook_not_full(self) -> None:
        tomorrow = NOON + timedelta(days=1)
        sim = simulate([slot(tomorrow, 1.0)], NOON, 50, BATTERY, NO_LOAD)
        outlook = day_outlook(sim, tomorrow, BATTERY)
        assert outlook is not None
        assert outlook.full is False
        assert outlook.reserve_kwh == pytest.approx(5.475 - 10, abs=0.01)


class TestDischargeLimit:
    """Growatt ARK 10.24 kWh: the BMS keeps 10 %, the inverter stops
    discharging at 19 % (10-19 % = emergency reserve). Agreed 7 Dec 2026."""

    ARK = Battery(capacity_kwh=10.24, min_soc=19.0)

    def test_usable_energy_above_discharge_limit(self) -> None:
        assert usable_kwh(21.0, self.ARK) == pytest.approx(0.205, abs=0.001)

    def test_full_battery_usable_energy(self) -> None:
        assert usable_kwh(100.0, self.ARK) == pytest.approx(8.294, abs=0.001)

    def test_no_usable_energy_at_or_below_limit(self) -> None:
        assert usable_kwh(19.0, self.ARK) == 0
        assert usable_kwh(15.0, self.ARK) == 0

    def test_forecast_never_drops_below_discharge_limit(self) -> None:
        night = [slot(NOON + timedelta(minutes=30 * i), 0.0) for i in range(24)]
        sim = simulate(night, NOON, 21.0, self.ARK, FLAT_1KW)
        assert min(s.soc_kwh for s in sim) == pytest.approx(1.946, abs=0.001)
