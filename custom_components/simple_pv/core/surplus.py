"""Surplus loads: switch loads on and off by PV surplus (pure Python).

Rules, taken over from the user's YAML package (agreed 11 Dec 2026):

- Free power = export - battery discharge - grid import, plus the battery
  charging power when the battery gets full today for sure.
- Switch on: free power >= the load's rated power + buffer for 3 minutes,
  at most one switch-on every 3 minutes, not during the load's minimum pause.
- Switch off at once (lowest priority first): battery discharge or grid
  import above 100 W for 1 minute.
- Switch off for too little surplus (after the minimum run time): free power
  below 50 W (below -50 W when the battery gets full for sure) for 3 minutes.
- At most one switching per minute. Off always takes the load with the
  lowest priority that really draws power.
- Priority "strict": only the most important load that is off may switch on.
  "Smart": a less important load may go first when it alone fits, after the
  surplus has lasted longer (5 minutes), so the more important load gets its
  chance while the sun is still rising.
- A load in manual mode is never switched. It still gets a recommendation,
  so it can be watched next to another control.
- Without a power sensor a load counts with its rated power while switched on.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import StrEnum
from statistics import median


class Strategy(StrEnum):
    """How priorities are applied."""

    STRICT = "strict"
    SMART = "smart"


class Reason(StrEnum):
    """Why a load is (recommended) on or off."""

    RUNNING = "running"  # on, enough surplus
    SWITCH_ON = "switch_on"  # off, is switched on now
    IDLE = "idle"  # on, but draws no power (thermostat)
    NOT_ENOUGH = "not_enough"  # off, not enough surplus
    WAITING = "waiting"  # off, surplus not long enough yet
    PRIORITY = "priority"  # off, a more important load comes first
    PAUSE = "pause"  # off, minimum pause
    INTERVAL = "interval"  # off, another load switched shortly before
    MIN_RUN = "min_run"  # on, too little surplus, but minimum run time
    TOO_LITTLE = "too_little"  # is switched off: too little surplus
    BATTERY = "battery"  # is switched off: battery discharges
    GRID = "grid"  # is switched off: grid import
    NO_DATA = "no_data"  # inputs unavailable
    SUNSET = "sunset"  # is switched off at sunset


@dataclass
class SurplusSettings:
    """Central settings (device "surplus control")."""

    on_buffer_w: float = 200
    on_delay: timedelta = timedelta(minutes=3)
    on_interval: timedelta = timedelta(minutes=3)
    switch_interval: timedelta = timedelta(minutes=1)
    discharge_limit_w: float = 100
    discharge_delay: timedelta = timedelta(minutes=1)
    import_limit_w: float = 100
    import_delay: timedelta = timedelta(minutes=1)
    low_w: float = 50
    low_delay: timedelta = timedelta(minutes=3)
    strategy: Strategy = Strategy.STRICT
    smart_delay: timedelta = timedelta(minutes=5)


@dataclass
class Load:
    """One surplus load as the controller sees it this minute."""

    id: str
    priority: int
    rated_w: float
    switch_on: bool
    changed: datetime  # last change of the switch
    power_w: float | None = None  # measured; None = no sensor
    auto: bool = False
    run_threshold_w: float = 100
    min_run: timedelta = timedelta(minutes=10)
    min_pause: timedelta = timedelta(minutes=5)
    order: int = 0  # equal priority: the older load first

    @property
    def running(self) -> bool:
        """Switched on and really drawing power."""
        if not self.switch_on:
            return False
        if self.power_w is None:
            return True
        return self.power_w > self.run_threshold_w

    @property
    def need_w(self) -> float:
        """Power the load will draw when switched on."""
        return self.rated_w


@dataclass
class Inputs:
    """Measurements in W; None = unavailable."""

    export_w: float | None
    import_w: float | None
    charge_w: float | None
    discharge_w: float | None
    surely_full: bool = False


def free_power(inputs: Inputs) -> float | None:
    """Power the loads may use on top of what runs already, or None."""
    values = (inputs.export_w, inputs.import_w, inputs.charge_w, inputs.discharge_w)
    if any(v is None for v in values):
        return None
    export, grid, charge, discharge = (float(v or 0) for v in values)
    return export + (charge if inputs.surely_full else 0) - discharge - grid


@dataclass
class Decision:
    """Result of one minute."""

    free_w: float | None
    recommended: dict[str, bool]
    reasons: dict[str, Reason]
    turn_on: str | None = None
    turn_off: str | None = None


@dataclass
class _Held:
    """Since when a condition holds (like a trigger with ``for:``)."""

    since: datetime | None = None

    def update(self, condition: bool, now: datetime) -> timedelta:
        if not condition:
            self.since = None
            return timedelta(-1)
        if self.since is None:
            self.since = now
        return now - self.since


@dataclass
class SurplusController:
    """Decides every minute; keeps the timers between minutes."""

    settings: SurplusSettings = field(default_factory=SurplusSettings)
    _discharge: _Held = field(default_factory=_Held)
    _import: _Held = field(default_factory=_Held)
    _low: _Held = field(default_factory=_Held)
    _fits: dict[str, _Held] = field(default_factory=dict)

    def step(self, now: datetime, inputs: Inputs, loads: list[Load]) -> Decision:
        """Decide for this minute: at most one switching for auto loads."""
        s = self.settings
        free = free_power(inputs)
        ordered = sorted(loads, key=lambda x: (x.priority, x.order))
        last_change = max((x.changed for x in loads), default=None)
        since_change = now - last_change if last_change else timedelta.max

        discharging = (
            self._discharge.update((inputs.discharge_w or 0) > s.discharge_limit_w, now)
            >= s.discharge_delay
        )
        importing = (
            self._import.update((inputs.import_w or 0) > s.import_limit_w, now)
            >= s.import_delay
        )
        low_limit = -s.low_w if inputs.surely_full else s.low_w
        too_little = (
            self._low.update(free is None or free < low_limit, now) >= s.low_delay
        )
        fits = {
            x.id: self._fits.setdefault(x.id, _Held()).update(
                free is not None and free >= x.need_w + s.on_buffer_w, now
            )
            for x in loads
        }
        for gone in set(self._fits) - {x.id for x in loads}:
            del self._fits[gone]

        decision = Decision(free_w=free, recommended={}, reasons={})
        self._off(
            decision, ordered, now, since_change, discharging, importing, too_little
        )
        if decision.turn_off is None and not discharging and not importing:
            self._on(decision, ordered, now, since_change, fits, free)
        state = _Minute(free, fits, too_little, discharging, importing)
        self._explain(decision, ordered, now, state)
        return decision

    # ----------------------------------------------------------------- off

    def _off(
        self,
        decision: Decision,
        ordered: list[Load],
        now: datetime,
        since_change: timedelta,
        discharging: bool,
        importing: bool,
        too_little: bool,
    ) -> None:
        if since_change < self.settings.switch_interval:
            return
        running = [x for x in ordered if x.auto and x.running]
        if not running:
            return
        last = running[-1]
        if discharging or importing:
            decision.turn_off = last.id
            decision.reasons[last.id] = Reason.BATTERY if discharging else Reason.GRID
        elif too_little and now - last.changed >= last.min_run:
            decision.turn_off = last.id
            decision.reasons[last.id] = Reason.TOO_LITTLE

    # ------------------------------------------------------------------ on

    def _on(
        self,
        decision: Decision,
        ordered: list[Load],
        now: datetime,
        since_change: timedelta,
        fits: dict[str, timedelta],
        free: float | None,
    ) -> None:
        s = self.settings
        if free is None or since_change < max(s.on_interval, s.switch_interval):
            return
        off = [x for x in ordered if x.auto and not x.switch_on]
        if not off:
            return
        first = off[0]
        candidates = [(first, s.on_delay)]
        if s.strategy is Strategy.SMART:
            candidates += [(x, s.smart_delay) for x in off[1:]]
        for load, delay in candidates:
            if fits[load.id] >= delay and now - load.changed >= load.min_pause:
                decision.turn_on = load.id
                decision.reasons[load.id] = Reason.SWITCH_ON
                return

    # ------------------------------------------------------------- explain

    def _explain(
        self,
        decision: Decision,
        ordered: list[Load],
        now: datetime,
        state: _Minute,
    ) -> None:
        """Recommendation and reason for every load, manual ones included."""
        # auto loads queue among auto loads; a manual load is judged as if
        # every load were automatic
        first_auto = next((x for x in ordered if x.auto and not x.switch_on), None)
        first_any = next((x for x in ordered if not x.switch_on), None)
        for load in ordered:
            if load.id in decision.reasons:
                decision.recommended[load.id] = load.id == decision.turn_on
                continue
            if load.switch_on:
                reason = _reason_on(load, now, state)
                recommended = reason not in _OFF_REASONS
            else:
                first = first_auto if load.auto else first_any
                reason = self._reason_off(load, now, state, load is first)
                recommended = reason is Reason.SWITCH_ON
            decision.reasons[load.id] = reason
            decision.recommended[load.id] = recommended

    def _reason_off(
        self, load: Load, now: datetime, state: _Minute, first: bool
    ) -> Reason:
        s = self.settings
        ready = state.fits[load.id]
        smart = s.strategy is Strategy.SMART
        delay = s.smart_delay if smart and not first else s.on_delay
        if state.free is None:
            return Reason.NO_DATA
        if ready < timedelta(0):
            return Reason.NOT_ENOUGH
        if not smart and not first:
            return Reason.PRIORITY
        if ready < delay:
            return Reason.WAITING
        if now - load.changed < load.min_pause:
            return Reason.PAUSE
        # manual: what the control would do with this load
        return Reason.INTERVAL if load.auto else Reason.SWITCH_ON


_OFF_REASONS = (Reason.BATTERY, Reason.GRID, Reason.TOO_LITTLE)


@dataclass
class _Minute:
    """Conditions of this minute."""

    free: float | None
    fits: dict[str, timedelta]
    too_little: bool
    discharging: bool
    importing: bool


def _reason_on(load: Load, now: datetime, state: _Minute) -> Reason:
    if not load.running:
        return Reason.IDLE
    if state.discharging:
        return Reason.BATTERY
    if state.importing:
        return Reason.GRID
    if state.too_little:
        return (
            Reason.MIN_RUN if now - load.changed < load.min_run else Reason.TOO_LITTLE
        )
    return Reason.RUNNING


def learned_rated_power(samples: list[float], minimum: int = 10) -> float | None:
    """Typical power from measurements while the load ran, in 10 W steps."""
    if len(samples) < minimum:
        return None
    return round(median(samples) / 10) * 10
