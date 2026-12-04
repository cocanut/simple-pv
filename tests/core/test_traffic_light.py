"""Appliance traffic light core."""

from __future__ import annotations

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from custom_components.simple_pv.core.forecast import SimSlot
from custom_components.simple_pv.core.models import Battery
from custom_components.simple_pv.core.traffic_light import (
    Advice,
    Color,
    earliest_start,
    recommend,
)

TZ = ZoneInfo("Europe/Berlin")
NOW = datetime(2026, 6, 1, 8, 0, tzinfo=TZ)
BATTERY = Battery(capacity_kwh=10.0)  # emergency reserve 1 kWh
HALF = timedelta(minutes=30)


def sim(*values: tuple[float, float]) -> list[SimSlot]:
    """Slots from (soc_kwh, unused_kwh) pairs, 30 minutes apart from NOW."""
    return [SimSlot(NOW + i * HALF, s, u, u) for i, (s, u) in enumerate(values)]


class TestEarliestStart:
    def test_now_if_battery_holds_the_energy(self) -> None:
        assert earliest_start(sim((5, 0), (5, 0)), 1.0, BATTERY) == NOW

    def test_wait_until_pv_refills(self) -> None:
        # Battery 1.5 kWh: 1 kWh appliance would drop below 1 kWh.
        # From slot 2 on the battery is full and surplus refills the gap.
        slots = sim((1.5, 0), (1.5, 0), (10, 2), (10, 2))
        assert earliest_start(slots, 1.0, BATTERY) == NOW + 2 * HALF

    def test_gap_must_be_refilled_before_battery_drops(self) -> None:
        # Starting now leaves 3.9 kWh, but later the battery falls to 2 kWh
        # with the gap still open: 2 - 1.05 >= 1 holds, so it is fine.
        slots = sim((5, 0), (2.06, 0))
        assert earliest_start(slots, 1.0, BATTERY) == NOW
        # with 2.0 kWh it would fall below the reserve at any start
        slots = sim((5, 0), (2.0, 0))
        assert earliest_start(slots, 1.0, BATTERY) is None

    def test_none_if_never_possible(self) -> None:
        assert earliest_start(sim((1.2, 0), (1.2, 0)), 1.0, BATTERY) is None


class TestRecommend:
    def test_running(self) -> None:
        r = recommend(None, NOW, 1, running=True)
        assert (r.color, r.advice) == (Color.GREEN, Advice.RUNNING)

    def test_now_within_five_minutes(self) -> None:
        r = recommend(NOW + timedelta(minutes=5), NOW, 1)
        assert (r.color, r.advice) == (Color.GREEN, Advice.NOW)

    def test_later_today(self) -> None:
        r = recommend(NOW + timedelta(hours=3), NOW, 1)
        assert (r.color, r.advice) == (Color.YELLOW, Advice.TODAY)

    def test_tomorrow_within_wait_days(self) -> None:
        r = recommend(NOW + timedelta(days=1), NOW, 1)
        assert (r.color, r.advice) == (Color.ORANGE, Advice.TOMORROW)

    def test_beyond_wait_days_is_blue(self) -> None:
        r = recommend(NOW + timedelta(days=2), NOW, 1)
        assert (r.color, r.advice) == (Color.BLUE, Advice.DAY_AFTER_TOMORROW)
        r = recommend(NOW + timedelta(days=4), NOW, 6)
        assert (r.color, r.advice) == (Color.ORANGE, Advice.WEEKDAY)

    def test_no_start_needs_grid(self) -> None:
        r = recommend(None, NOW, 1)
        assert (r.start, r.color, r.advice) == (None, Color.BLUE, Advice.GRID_NEEDED)
