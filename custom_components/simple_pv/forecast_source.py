"""Read PV forecasts from other integrations as 30-minute slots.

Two kinds of sources are supported:

- Entities with a ``detailedForecast`` attribute (Solcast). All entities of the
  same integration entry are read, so today and the following days are found
  automatically. The P10 and P90 values in that attribute are used as well.
- Integrations with an energy platform solar forecast (Forecast.Solar and
  others that feed the energy dashboard). Hourly values are split into two
  30-minute slots.
"""

from __future__ import annotations

import logging
import math
from collections.abc import Iterable, Mapping
from datetime import datetime, timedelta
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.loader import async_get_integration
from homeassistant.util import dt as dt_util

from .core.models import SLOT, ForecastSlot

_LOGGER = logging.getLogger(__name__)

DETAILED = "detailedForecast"


def _as_local(value: Any) -> datetime | None:
    if isinstance(value, datetime):
        return dt_util.as_local(value)
    if isinstance(value, str):
        parsed = dt_util.parse_datetime(value)
        return dt_util.as_local(parsed) if parsed else None
    return None


def _float(value: Any) -> float | None:
    try:
        number = float(value)
    except TypeError, ValueError:
        return None
    return number if math.isfinite(number) else None


def slots_from_detailed(entries: Iterable[Mapping[str, Any]]) -> list[ForecastSlot]:
    """Convert Solcast ``detailedForecast`` entries (kW per 30 min)."""
    slots: dict[datetime, ForecastSlot] = {}
    for entry in entries:
        if not isinstance(entry, Mapping):
            continue
        start = _as_local(entry.get("period_start"))
        p50 = _float(entry.get("pv_estimate"))
        if start is None or p50 is None:
            continue
        slots[start] = ForecastSlot(
            start=start,
            p50=p50,
            p10=_float(entry.get("pv_estimate10")),
            p90=_float(entry.get("pv_estimate90")),
        )
    return [slots[k] for k in sorted(slots)]


def slots_from_wh_periods(wh_periods: Mapping[str, float]) -> list[ForecastSlot]:
    """Convert energy platform forecasts (Wh per period) to 30-minute slots."""
    points = sorted(
        (start, wh)
        for key, value in wh_periods.items()
        if (start := _as_local(key)) is not None and (wh := _float(value)) is not None
    )
    slots: list[ForecastSlot] = []
    for i, (start, wh) in enumerate(points):
        period = points[i + 1][0] - start if i + 1 < len(points) else timedelta(hours=1)
        if period <= timedelta(0) or period > timedelta(hours=1):
            period = timedelta(hours=1)
        kw = wh / 1000 / (period / timedelta(hours=1))
        slots.extend(
            ForecastSlot(start=start + n * SLOT, p50=kw) for n in range(period // SLOT)
        )
    return slots


async def async_read_forecast(
    hass: HomeAssistant, entity_id: str
) -> list[ForecastSlot]:
    """Return all forecast slots the source behind ``entity_id`` provides."""
    state = hass.states.get(entity_id)
    registry = er.async_get(hass)
    entry = registry.async_get(entity_id)

    # The 30-minute curve (Solcast "detailedForecast"): from the chosen sensor
    # and every other sensor of the same integration entry. So any sensor of
    # that integration works, even one that only holds daily sums.
    entity_ids = [entity_id]
    if entry is not None and entry.config_entry_id is not None:
        entity_ids += [
            e.entity_id
            for e in er.async_entries_for_config_entry(registry, entry.config_entry_id)
            if e.entity_id != entity_id
        ]
    entries: list[Mapping[str, Any]] = []
    for eid in entity_ids:
        other = hass.states.get(eid)
        if other is not None and isinstance(other.attributes.get(DETAILED), list):
            entries.extend(other.attributes[DETAILED])
    if entries or (state is not None and DETAILED in state.attributes):
        return slots_from_detailed(entries)

    if entry is None or entry.config_entry_id is None:
        return []
    try:
        integration = await async_get_integration(hass, entry.platform)
        platform = await integration.async_get_platform("energy")
    except ImportError:
        return []
    getter = getattr(platform, "async_get_solar_forecast", None)
    if getter is None:
        return []
    forecast = await getter(hass, entry.config_entry_id)
    if not forecast:
        return []
    wh_hours = forecast.get("wh_hours")
    return slots_from_wh_periods(wh_hours) if isinstance(wh_hours, Mapping) else []


def merge_quantiles(
    median: list[ForecastSlot],
    low: list[ForecastSlot] | None = None,
    high: list[ForecastSlot] | None = None,
) -> list[ForecastSlot]:
    """Add separately configured P10/P90 forecasts to the median slots.

    A P10 source that carries its own quantiles (Solcast: the same sensor can be
    chosen for P10, P50 and P90) gives its P10 values, else its median. Likewise
    for P90.
    """
    low_by_start = {s.start: s.p10 if s.p10 is not None else s.p50 for s in low or []}
    high_by_start = {s.start: s.p90 if s.p90 is not None else s.p50 for s in high or []}
    return [
        ForecastSlot(
            start=s.start,
            p50=s.p50,
            p10=low_by_start.get(s.start, s.p10),
            p90=high_by_start.get(s.start, s.p90),
        )
        for s in median
    ]


def fill_gaps(slots: list[ForecastSlot], now: datetime) -> list[ForecastSlot]:
    """Return a gapless 30-minute grid from the current slot to the last day's end.

    Sources often leave out night slots (zero PV). Missing slots get 0 kW, so
    the simulation still counts the household load at night.
    """
    if not slots:
        return []
    by_start = {s.start: s for s in slots}
    current = now.replace(minute=0 if now.minute < 30 else 30, second=0, microsecond=0)
    last_day = max(by_start).date()
    end = datetime.combine(
        last_day + timedelta(days=1), datetime.min.time(), now.tzinfo
    )
    grid: list[ForecastSlot] = []
    while current < end:
        grid.append(by_start.get(current) or ForecastSlot(start=current, p50=0.0))
        current = dt_util.as_local(current + SLOT)
    return grid
