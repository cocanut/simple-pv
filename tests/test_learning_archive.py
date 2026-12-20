"""Learning archive (concept "SimplePV: Lernende Prognose", phase 1, 20 Dec 2026).

The test names carry the requirement IDs of the concept.
"""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant, ServiceResponse, SupportsResponse
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.simple_pv import backup
from custom_components.simple_pv.archive_db import ArchiveDb, encode_weather
from custom_components.simple_pv.config_flow import FORECAST_SCHEMA
from custom_components.simple_pv.const import DOMAIN
from custom_components.simple_pv.core.archive_rules import SlotFlag, SlotRow

START = datetime(2026, 6, 1, 8, 0, tzinfo=UTC)  # 10:00 in Berlin
CONFIG: dict[str, Any] = {
    "battery_soc": "sensor.soc",
    "battery_capacity": 10.0,
    "battery_charge_power": "sensor.charge",
    "battery_discharge_power": "sensor.discharge",
    "grid_import_power": "sensor.grid_import",
    "grid_export_power": "sensor.grid_export",
    "consumption_power": "sensor.house",
    "forecast_p50": "sensor.solcast_today",
}


def detailed(day: datetime, kw: float = 3.0) -> list[dict[str, object]]:
    """``kw`` (P10 -1 kW, P90 +1 kW) for 8 hours from ``day``."""
    return [
        {
            "period_start": (day + timedelta(minutes=30 * i)).isoformat(),
            "pv_estimate": kw,
            "pv_estimate10": kw - 1,
            "pv_estimate90": kw + 1,
        }
        for i in range(16)
    ]


def _forecast(hass: HomeAssistant, kw: float = 3.0, first: float | None = None) -> None:
    entries = detailed(START, kw)
    if first is not None:
        entries[1]["pv_estimate"] = first
    hass.states.async_set("sensor.solcast_today", "24", {"detailedForecast": entries})


