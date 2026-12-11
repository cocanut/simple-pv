"""Surplus loads in Home Assistant: read the loads, run the controller, switch.

The rules live in ``core/surplus.py``. This module only connects them to
Home Assistant:

- Each load is a config subentry ("Add surplus load"). Its settings are the
  subentry data; the load's entities change them there.
- Every minute the coordinator calls :meth:`SurplusRunner.step`. Loads in
  mode "auto" are switched with ``turn_on``/``turn_off`` of their switch.
  Loads in mode "manual" are never switched; they only get a recommendation.
- While a load runs, its measured power is kept (one value per minute) to
  learn its rated power: the median of the last hour, in 10 W steps.
- At sunset every load in mode "auto" is switched off.
"""

from __future__ import annotations

import logging
from collections import deque
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import TYPE_CHECKING, Any

from homeassistant.config_entries import ConfigSubentry
from homeassistant.const import (
    ATTR_ENTITY_ID,
    ATTR_UNIT_OF_MEASUREMENT,
    SERVICE_TURN_OFF,
    SERVICE_TURN_ON,
    STATE_OFF,
    STATE_ON,
    UnitOfPower,
)
from homeassistant.core import HomeAssistant

from .const import (
    CONF_LOAD_LEARN,
    CONF_LOAD_MIN_PAUSE,
    CONF_LOAD_MIN_RUN,
    CONF_LOAD_MODE,
    CONF_LOAD_POWER,
    CONF_LOAD_PRIORITY,
    CONF_LOAD_RATED,
    CONF_LOAD_SWITCH,
    CONF_LOAD_THRESHOLD,
    LEARN_SAMPLES,
    LOAD_DEFAULTS,
    SUBENTRY_LOAD,
    Setting,
)
from .core.surplus import (
    Inputs,
    Load,
    Reason,
    Strategy,
    SurplusController,
    SurplusSettings,
    learned_rated_power,
)

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry

_LOGGER = logging.getLogger(__name__)


@dataclass
class LoadStatus:
    """What the load entities show; None = unknown."""

    recommended: bool | None = None
    reason: Reason | None = None


def load_subentries(entry: ConfigEntry) -> dict[str, ConfigSubentry]:
    """Return the surplus loads of an entry, oldest first."""
    return {
        sid: sub
        for sid, sub in entry.subentries.items()
        if sub.subentry_type == SUBENTRY_LOAD
    }


def load_config(subentry: ConfigSubentry) -> dict[str, Any]:
    """Return the settings of one load, with defaults for keys added later."""
    return {**LOAD_DEFAULTS, **subentry.data}


def next_priority(entry: ConfigEntry) -> int:
    """Priority for a new load: one after the least important one."""
    priorities = [
        int(load_config(sub).get(CONF_LOAD_PRIORITY, 0))
        for sub in load_subentries(entry).values()
    ]
    return max(priorities, default=0) + 1


def surplus_settings(settings: dict[Setting, Any]) -> SurplusSettings:
    """Central settings of the controller from the setting entities."""

    def minutes(key: Setting) -> timedelta:
        return timedelta(minutes=float(settings[key]))

    return SurplusSettings(
        on_buffer_w=float(settings[Setting.SURPLUS_ON_BUFFER]),
        on_delay=minutes(Setting.SURPLUS_ON_DELAY),
        on_interval=minutes(Setting.SURPLUS_ON_INTERVAL),
        switch_interval=minutes(Setting.SURPLUS_SWITCH_INTERVAL),
        discharge_limit_w=float(settings[Setting.SURPLUS_DISCHARGE_LIMIT]),
        discharge_delay=minutes(Setting.SURPLUS_DISCHARGE_DELAY),
        import_limit_w=float(settings[Setting.SURPLUS_IMPORT_LIMIT]),
        import_delay=minutes(Setting.SURPLUS_IMPORT_DELAY),
        low_w=float(settings[Setting.SURPLUS_LOW]),
        low_delay=minutes(Setting.SURPLUS_LOW_DELAY),
        strategy=Strategy(settings[Setting.SURPLUS_STRATEGY]),
        smart_delay=minutes(Setting.SURPLUS_SMART_DELAY),
    )


