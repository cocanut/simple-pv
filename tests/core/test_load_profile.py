"""Load profile core."""

from __future__ import annotations

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from custom_components.simple_pv.core.load_profile import hourly_profile, overall_mean

TZ = ZoneInfo("Europe/Berlin")


def test_average_per_local_hour() -> None:
    # 11: mean per local hour over all days
    day1 = datetime(2026, 3, 1, 7, tzinfo=TZ)
    samples = [
        (day1, 400.0),
        (day1 + timedelta(days=1), 600.0),
        (day1.replace(hour=8), 300.0),
    ]
    assert hourly_profile(samples) == {7: 500, 8: 300}


def test_overall_mean() -> None:
    day = datetime(2026, 3, 1, 7, tzinfo=TZ)
    assert overall_mean([(day, 400.0), (day, 600.0)]) == 500
    assert overall_mean([]) is None