async def _setup(hass: HomeAssistant, **config: Any) -> MockConfigEntry:
    await hass.config.async_set_time_zone("Europe/Berlin")
    solcast = MockConfigEntry(domain="solcast_solar")
    solcast.add_to_hass(hass)
    er.async_get(hass).async_get_or_create(
        "sensor",
        "solcast_solar",
        "today",
        config_entry=solcast,
        suggested_object_id="solcast_today",
    )
    for entity_id, value in (
        ("sensor.soc", "50"),
        ("sensor.charge", "0"),
        ("sensor.discharge", "0"),
        ("sensor.grid_import", "0"),
        ("sensor.grid_export", "0"),
    ):
        unit = "%" if entity_id == "sensor.soc" else "W"
        hass.states.async_set(entity_id, value, {"unit_of_measurement": unit})
    _forecast(hass)
    entry = MockConfigEntry(domain=DOMAIN, data={**CONFIG, **config})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def _step(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    """One minute of the learning archive."""
    coordinator = entry.runtime_data
    await coordinator.async_refresh()
    await hass.async_block_till_done(wait_background_tasks=True)


def _rows(path: Path, sql: str) -> list[tuple[Any, ...]]:
    with sqlite3.connect(path) as conn:
        return conn.execute(sql).fetchall()


@pytest.fixture
async def entry(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> MockConfigEntry:
    freezer.move_to(START)
    return await _setup(hass)


# ------------------------------------------------------------------- A


async def test_a1_new_forecast_is_stored_with_issue_time_and_48h_slots(
    hass: HomeAssistant, entry: MockConfigEntry, archive_in_tmp: Path
) -> None:
    await _step(hass, entry)
    runs = _rows(archive_in_tmp, "SELECT issued, source, variant FROM forecast_run")
    assert (int(START.timestamp()), "solcast_solar", "default") in runs
    slots = _rows(
        archive_in_tmp,
        "SELECT slot, p10, p50, p90 FROM forecast_slot s JOIN forecast_run r"
        " ON r.id = s.run WHERE r.variant = 'default' ORDER BY slot",
    )
    assert slots[0] == (int(START.timestamp()), 2000, 3000, 4000)  # in W
    # gapless up to the end of the day the source covers, nothing beyond 48 h
    assert slots[-1][0] < int((START + timedelta(hours=48)).timestamp())


async def test_a1_only_changed_slots_go_into_a_new_snapshot(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    archive_in_tmp: Path,
    freezer: FrozenDateTimeFactory,
) -> None:
    await _step(hass, entry)
    freezer.tick(timedelta(minutes=1))
    _forecast(hass, first=3.5)
    await _step(hass, entry)
    runs = _rows(
        archive_in_tmp,
        "SELECT id FROM forecast_run WHERE variant = 'default' ORDER BY id",
    )
    assert len(runs) == 2
    changed = _rows(
        archive_in_tmp, f"SELECT slot, p50 FROM forecast_slot WHERE run = {runs[1][0]}"
    )
    assert changed == [(int((START + timedelta(minutes=30)).timestamp()), 3500)]


async def test_a2_same_values_again_store_nothing_even_after_a_restart(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    archive_in_tmp: Path,
    freezer: FrozenDateTimeFactory,
) -> None:
    await _step(hass, entry)
    freezer.tick(timedelta(minutes=1))
    await _step(hass, entry)
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    freezer.tick(timedelta(minutes=1))
    await _step(hass, entry)
    runs = _rows(
        archive_in_tmp, "SELECT COUNT(*) FROM forecast_run WHERE variant = 'default'"
    )
    assert runs == [(1,)]


def test_a3_forecast_with_24h_lead_time_can_be_looked_up(tmp_path: Path) -> None:
    db = ArchiveDb(tmp_path / "archive.db")
    db.open()
    slot = datetime(2026, 12, 21, 11, 0, tzinfo=UTC)
    db.add_forecast_run(slot - timedelta(hours=30), "s", "default", {slot: (1, 2, 3)})
    db.add_forecast_run(slot - timedelta(hours=20), "s", "default", {slot: (2, 3, 4)})
    db.add_forecast_run(slot - timedelta(hours=2), "s", "default", {slot: (3, 4, 5)})
    assert db.forecast_at_lead("s", "default", slot, slot - timedelta(hours=24)) == (
        1,
        2,
        3,
    )
    assert db.forecast_at_lead("s", "default", slot, slot) == (3, 4, 5)
    db.close()


async def test_a4_forecast_without_quantiles_stores_p50_only(
    hass: HomeAssistant, entry: MockConfigEntry, archive_in_tmp: Path
) -> None:
    hass.states.async_set(
        "sensor.solcast_today",
        "24",
        {
            "detailedForecast": [
                {"period_start": START.isoformat(), "pv_estimate": 1.5},
            ]
        },
    )
    await _step(hass, entry)
    rows = _rows(
        archive_in_tmp,
        "SELECT s.p10, s.p50, s.p90 FROM forecast_slot s JOIN forecast_run r"
        " ON r.id = s.run WHERE r.variant = 'default'"
        f" AND s.slot = {int(START.timestamp())} ORDER BY s.run DESC LIMIT 1",
    )
    assert rows == [(None, 1500, None)]  # stored in W


async def test_a5_solcast_undamped_values_are_stored_as_a_variant(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, archive_in_tmp: Path
) -> None:
    freezer.move_to(START)
    calls: list[dict[str, Any]] = []

    async def query(call: Any) -> ServiceResponse:
        calls.append(dict(call.data))
        return {"data": detailed(START, 5.0)}

    hass.services.async_register(
        "solcast_solar",
        "query_forecast_data",
        query,
        supports_response=SupportsResponse.ONLY,
    )
    entry = await _setup(hass)
    await _step(hass, entry)
    assert calls[0]["undampened"] is True
    rows = _rows(
        archive_in_tmp,
        "SELECT s.p50 FROM forecast_slot s JOIN forecast_run r ON r.id = s.run"
        f" WHERE r.variant = 'undamped' AND s.slot = {int(START.timestamp())}",
    )
    assert rows == [(5000,)]


async def test_a6_day_sums_from_day_3(
    hass: HomeAssistant, entry: MockConfigEntry, archive_in_tmp: Path
) -> None:
    day3 = START + timedelta(days=2)
    hass.states.async_set(
        "sensor.solcast_today",
        "24",
        {"detailedForecast": detailed(START) + detailed(day3, 2.0)},
    )
    await _step(hass, entry)
    rows = _rows(archive_in_tmp, "SELECT day, kwh FROM forecast_day")
    assert rows == [("2026-06-03", 16.0)]  # 16 slots x 2 kW x 0.5 h


# ------------------------------------------------------------------- B


async def test_b1_b2_hourly_weather_forecast_stores_only_changed_hours(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, archive_in_tmp: Path
) -> None:
    freezer.move_to(START)
    cloud = {"value": 80}

    async def forecasts(call: Any) -> ServiceResponse:
        hours = [
            {
                "datetime": (START + timedelta(hours=h)).isoformat(),
                "condition": "cloudy",
                "temperature": 12.3,
                "cloud_coverage": cloud["value"],
            }
            for h in range(60)
        ]
        return {"weather.home": {"forecast": hours}}

    hass.services.async_register(
        "weather", "get_forecasts", forecasts, supports_response=SupportsResponse.ONLY
    )
    entry = await _setup(hass, weather_entity="weather.home")
    await _step(hass, entry)
    freezer.tick(timedelta(hours=1))
    await _step(hass, entry)  # same values: nothing new
    cloud["value"] = 20
    freezer.tick(timedelta(hours=1))
    await _step(hass, entry)
    runs = _rows(
        archive_in_tmp,
        "SELECT r.id, COUNT(*), MAX(h.cloud_coverage) FROM weather_run r"
        " JOIN weather_hour h ON h.run = r.id GROUP BY r.id ORDER BY r.id",
    )
    # 48 hours, then only the hour that came into the 48 h, then all changed
    assert [(n, cloud) for _, n, cloud in runs] == [(48, 80), (1, 80), (48, 20)]
    temperature = _rows(archive_in_tmp, "SELECT temperature FROM weather_hour LIMIT 1")
    assert temperature == [(123,)]  # 12.3 °C in tenths


async def test_b3_b4_no_or_failing_weather_source_changes_nothing_else(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, archive_in_tmp: Path
) -> None:
    freezer.move_to(START)
    entry = await _setup(hass, weather_entity="weather.missing", bright_sky=True)
    await _step(hass, entry)  # no service, Bright Sky not reachable in tests
    assert _rows(archive_in_tmp, "SELECT COUNT(*) FROM weather_run") == [(0,)]
    assert _rows(archive_in_tmp, "SELECT COUNT(*) FROM forecast_run")[0][0] >= 1
    assert hass.states.get("sensor.simplepv_forecast_reserve_today") is not None


# ------------------------------------------------------------------- D


async def test_d_measured_pv_per_slot_with_curtailment_flag(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, archive_in_tmp: Path
) -> None:
    freezer.move_to(START)
    hass.states.async_set("sensor.pv", "9900", {"unit_of_measurement": "W"})
    entry = await _setup(hass, pv_power="sensor.pv")
    for _ in range(31):
        await _step(hass, entry)
        freezer.tick(timedelta(minutes=1))
    rows = _rows(archive_in_tmp, "SELECT slot, pv_kw, soc, flags FROM pv_actual")
    assert rows == [(int(START.timestamp()), 9.9, 50.0, int(SlotFlag.CURTAILED))]


# ------------------------------------------------------------------- E


def test_e1_e2_feed_in_limit_is_optional_and_allows_zero() -> None:
    assert "feed_in_limit" not in FORECAST_SCHEMA({"forecast_p50": "sensor.x"})
    assert (
        FORECAST_SCHEMA({"forecast_p50": "sensor.x", "feed_in_limit": 0})[
            "feed_in_limit"
        ]
        == 0
    )


async def test_e3_e4_existing_setup_has_no_limit_and_the_attribute_shows_it(
    hass: HomeAssistant, entry: MockConfigEntry
) -> None:
    state = hass.states.get("sensor.simplepv_forecast_state_of_charge_forecast")
    assert state is not None
    assert state.attributes["feed_in_limit"] is None


async def test_e_configure_sets_and_clears_the_feed_in_limit(
    hass: HomeAssistant, entry: MockConfigEntry
) -> None:
    for answer, stored in ((0.0, 0.0), (None, None)):
        result = await hass.config_entries.options.async_init(entry.entry_id)
        battery = {k: v for k, v in CONFIG.items() if not k.startswith("forecast")}
        result = await hass.config_entries.options.async_configure(
            result["flow_id"], battery
        )
        forecast = {"forecast_p50": "sensor.solcast_today", "pv_max_power": 10}
        if answer is not None:
            forecast["feed_in_limit"] = answer
        result = await hass.config_entries.options.async_configure(
            result["flow_id"], forecast
        )
        assert result["step_id"] == "learning"
        result = await hass.config_entries.options.async_configure(
            result["flow_id"], {}
        )
        await hass.async_block_till_done()
        assert (
            hass.config_entries.async_get_entry(entry.entry_id).options[  # type: ignore[union-attr]
                "feed_in_limit"
            ]
            == stored
        )


# ------------------------------------------------------------------- G


async def _presence_setup(hass: HomeAssistant) -> MockConfigEntry:
    fritz = MockConfigEntry(domain="fritz")
    fritz.add_to_hass(hass)
    registry = er.async_get(hass)
    registry.async_get_or_create(
        "device_tracker",
        "fritz",
        "own_phone",
        config_entry=fritz,
        suggested_object_id="own_phone",
    )
    hass.states.async_set("device_tracker.own_phone", "home")
    hass.states.async_set("person.anna", "home")
    hass.states.async_set("person.ben", "not_home")
    entry = await _setup(
        hass, residents=["person.anna", "person.ben"], wifi_presence=True
    )
    await _step(hass, entry)
    # a device the FRITZ!Box sees for the first time
    registry.async_get_or_create(
        "device_tracker",
        "fritz",
        "visitor",
        config_entry=fritz,
        suggested_object_id="visitor",
    )
    return entry


async def test_g1_residents_at_home(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    freezer.move_to(START)
    await _presence_setup(hass)
    state = hass.states.get("sensor.simplepv_learning_residents_at_home")
    assert state is not None
    assert state.state == "1"


async def test_g6_g7_g12_new_device_is_a_guest_and_the_user_is_asked(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    freezer.move_to(START)
    entry = await _presence_setup(hass)
    hass.states.async_set("device_tracker.visitor", "home")
    freezer.tick(timedelta(minutes=1))
    await _step(hass, entry)
    state = hass.states.get("sensor.simplepv_learning_guests_estimated")
    assert state is not None
    assert state.state == "1"  # the own phone was there before: no guest
    notifications = hass.data["persistent_notification"]
    assert "simple_pv_guests" in notifications


async def test_g8_user_confirms_guests_and_the_number_is_used(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    freezer.move_to(START)
    entry = await _presence_setup(hass)
    hass.states.async_set("device_tracker.visitor", "home")
    await _step(hass, entry)
    await hass.services.async_call(
        "number",
        "set_value",
        {"entity_id": "number.simplepv_learning_guests_confirmed", "value": 3},
        blocking=True,
    )
    await _step(hass, entry)
    guests = hass.states.get("sensor.simplepv_learning_guests")
    assert guests is not None
    assert guests.state == "3"
    number = hass.states.get("number.simplepv_learning_guests_confirmed")
    assert number is not None
    assert number.attributes["confirmed"] is True


async def test_g2_g11_only_changes_are_stored_as_short_codes(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, archive_in_tmp: Path
) -> None:
    freezer.move_to(START)
    entry = await _presence_setup(hass)
    for _ in range(5):
        freezer.tick(timedelta(minutes=1))
        await _step(hass, entry)
    events = _rows(archive_in_tmp, "SELECT subject, kind, home FROM presence_event")
    # first state of each: anna home, ben away, own phone home; then nothing
    assert len(events) == 3
    for subject, _, _ in events:
        assert len(subject) == 12
        assert "anna" not in subject


# ------------------------------------------------------------------- H


async def test_h6_switch_off_stores_nothing(
    hass: HomeAssistant, entry: MockConfigEntry, archive_in_tmp: Path
) -> None:
    await hass.services.async_call(
        "switch",
        "turn_off",
        {"entity_id": "switch.simplepv_learning_collect_learning_data"},
        blocking=True,
    )
    await _step(hass, entry)
    assert _rows(archive_in_tmp, "SELECT COUNT(*) FROM forecast_run") == [(0,)]
    # the control goes on
    assert entry.runtime_data.last_update_success


async def test_h7_unwritable_archive_does_not_stop_the_control(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, archive_in_tmp: Path
) -> None:
    freezer.move_to(START)
    archive_in_tmp.parent.parent.mkdir(parents=True)
    archive_in_tmp.parent.write_text("not a folder")  # file instead of folder
    entry = await _setup(hass)
    await _step(hass, entry)
    assert entry.runtime_data.last_update_success
    assert hass.states.get("sensor.simplepv_forecast_reserve_today") is not None


async def test_h3_old_entries_are_deleted_after_the_retention(tmp_path: Path) -> None:
    db = ArchiveDb(tmp_path / "archive.db")
    db.open()
    old = datetime(2020, 1, 1, tzinfo=UTC)
    db.add_forecast_run(old, "s", "default", {old: (1, 2, 3)})
    db.add_pv_slot(SlotRow(old, 1.0, 0.0, 50.0, SlotFlag.NONE))
    db.add_forecast_run(START, "s", "default", {START: (1, 2, 3)})
    db.purge(START - timedelta(days=5 * 365))
    stats = db.stats()
    assert stats["forecast"]["entries"] == 1
    assert stats["pv"]["entries"] == 0
    assert _rows(db.path, "SELECT COUNT(*) FROM forecast_slot") == [(1,)]
    db.close()


def test_h2_a_year_stays_below_30_mb(tmp_path: Path) -> None:
    """30 days at a realistic rate, extrapolated to a year.

    Per day: 9 Solcast snapshots with half of the 96 slots changed, damped
    and undamped; 24 own forecasts of 48 hourly points; Bright Sky updates its
    forecast 4 times a day (48 hours), the other hours add one new hour; 48 PV
    slots and 20 arrivals or departures.
    """
    db = ArchiveDb(tmp_path / "archive.db")
    db.open()
    t = START
    weather = {
        "condition": "cloudy",
        "temperature": 4.21,
        "cloud_cover": 80,
        "solar": 0.12,
        "sunshine": 12,
        "precipitation": 0.1,
        "precipitation_probability": 40,
        "visibility": 20000,
        "dew_point": 1.2,
        "relative_humidity": 88,
        "wind_speed": 9.4,
    }
    for _day in range(30):
        for run in range(9):
            slots = {
                t + timedelta(minutes=30 * i): (1.234, 2.345, 3.456) for i in range(48)
            }
            db.add_forecast_run(t + timedelta(hours=run), "s", "default", slots)
            db.add_forecast_run(t + timedelta(hours=run), "s", "undamped", slots)
        for run in range(24):
            slots = {t + timedelta(hours=i): (45.1, 60.2, 70.3) for i in range(48)}
            db.add_forecast_run(t + timedelta(hours=run), "own", "soc", slots)
        row = encode_weather(weather)
        for run in range(24):
            count = 48 if run % 6 == 0 else 1
            hours = {t + timedelta(hours=run + h): row for h in range(count)}
            db.add_weather_run(t + timedelta(hours=run), "bright_sky", hours)
        for i in range(48):
            db.add_pv_slot(
                SlotRow(t + timedelta(minutes=30 * i), 1.5, 0.2, 55.5, SlotFlag.NONE)
            )
        db.add_presence(
            (t + timedelta(minutes=i), f"{i:012d}", "device", bool(i % 2))
            for i in range(20)
        )
        t += timedelta(days=1)
    size = db.stats()["size_mb"]
    db.close()
    assert size * 365 / 30 < 30


async def test_h9_writes_wait_during_a_backup_and_follow_afterwards(
    hass: HomeAssistant, entry: MockConfigEntry, archive_in_tmp: Path
) -> None:
    await backup.async_pre_backup(hass)
    await _step(hass, entry)
    assert _rows(archive_in_tmp, "SELECT COUNT(*) FROM forecast_run") == [(0,)]
    await backup.async_post_backup(hass)
    assert _rows(archive_in_tmp, "SELECT COUNT(*) FROM forecast_run")[0][0] >= 1


async def test_h1_own_state_of_charge_forecast_every_full_hour(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    archive_in_tmp: Path,
    freezer: FrozenDateTimeFactory,
) -> None:
    await _step(hass, entry)
    freezer.tick(timedelta(minutes=10))
    hass.states.async_set("sensor.soc", "60", {"unit_of_measurement": "%"})
    await _step(hass, entry)  # same slot: not again
    runs = _rows(
        archive_in_tmp, "SELECT COUNT(*) FROM forecast_run WHERE source = 'simple_pv'"
    )
    assert runs == [(1,)]
    freezer.tick(timedelta(minutes=50))
    await _step(hass, entry)
    runs = _rows(
        archive_in_tmp, "SELECT COUNT(*) FROM forecast_run WHERE source = 'simple_pv'"
    )
    assert runs == [(2,)]


async def test_v1_v2_diagnostic_sensors_show_entries_and_size(
    hass: HomeAssistant, entry: MockConfigEntry
) -> None:
    await _step(hass, entry)
    size = hass.states.get("sensor.simplepv_learning_archive_size")
    assert size is not None
    assert float(size.state) > 0
    forecasts = hass.states.get("sensor.simplepv_learning_archive_forecasts")
    assert forecasts is not None
    assert int(forecasts.state) >= 1
    assert forecasts.attributes["newest"] is not None
    assert dt_util.parse_datetime(forecasts.attributes["newest"]) == START