def _power_w(hass: HomeAssistant, entity_id: str | None) -> float | None:
    """Measured power in W, or None without a usable sensor."""
    if not entity_id or (state := hass.states.get(entity_id)) is None:
        return None
    try:
        value = float(state.state)
    except ValueError:
        return None
    unit = state.attributes.get(ATTR_UNIT_OF_MEASUREMENT)
    factors: dict[str, float] = {
        UnitOfPower.KILO_WATT: 1000.0,
        UnitOfPower.MEGA_WATT: 1e6,
    }
    return max(value * factors.get(str(unit), 1.0), 0.0)


class SurplusRunner:
    """Keeps the controller and the learned samples between minutes."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        """Start without history."""
        self.hass = hass
        self.entry = entry
        self.controller = SurplusController()
        self.status: dict[str, LoadStatus] = {}
        self._samples: dict[str, deque[float]] = {}

    def _loads(self, now: datetime) -> list[Load]:
        """Return the loads whose switch can be read this minute."""
        loads: list[Load] = []
        for order, (sid, sub) in enumerate(load_subentries(self.entry).items()):
            conf = load_config(sub)
            state = self.hass.states.get(conf[CONF_LOAD_SWITCH])
            if state is None or state.state not in (STATE_ON, STATE_OFF):
                self.status[sid] = LoadStatus(reason=Reason.NO_DATA)
                continue
            loads.append(
                Load(
                    id=sid,
                    priority=int(conf.get(CONF_LOAD_PRIORITY, order + 1)),
                    rated_w=float(conf[CONF_LOAD_RATED]),
                    switch_on=state.state == STATE_ON,
                    changed=min(state.last_changed, now),
                    power_w=_power_w(self.hass, conf.get(CONF_LOAD_POWER)),
                    auto=conf[CONF_LOAD_MODE] == "auto",
                    run_threshold_w=float(conf[CONF_LOAD_THRESHOLD]),
                    min_run=timedelta(minutes=float(conf[CONF_LOAD_MIN_RUN])),
                    min_pause=timedelta(minutes=float(conf[CONF_LOAD_MIN_PAUSE])),
                    order=order,
                )
            )
        return loads

    async def async_step(
        self, now: datetime, inputs: Inputs, settings: dict[Setting, Any]
    ) -> float | None:
        """Run one minute; switch auto loads; return the free power."""
        self.controller.settings = surplus_settings(settings)
        subentries = load_subentries(self.entry)
        self.status = {
            sid: status for sid, status in self.status.items() if sid in subentries
        }
        loads = self._loads(now)
        decision = self.controller.step(now, inputs, loads)
        for load in loads:
            self.status[load.id] = LoadStatus(
                recommended=decision.recommended.get(load.id),
                reason=decision.reasons.get(load.id),
            )
            self._learn(subentries[load.id], load)
        if decision.turn_on:
            await self._async_switch(subentries[decision.turn_on], SERVICE_TURN_ON)
        if decision.turn_off:
            await self._async_switch(subentries[decision.turn_off], SERVICE_TURN_OFF)
        return decision.free_w

    async def async_sunset(self) -> None:
        """Switch off every load in mode auto that is on."""
        for sid, sub in load_subentries(self.entry).items():
            conf = load_config(sub)
            state = self.hass.states.get(conf[CONF_LOAD_SWITCH])
            if conf[CONF_LOAD_MODE] != "auto" or state is None:
                continue
            if state.state == STATE_ON:
                self.status[sid] = LoadStatus(recommended=False, reason=Reason.SUNSET)
                await self._async_switch(sub, SERVICE_TURN_OFF)

    async def _async_switch(self, subentry: ConfigSubentry, service: str) -> None:
        entity_id = load_config(subentry)[CONF_LOAD_SWITCH]
        _LOGGER.debug("Surplus control: %s %s", service, entity_id)
        await self.hass.services.async_call(
            entity_id.split(".", 1)[0],
            service,
            {ATTR_ENTITY_ID: entity_id},
            blocking=False,
        )

    def _learn(self, subentry: ConfigSubentry, load: Load) -> None:
        """Keep the power while the load runs; store a changed rated power."""
        conf = load_config(subentry)
        if not conf[CONF_LOAD_LEARN] or load.power_w is None or not load.running:
            return
        samples = self._samples.setdefault(load.id, deque(maxlen=LEARN_SAMPLES))
        samples.append(load.power_w)
        learned = learned_rated_power(list(samples))
        if learned is not None and learned != float(conf[CONF_LOAD_RATED]):
            self.hass.config_entries.async_update_subentry(
                self.entry,
                subentry,
                data={**subentry.data, CONF_LOAD_RATED: float(learned)},
            )
