"""Coordinator: reads inputs and runs the calculation cores every minute.

Robustness rules:
- A missing, unknown or implausible input never raises. Values that depend on
  it become unknown; the "inputs" diagnostic sensor names the problem.
- If the PV forecast disappears briefly (for example after a restart of the
  forecast integration), the last good forecast is used for up to one hour.
- If the statistics cannot be read, the last load profile is kept.
- Any unexpected error marks the entities unavailable for that minute instead
  of stopping the integration.
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import StrEnum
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
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .archive import LearningArchive
from .const import (
    CONF_BATTERY_CHARGE_POWER,
    CONF_BATTERY_DISCHARGE_POWER,
    CONF_BATTERY_SOC,
    CONF_CONSUMPTION_POWER,
    CONF_FORECAST_P10,
    CONF_FORECAST_P50,
    CONF_FORECAST_P90,
    CONF_GRID_EXPORT_POWER,
    CONF_GRID_IMPORT_POWER,
    CURVE_FACTORS,
    DEFAULT_SETTINGS,
    DOMAIN,
    ENTRY_SETTINGS,
    FORECAST_HOLD,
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
    usable_soc,
)
from .core.load_profile import hourly_profile
from .core.models import SLOT, Battery, ForecastSlot, LoadModel, Quantile
from .core.surplus import Inputs
from .forecast_source import async_read_forecast, fill_gaps, merge_quantiles
from .surplus_control import LoadStatus, SurplusRunner

_LOGGER = logging.getLogger(__name__)

type SimplePvConfigEntry = ConfigEntry[SimplePvCoordinator]


class Hint(StrEnum):
    """Something worth knowing about an input that is not an error."""

    NO_QUANTILES = "no_quantiles"  # forecast without P10/P90


class Problem(StrEnum):
    """Why an input could not be used."""

    MISSING = "missing"  # entity does not exist
    UNAVAILABLE = "unavailable"  # unknown or unavailable
    NOT_A_NUMBER = "not_a_number"
    OUT_OF_RANGE = "out_of_range"
    NO_FORECAST = "no_forecast"
    STALE_FORECAST = "stale_forecast"  # using the last good forecast
    NO_STATISTICS = "no_statistics"  # load profile could not be read


@dataclass
class CurvePoint:
    """Forecast at one time; None = not available.

    ``p10``/``p50``/``p90``: state of charge in percent per curve at ``time``.
    ``pv_p10``/``pv_p50``/``pv_p90``: PV forecast in kW, the mean of the
    30-minute slot that runs from ``time`` on.
    """

    time: datetime
    p10: float | None = None
    p50: float | None = None
    p90: float | None = None
    pv_p10: float | None = None
    pv_p50: float | None = None
    pv_p90: float | None = None


@dataclass
class ForecastData:
    """Everything the battery forecast entities show."""

    soc: float | None = None
    reserve_today: float | None = None
    surely_full: bool | None = None
    tomorrow: DayOutlook | None = None
    full_at: datetime | None = None
    empty_at: datetime | None = None
    curve: list[CurvePoint] = field(default_factory=list)
    has_quantiles: bool = False
    profile_w: dict[int, float] = field(default_factory=dict)
    problems: dict[str, Problem] = field(default_factory=dict)
    hints: dict[str, Hint] = field(default_factory=dict)
    # surplus control: free power in W and the state of each load
    free_w: float | None = None
    loads: dict[str, LoadStatus] = field(default_factory=dict)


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
        self.settings: dict[Setting, Any] = dict(DEFAULT_SETTINGS)
        for setting, key in ENTRY_SETTINGS.items():
            if (value := self.config.get(key)) is not None:
                self.settings[setting] = float(value)
        self._profile: dict[int, float] = {}
        self._profile_loaded: datetime | None = None
        self._profile_ok = True
        # the forecast slots of the last minute, for the learning archive
        self.slots: list[ForecastSlot] = []
        self._last_slots: list[ForecastSlot] = []
        self._last_slots_at: datetime | None = None
        self._surely_full = _Debounce(SURELY_FULL_ON_DELAY, SURELY_FULL_OFF_DELAY)
        self.surplus = SurplusRunner(hass, entry)
        self.learning = LearningArchive(hass, self)

    @property
    def config(self) -> dict[str, Any]:
        """Answers of the setup wizard, changed by "Configure"."""
        return {**self.config_entry.data, **self.config_entry.options}

    def sync_entry_settings(self) -> None:
        """Take over wizard settings changed by "Configure"."""
        for setting, key in ENTRY_SETTINGS.items():
            if (value := self.config.get(key)) is not None:
                self.settings[setting] = float(value)

    async def async_set_setting(self, key: Setting, value: Any) -> None:
        """Change a setting from a number or select entity and recalculate.

        Wizard settings are also written to the config entry, so "Configure"
        shows the same value.
        """
        self.settings[key] = value
        if (conf := ENTRY_SETTINGS.get(key)) is not None and self.config.get(
            conf
        ) != value:
            self.hass.config_entries.async_update_entry(
                self.config_entry,
                options={**self.config_entry.options, conf: value},
            )
        await self.async_request_refresh()

    def _setting(self, key: Setting) -> float:
        return float(self.settings[key])

    @property
    def battery(self) -> Battery:
        """Battery properties from the settings."""
        return Battery(
            capacity_kwh=self._setting(Setting.CAPACITY),
            charge_efficiency=self._setting(Setting.CHARGE_EFFICIENCY) / 100,
            discharge_efficiency=self._setting(Setting.DISCHARGE_EFFICIENCY) / 100,
            max_charge_kw=self._setting(Setting.MAX_CHARGE_POWER),
            max_discharge_kw=self._setting(Setting.MAX_DISCHARGE_POWER),
            min_soc=self._setting(Setting.MIN_SOC),
        )

    def _load(self, factor: float) -> LoadModel:
        return LoadModel(
            profile_w=self._profile,
            fallback_w=self._setting(Setting.FALLBACK_LOAD),
            factor=factor,
        )

    # ----------------------------------------------------------------- inputs

    def _read(
        self, key: str, problems: dict[str, Problem]
    ) -> tuple[float, str | None] | None:
        """Return (value, unit) of an input entity, or None and note why."""
        entity_id = self.config.get(key)
        if not entity_id:
            return None
        state = self.hass.states.get(entity_id)
        if state is None:
            problems[entity_id] = Problem.MISSING
            return None
        if state.state in (STATE_UNKNOWN, STATE_UNAVAILABLE, ""):
            problems[entity_id] = Problem.UNAVAILABLE
            return None
        try:
            value = float(state.state)
        except ValueError:
            problems[entity_id] = Problem.NOT_A_NUMBER
            return None
        if not math.isfinite(value):
            problems[entity_id] = Problem.NOT_A_NUMBER
            return None
        return value, state.attributes.get(ATTR_UNIT_OF_MEASUREMENT)

    def _soc(self, problems: dict[str, Problem]) -> float | None:
        read = self._read(CONF_BATTERY_SOC, problems)
        if read is None:
            return None
        value, _ = read
        if not 0 <= value <= 100:
            problems[self.config[CONF_BATTERY_SOC]] = Problem.OUT_OF_RANGE
            return None
        return value

    def power_kw(self, key: str, problems: dict[str, Problem]) -> float | None:
        """Power in kW; W, kW and MW are converted, negative values count as 0."""
        read = self._read(key, problems)
        if read is None:
            return None
        value, unit = read
        factors: dict[str, float] = {
            UnitOfPower.KILO_WATT: 1.0,
            UnitOfPower.MEGA_WATT: 1000.0,
        }
        factor = factors.get(str(unit), 0.001)
        return max(value * factor, 0.0)

    async def _async_load_profile(self, now: datetime) -> None:
        if self._profile_loaded and now - self._profile_loaded < PROFILE_REFRESH:
            return
        self._profile_loaded = now
        entity_id = self.config[CONF_CONSUMPTION_POWER]
        start = dt_util.as_utc(now - timedelta(days=PROFILE_DAYS))
        try:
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
        except Exception:
            _LOGGER.warning("Could not read statistics of %s", entity_id, exc_info=True)
            self._profile_ok = False
            return
        samples = [
            (dt_util.as_local(dt_util.utc_from_timestamp(row["start"])), mean)
            for row in stats.get(entity_id, [])
            if (mean := row.get("mean")) is not None
        ]
        self._profile = hourly_profile(samples)
        self._profile_ok = True

    async def _async_source(self, key: str) -> list[ForecastSlot] | None:
        entity_id = self.config.get(key)
        if not entity_id:
            return None
        try:
            return await async_read_forecast(self.hass, entity_id)
        except Exception:
            _LOGGER.warning("Could not read forecast of %s", entity_id, exc_info=True)
            return []

    async def _async_slots(
        self, now: datetime, problems: dict[str, Problem]
    ) -> list[ForecastSlot]:
        median = await self._async_source(CONF_FORECAST_P50) or []
        low = await self._async_source(CONF_FORECAST_P10)
        high = await self._async_source(CONF_FORECAST_P90)
        slots = fill_gaps(merge_quantiles(median, low, high), now)
        self.slots = slots
        if slots:
            self._last_slots, self._last_slots_at = slots, now
            return slots
        entity_id = self.config[CONF_FORECAST_P50]
        if self._last_slots_at and now - self._last_slots_at <= FORECAST_HOLD:
            problems[entity_id] = Problem.STALE_FORECAST
            return fill_gaps(self._last_slots, now)
        problems[entity_id] = Problem.NO_FORECAST
        return []

    # ------------------------------------------------------------ calculation

    async def _async_update_data(self) -> ForecastData:
        try:
            return await self._async_calculate()
        except Exception as err:
            _LOGGER.exception("Battery forecast failed")
            raise UpdateFailed(str(err)) from err

    async def _async_calculate(self) -> ForecastData:
        now = dt_util.now()
        problems: dict[str, Problem] = {}
        data = await self._async_forecast(now, problems)
        inputs = Inputs(
            export_w=self._power_w(CONF_GRID_EXPORT_POWER, problems),
            import_w=self._power_w(CONF_GRID_IMPORT_POWER, problems),
            charge_w=self._power_w(CONF_BATTERY_CHARGE_POWER, problems),
            discharge_w=self._power_w(CONF_BATTERY_DISCHARGE_POWER, problems),
            surely_full=bool(data.surely_full),
        )
        data.free_w = await self.surplus.async_step(now, inputs, self.settings)
        data.loads = dict(self.surplus.status)
        # learning data in the background: it never delays or stops the control
        self.learning.schedule_step(now, data)
        return data

    async def async_sunset(self) -> None:
        """Sunset: switch off the loads in mode auto."""
        await self.surplus.async_sunset()
        if self.data is not None:
            self.data.loads = dict(self.surplus.status)
            self.async_update_listeners()

    def _power_w(self, key: str, problems: dict[str, Problem]) -> float | None:
        kw = self.power_kw(key, problems)
        return None if kw is None else kw * 1000

    async def _async_forecast(
        self, now: datetime, problems: dict[str, Problem]
    ) -> ForecastData:
        await self._async_load_profile(now)
        if not self._profile_ok:
            problems[self.config[CONF_CONSUMPTION_POWER]] = Problem.NO_STATISTICS
        battery = self.battery
        soc = self._soc(problems)
        charge = self.power_kw(CONF_BATTERY_CHARGE_POWER, problems)
        discharge = self.power_kw(CONF_BATTERY_DISCHARGE_POWER, problems)
        slots = await self._async_slots(now, problems)
        data = ForecastData(
            soc=soc,
            has_quantiles=any(s.p10 is not None or s.p90 is not None for s in slots),
            profile_w=self._profile,
            problems=problems,
        )
        if slots and not data.has_quantiles:
            data.hints[self.config[CONF_FORECAST_P50]] = Hint.NO_QUANTILES
        if soc is None:
            return data

        if charge is not None and (m := minutes_until_full(soc, battery, charge)):
            data.full_at = now + timedelta(minutes=m)
        if discharge is not None and (
            m := minutes_until_empty(soc, battery, discharge)
        ):
            data.empty_at = now + timedelta(minutes=m)

        if not slots:
            return data
        full_soc = self._setting(Setting.FULL_SOC)
        control_load = self._load(self._setting(Setting.LOAD_FACTOR))
        quantile = Quantile(self.settings[Setting.CONTROL_QUANTILE])
        data.reserve_today = reserve_today(
            slots, now, soc, battery, control_load, quantile
        )
        # with a discharge limit, "full" refers to the usable state of charge
        raw_full = surely_full(
            data.reserve_today,
            self._setting(Setting.RESERVE_BUFFER),
            usable_soc(soc, self._setting(Setting.EMPTY_SOC)),
            currently_on=self._surely_full.state,
            full_soc=full_soc,
            hysteresis=self._setting(Setting.RESERVE_HYSTERESIS),
        )
        data.surely_full = self._surely_full.update(raw_full, now)

        median = simulate(slots, now, soc, battery, control_load, Quantile.P50)
        tomorrow = now + timedelta(days=1)
        data.tomorrow = day_outlook(median, tomorrow, battery, full_soc)
        data.curve = self._curve(slots, now, soc, battery, data.has_quantiles)
        return data

    def _curve(
        self,
        slots: list[ForecastSlot],
        now: datetime,
        soc: float,
        battery: Battery,
        has_quantiles: bool,
    ) -> list[CurvePoint]:
        """All three curves with quantiles, otherwise the P50 curve, plus PV."""
        wanted = list(Quantile) if has_quantiles else [Quantile.P50]
        sims = {
            q: simulate(
                slots,
                now,
                soc,
                battery,
                self._load(self._setting(CURVE_FACTORS[q])),
                q,
            )
            for q in wanted
        }
        cap = battery.capacity_kwh
        future = [s for s in slots if s.start + SLOT > now]
        if not future:
            return []
        # Each point holds the state of charge AT its time (agreed 16 Dec
        # 2026): now the current one, then the end of every slot. Before,
        # the end of a slot was shown at its start, 30 minutes too early.
        points = [CurvePoint(time=now)]
        points += [CurvePoint(time=slot.start + SLOT) for slot in future]
        for q in wanted:
            setattr(points[0], q.value, round(soc, 1))
            for point, sim_slot in zip(points[1:], sims[q], strict=True):
                setattr(point, q.value, round(sim_slot.soc_kwh / cap * 100, 1))
        # PV: the mean of the slot from this point on; the last point keeps
        # the last slot's value, so every point has one
        for point, slot in zip(points, [*future, future[-1]], strict=True):
            point.pv_p50 = round(slot.p50, 3)
            if has_quantiles:
                point.pv_p10 = round(slot.pv(Quantile.P10), 3)
                point.pv_p90 = round(slot.pv(Quantile.P90), 3)
        return points
