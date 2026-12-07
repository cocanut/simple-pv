"""Icons (agreed 7 Dec 2026): forecast and battery entities, app icon."""

from __future__ import annotations

import json
from pathlib import Path

INTEGRATION = Path(__file__).parents[1] / "custom_components" / "simple_pv"
FORECAST_ICON = "mdi:solar-power-variant"
BATTERY_ICON = "mdi:home-battery"


def _icons() -> dict[str, dict[str, dict[str, str]]]:
    data = json.loads((INTEGRATION / "icons.json").read_text(encoding="utf-8"))
    return data["entity"]  # type: ignore[no-any-return]


def test_forecast_entities_have_the_forecast_icon() -> None:
    icons = _icons()
    for platform, key in (
        ("sensor", "reserve_today"),
        ("sensor", "reserve_tomorrow"),
        ("sensor", "soc_forecast"),
        ("binary_sensor", "battery_surely_full"),
        ("binary_sensor", "battery_full_tomorrow"),
    ):
        assert icons[platform][key]["default"] == FORECAST_ICON


def test_battery_entities_have_the_battery_icon() -> None:
    icons = _icons()
    for key in ("battery_full_at", "battery_empty_at"):
        assert icons["sensor"][key]["default"] == BATTERY_ICON


def test_app_icon_is_shipped_with_the_integration() -> None:
    """Home Assistant 2026.3+ shows brand/icon.png from the integration."""
    for name, size in (("icon.png", 256), ("icon@2x.png", 512)):
        png = (INTEGRATION / "brand" / name).read_bytes()
        assert png[:8] == b"\x89PNG\r\n\x1a\n"
        width = int.from_bytes(png[16:20], "big")
        height = int.from_bytes(png[20:24], "big")
        assert (width, height) == (size, size)
