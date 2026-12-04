"""Learned household load profile."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable
from datetime import datetime


def hourly_profile(samples: Iterable[tuple[datetime, float]]) -> dict[int, float]:
    """Average hourly mean power (W) per local hour of day.

    ``samples`` are (hour start in local time, mean power in W), usually the
    hourly long-term statistics of the last 14 days.
    """
    buckets: dict[int, list[float]] = defaultdict(list)
    for start, mean in samples:
        buckets[start.hour].append(mean)
    return {hour: round(sum(v) / len(v)) for hour, v in sorted(buckets.items())}


def overall_mean(samples: Iterable[tuple[datetime, float]]) -> float | None:
    """Mean power (W) over all samples, used where an hour is missing."""
    values = [mean for _, mean in samples]
    return round(sum(values) / len(values)) if values else None
