"""Data types shared by the calculation cores."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum

SLOT = timedelta(minutes=30)
SLOT_HOURS = 0.5


class Quantile(StrEnum):
    """Which PV forecast to use."""

    P10 = "p10"
    P50 = "p50"
    P90 = "p90"


@dataclass(frozen=True, slots=True)
class ForecastSlot:
    """Average PV power in kW for one 30-minute slot starting at ``start``.

    ``p10`` and ``p90`` are optional; missing values fall back to ``p50``.
    """

    start: datetime
    p50: float
    p10: float | None = None
    p90: float | None = None

    def pv(self, quantile: Quantile) -> float:
        """Return the forecast for a quantile, falling back to the median."""
        if quantile is Quantile.P10 and self.p10 is not None:
            return self.p10
        if quantile is Quantile.P90 and self.p90 is not None:
            return self.p90
        return self.p50


@dataclass(frozen=True, slots=True)
class Battery:
    """Battery properties. Energy in kWh, power in kW, SOC in percent."""

    capacity_kwh: float
    charge_efficiency: float = 0.95
    discharge_efficiency: float = 0.95
    max_charge_kw: float = 5.0
    max_discharge_kw: float = 5.0
    min_soc: float = 10.0

    @property
    def min_kwh(self) -> float:
        """Energy kept as emergency reserve."""
        return self.min_soc / 100 * self.capacity_kwh


@dataclass(frozen=True, slots=True)
class LoadModel:
    """Expected household load: hourly profile in W, fallback in W, factor."""

    profile_w: dict[int, float]
    fallback_w: float = 500.0
    factor: float = 1.25

    def load_kw(self, hour: int) -> float:
        """Return the expected load in kW for a local hour (0-23)."""
        return self.profile_w.get(hour, self.fallback_w) / 1000 * self.factor


@dataclass(frozen=True, slots=True)
class RunningProgram:
    """An appliance program that is running now.

    ``remaining_kwh`` is spread evenly until ``ends``.
    """

    key: str
    remaining_kwh: float
    ends: datetime
