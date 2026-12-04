"""Coordinator: reads inputs and runs the calculation cores every minute."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from homeassistant.components.recorder.statistics import statistics_during_period
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    ATTR_UNIT_OF_MEASUREMENT,
    STATE_UNAVAILABLE,
    STATE_UNKNOWN,
    UnitOfPower,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.recorder import get_instance
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from homeassistant.util import dt as dt_util

from .const import (
    CONF_BATTERY_CAPACITY,
    CONF_BATTERY_CHARGE_POWER,
    CONF_BATTERY_DISCHARGE_POWER,
    CONF_BATTERY_SOC,
    CONF_CONSUMPTION_POWER,
    CONF_FORECAST_P10,
    CONF_FORECAST_P50,
    CONF_FORECAST_P90,
    CURVE_LOAD_FACTORS,
    DEFAULT_SETTINGS,
    DOMAIN,
    PROFILE_DAYS,
    PROFILE_REFRESH,
    SURELY_FULL_OFF_DELAY,
    SURELY_FULL_ON_DELAY,
    Setting,
)
from .core.forecast import (
    DayOutlook,
    day_outlook,
    minutes_until_empty,
    minutes_until_full,
    reserve_today,
    simulate,
    surely_full,
)
from .core.load_profile import hourly_profile, overall_mean
from .core.models import Battery, ForecastSlot, LoadModel, Quantile
from .forecast_source import async_read_forecast, fill_gaps, merge_quantiles

_LOGGER = logging.getLogger(__name__)

type SimplePvConfigEntry = ConfigEntry[SimplePvCoordinator]


@dataclass
class CurvePoint:
    """Forecast state of charge (percent) per quantile at one time."""

    time: datetime
    p10: float
    p50: float
    p90: float


@dataclass
class ForecastData:
    """Everything the battery forecast entities show."""

    soc: float | None = None
    reserve_today: float | None = None
    surely_full: bool = False
    tomorrow: DayOutlook | None = None
    full_at: datetime | None = None
    empty_at: datetime | None = None
    curve: list[CurvePoint] = field(default_factory=list)
    has_quantiles: bool = False
    profile_w: dict[int, float] = field(default_factory=dict)


@dataclass
class _Debounce:
    """Turns a raw boolean into a delayed one (like delay_on/delay_off)."""

    on_delay: timedelta
    off_delay: timedelta
    state: bool = False
    pending_since: datetime | None = None

    def update(self, raw: bool, now: datetime) -> bool:
        if raw == self.state:
            self.pending_since = None
            return self.state
        if self.pending_since is None:
            self.pending_since = now
        delay = self.on_delay if raw else self.off_delay
        if now - self.pending_since >= delay:
            self.state = raw
            self.pending_since = None
        return self.state


class SimplePvCoordinator(DataUpdateCoordinator[ForecastData]):
    """Run the battery forecast every minute."""

    config_entry: SimplePvConfigEntry

    def __init__(self, hass: HomeAssistant, entry: SimplePvConfigEntry) -> None:
        """Set up with default settings until the setting entities restore."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=timedelta(minutes=1),
        )
        self.settings: dict[Setting, Any] = {
            **DEFAULT_SETTINGS,
            Setting.CAPACITY: float(entry.data[CONF_BATTERY_CAPACITY]),
        }
        self._profile: dict[int, float] = {}
        self._profile_mean: float | None = None
        self._profile_loaded: datetime | None = None
        self._surely_full = _Debounce(SURELY_FULL_ON_DELAY, SURELY_FULL_OFF_DELAY)

    async def async_set_setting(self, key: Setting, value: Any) -> None:
        """Change a setting from a number or select entity and recalculate."""
        self.settings[key] = value
        await self.async_request_refresh()

    @property
    def battery(self) -> Battery:
        """Battery properties from configuration and settings."""
        return Battery(
            capacity_kwh=float(self.settings[Setting.CAPACITY]),
            efficiency=float(self.settings[Setting.EFFICIENCY]) / 100,
            max_power_kw=float(self.settings[Setting.MAX_POWER]),
            min_soc=float(self.settings[Setting.MIN_SOC]),
        )

    def _load(self, factor: float) -> LoadModel:
        return LoadModel(
            profile_w=self._profile,
            fallback_w=self._profile_mean or 500.0,
            factor=factor,
        )

    def _number(self, key: str) -> float | None:
        entity_id = self.config_entry.data.get(key)
        state = self.hass.states.get(entity_id) if entity_id else None
        if state is None or state.state in (STATE_UNKNOWN, STATE_UNAVAILABLE):
            return None
        try:
            return float(state.state)
        except ValueError:
            return None

    def _power_kw(self, key: str) -> float | None:
        value = self._number(key)
        if value is None:
            return None
        entity_id = self.config_entry.data[key]
        state = self.hass.states.get(entity_id)
        unit = state.attributes.get(ATTR_UNIT_OF_MEASUREMENT) if state else None
        return value if unit == UnitOfPower.KILO_WATT else value / 1000

    async def _async_load_profile(self, now: datetime) -> None:
        if self._profile_loaded and now - self._profile_loaded < PROFILE_REFRESH:
            return
        entity_id = self.config_entry.data[CONF_CONSUMPTION_POWER]
        start = dt_util.as_utc(now - timedelta(days=PROFILE_DAYS))
        stats = await get_instance(self.hass).async_add_executor_job(
            statistics_during_period,
            self.hass,
            start,
            None,
            {entity_id},
            "hour",
            {"power": UnitOfPower.WATT},
            {"mean"},
        )
        samples = [
            (dt_util.as_local(dt_util.utc_from_timestamp(row["start"])), mean)
            for row in stats.get(entity_id, [])
            if (mean := row.get("mean")) is not None
        ]
        self._profile = hourly_profile(samples)
        self._profile_mean = overall_mean(samples)
        self._profile_loaded = now

    async def _async_slots(self, now: datetime) -> tuple[list[ForecastSlot], bool]:
        data = self.config_entry.data
        median = await async_read_forecast(self.hass, data[CONF_FORECAST_P50])
        low = (
            await async_read_forecast(self.hass, data[CONF_FORECAST_P10])
            if data.get(CONF_FORECAST_P10)
            else None
        )
        high = (
            await async_read_forecast(self.hass, data[CONF_FORECAST_P90])
            if data.get(CONF_FORECAST_P90)
            else None
        )
        slots = fill_gaps(merge_quantiles(median, low, high), now)
        has_quantiles = any(s.p10 is not None or s.p90 is not None for s in slots)
        return slots, has_quantiles

    async def _async_update_data(self) -> ForecastData:
        now = dt_util.now()
        await self._async_load_profile(now)
        battery = self.battery
        soc = self._number(CONF_BATTERY_SOC)
        charge = self._power_kw(CONF_BATTERY_CHARGE_POWER)
        discharge = self._power_kw(CONF_BATTERY_DISCHARGE_POWER)
        slots, has_quantiles = await self._async_slots(now)
        factor = float(self.settings[Setting.LOAD_FACTOR])
        data = ForecastData(has_quantiles=has_quantiles, profile_w=self._profile)
        if soc is None:
            return data
        data.soc = soc

        if minutes := minutes_until_full(soc, battery, charge or 0):
            data.full_at = now + timedelta(minutes=minutes)
        if minutes := minutes_until_empty(soc, battery, discharge or 0):
            data.empty_at = now + timedelta(minutes=minutes)

        if not slots:
            return data
        quantile = Quantile(self.settings[Setting.CONTROL_QUANTILE])
        data.reserve_today = reserve_today(
            slots, now, soc, battery, self._load(factor), quantile
        )
        raw_full = surely_full(
            data.reserve_today,
            float(self.settings[Setting.RESERVE_BUFFER]),
            soc,
            currently_on=self._surely_full.state,
        )
        data.surely_full = self._surely_full.update(raw_full, now)

        curves = {
            q: simulate(slots, now, soc, battery, self._load(f), q)
            for q, f in CURVE_LOAD_FACTORS.items()
        }
        median_sim = simulate(slots, now, soc, battery, self._load(factor))
        data.tomorrow = day_outlook(median_sim, now + timedelta(days=1), battery)
        cap = battery.capacity_kwh
        data.curve = [
            CurvePoint(
                time=p50.start,
                p10=round(p10.soc_kwh / cap * 100, 1),
                p50=round(p50.soc_kwh / cap * 100, 1),
                p90=round(p90.soc_kwh / cap * 100, 1),
            )
            for p10, p50, p90 in zip(
                curves[Quantile.P10],
                curves[Quantile.P50],
                curves[Quantile.P90],
                strict=True,
            )
        ]
        return data
