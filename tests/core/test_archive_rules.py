"""Rules of the learning archive (concept of 20 Dec 2026, tests D, G)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from custom_components.simple_pv.core.archive_rules import (
    DeviceStatus,
    GuestBook,
    Presence,
    SlotActuals,
    SlotFlag,
    changed_values,
    is_curtailed,
)

T0 = datetime(2026, 12, 21, 10, 0, tzinfo=UTC)
MIN = timedelta(minutes=1)


# ------------------------------------------------------------ A1, A2, B1


def test_only_new_or_changed_values_are_returned() -> None:
    known = {1: (0.1, 0.2, 0.3), 2: (1.0, 1.0, 1.0)}
    snapshot = {1: (0.1, 0.2, 0.3), 2: (1.0, 1.5, 2.0), 3: (0.0, 0.0, 0.0)}
    assert changed_values(known, snapshot) == {2: (1.0, 1.5, 2.0), 3: (0.0, 0.0, 0.0)}


def test_same_snapshot_again_changes_nothing() -> None:
    snapshot = {1: (0.1, 0.2, 0.3)}
    assert changed_values(snapshot, dict(snapshot)) == {}


# ------------------------------------------------------------- D1-D3


def test_d1_full_battery_at_feed_in_limit_is_curtailed() -> None:
    assert is_curtailed(99, 98, 4.97, 5.0, 6.0, 10.0)
    assert not is_curtailed(90, 98, 4.97, 5.0, 6.0, 10.0)  # battery not full
    assert not is_curtailed(99, 98, 3.0, 5.0, 6.0, 10.0)  # below the limit


def test_d1_pv_at_its_maximum_is_curtailed() -> None:
    assert is_curtailed(50, 98, 2.0, None, 9.85, 10.0)
    assert not is_curtailed(50, 98, 2.0, None, 9.5, 10.0)


def test_d2_zero_feed_in_counts_as_at_the_limit_when_full() -> None:
    assert is_curtailed(100, 98, 0.0, 0.0, 3.0, 10.0)
    assert not is_curtailed(80, 98, 0.0, 0.0, 3.0, 10.0)


def test_d3_without_limit_only_the_pv_maximum_counts() -> None:
    assert not is_curtailed(100, 98, 8.0, None, 9.0, 10.0)


# ------------------------------------------------------------ D4-D6


def _fill(
    actuals: SlotActuals,
    start: datetime,
    minutes: int,
    **values: object,
) -> list[object]:
    rows = []
    for n in range(minutes):
        defaults: dict[str, object] = {
            "pv_kw": 2.0,
            "export_kw": 0.5,
            "soc": 50.0,
            "forecast_kw": 2.5,
            "curtailed": False,
        }
        defaults.update(values)
        if callable(defaults["pv_kw"]):
            defaults["pv_kw"] = defaults["pv_kw"](n)  # type: ignore[operator]
        row = actuals.add(start + n * MIN, **defaults)  # type: ignore[arg-type]
        if row is not None:
            rows.append(row)
    return rows


def test_a_row_per_slot_with_means() -> None:
    actuals = SlotActuals()
    rows = _fill(actuals, T0, 31, pv_kw=lambda n: 1.0 + (n % 2))
    assert len(rows) == 1
    row = rows[0]
    assert row.start == T0  # type: ignore[attr-defined]
    assert row.pv_kw == 1.5  # type: ignore[attr-defined]
    assert row.flags == SlotFlag.NONE  # type: ignore[attr-defined]


def test_curtailed_minute_flags_the_slot() -> None:
    actuals = SlotActuals()
    _fill(actuals, T0, 10)
    _fill(actuals, T0 + 10 * MIN, 1, curtailed=True)
    rows = _fill(actuals, T0 + 11 * MIN, 20)
    assert rows[0].flags & SlotFlag.CURTAILED  # type: ignore[attr-defined]


def test_d4_pv_sensor_missing_most_of_the_slot_is_an_outage() -> None:
    actuals = SlotActuals()
    rows = _fill(actuals, T0, 31, pv_kw=lambda n: None if n < 20 else 2.0)
    assert rows[0].flags & SlotFlag.OUTAGE  # type: ignore[attr-defined]


def test_d4_frozen_pv_in_daylight_is_an_outage() -> None:
    actuals = SlotActuals()
    rows = _fill(actuals, T0, 181, pv_kw=1.234)
    assert not rows[0].flags & SlotFlag.OUTAGE  # type: ignore[attr-defined]
    assert rows[-1].flags & SlotFlag.OUTAGE  # type: ignore[attr-defined]


def test_d5_snow_cover_starts_after_snowfall_and_ends_with_sun() -> None:
    actuals = SlotActuals()
    _fill(actuals, T0, 1, condition="snowy", temperature_c=-2.0, pv_kw=0.0)
    rows = _fill(actuals, T0 + MIN, 30, pv_kw=0.1, forecast_kw=3.0)
    assert rows[0].flags & SlotFlag.SNOW  # type: ignore[attr-defined]
    rows = _fill(actuals, T0 + 31 * MIN, 30, pv_kw=0.5, forecast_kw=3.0)
    assert rows[0].flags & SlotFlag.SNOW  # type: ignore[attr-defined]  # 17 %
    _fill(actuals, T0 + 61 * MIN, 1, pv_kw=2.5, forecast_kw=3.0)
    rows = _fill(actuals, T0 + 90 * MIN, 31, pv_kw=2.5, forecast_kw=3.0)
    assert not rows[-1].flags & SlotFlag.SNOW  # type: ignore[attr-defined]


def test_d5_no_snow_cover_without_snowfall() -> None:
    actuals = SlotActuals()
    rows = _fill(actuals, T0, 31, pv_kw=0.1, forecast_kw=3.0)
    assert not rows[0].flags & SlotFlag.SNOW  # type: ignore[attr-defined]


# ------------------------------------------------------------------ G2


def test_g2_short_absence_is_a_wifi_drop_out() -> None:
    p = Presence()
    assert p.update(True, T0) == (T0, True)
    assert p.update(False, T0 + 5 * MIN) is None
    assert p.update(False, T0 + 29 * MIN) is None
    assert p.update(True, T0 + 30 * MIN) is None  # back within 30 min


def test_g2_departure_counts_after_30_minutes_with_the_time_it_left() -> None:
    p = Presence()
    p.update(True, T0)
    left = T0 + 5 * MIN
    assert p.update(False, left) is None
    assert p.update(False, left + 30 * MIN) == (left, False)
    assert p.update(False, left + 31 * MIN) is None
    assert p.update(True, left + 2 * timedelta(hours=1)) == (
        left + 2 * timedelta(hours=1),
        True,
    )


# ------------------------------------------------------------- G3-G8

DAY = timedelta(days=1)


def _stay(book: GuestBook, device: str, start: datetime, length: timedelta) -> None:
    """The device is at home from start for length, the book ticks hourly."""
    book.update(device, True, start)
    t = start
    while t < start + length:
        book.tick(t)
        t += timedelta(hours=1)
    book.update(device, False, start + length)
    book.tick(start + length)


def test_g1_baseline_devices_are_never_guests() -> None:
    book = GuestBook()
    book.baseline(["phone"], T0)
    book.update("phone", True, T0 + MIN)
    book.tick(T0 + MIN)
    assert book.guest_devices_home() == []
    assert book.estimated == 0


def test_g6_unknown_device_counts_as_guest_at_once() -> None:
    book = GuestBook()
    book.update("visitor", True, T0)
    book.tick(T0)
    assert book.guest_devices_home() == ["visitor"]
    assert book.estimated == 1


def test_g3_g4_hours_away_do_not_end_a_short_visit() -> None:
    book = GuestBook()
    _stay(book, "visitor", T0, timedelta(hours=10))
    _stay(book, "visitor", T0 + DAY, 2 * DAY)  # back next day, 3 days in total
    assert book.devices["visitor"].status is DeviceStatus.GUEST


def test_g5_a_visit_longer_than_4_days_makes_a_permanent_device() -> None:
    book = GuestBook()
    _stay(book, "new_phone", T0, 5 * DAY)
    assert book.devices["new_phone"].status is DeviceStatus.PERMANENT


def test_g4_returning_guest_is_recognised_again() -> None:
    book = GuestBook()
    _stay(book, "visitor", T0, 2 * DAY)
    back = T0 + 2 * DAY + 14 * DAY
    book.update("visitor", True, back)
    book.tick(back)
    assert book.guest_devices_home() == ["visitor"]
    # a second short visit, again no permanent device
    _stay(book, "visitor", back, 3 * DAY)
    assert book.devices["visitor"].status is DeviceStatus.GUEST


def test_g5_confirmed_guests_stay_guests_on_long_visits() -> None:
    book = GuestBook()
    book.update("visitor", True, T0)
    book.tick(T0)
    book.confirm(1, T0 + timedelta(hours=1))
    _stay(book, "visitor", T0 + timedelta(hours=1), 7 * DAY)
    assert book.devices["visitor"].status is DeviceStatus.GUEST


def test_g7_estimate_uses_learned_devices_per_guest() -> None:
    book = GuestBook()
    for name in ("a", "b", "c"):
        book.update(name, True, T0)
    book.tick(T0)
    assert book.estimated == 2  # 3 / 1.5
    book.confirm(3, T0)  # one device per guest
    assert book.devices_per_guest == 1.4  # 0.8 * 1.5 + 0.2 * 1.0


def test_g8_confirmed_number_wins_until_guests_are_gone_for_12_hours() -> None:
    book = GuestBook()
    book.update("a", True, T0)
    book.tick(T0)
    book.confirm(3, T0)  # a family, only one phone
    assert book.guests == 3
    book.update("a", False, T0 + timedelta(hours=2))
    book.tick(T0 + timedelta(hours=2))
    book.tick(T0 + timedelta(hours=13))
    assert book.guests == 3  # gone for 11 h only
    book.tick(T0 + timedelta(hours=14, minutes=1))
    assert book.confirmed is None
    assert book.guests == 0


def test_g8_guests_without_phones_can_be_entered() -> None:
    book = GuestBook()
    book.confirm(2, T0)
    book.tick(T0 + timedelta(hours=1))
    assert book.guests == 2


def test_g8_zero_makes_the_devices_permanent() -> None:
    book = GuestBook()
    book.update("tablet", True, T0)
    book.tick(T0)
    book.confirm(0, T0)
    assert book.devices["tablet"].status is DeviceStatus.PERMANENT
    assert book.estimated == 0


def test_g12_hint_once_a_day_when_new_guest_devices_appear() -> None:
    book = GuestBook()
    book.update("a", True, T0)
    book.tick(T0)
    assert book.hint_due(T0)
    assert not book.hint_due(T0 + MIN)  # same devices
    book.update("b", True, T0 + timedelta(hours=1))
    book.tick(T0 + timedelta(hours=1))
    assert not book.hint_due(T0 + timedelta(hours=1))  # once a day
    assert book.hint_due(T0 + DAY)


def test_g12_no_hint_when_the_estimate_matches_the_confirmation() -> None:
    book = GuestBook()
    book.update("a", True, T0)
    book.tick(T0)
    book.confirm(1, T0)
    book.update("b", True, T0 + DAY)
    book.tick(T0 + DAY)
    assert book.estimated == 1  # 2 devices / 1.4 -> 1
    assert not book.hint_due(T0 + 2 * DAY)


def test_guest_book_survives_a_restart() -> None:
    book = GuestBook()
    book.update("a", True, T0)
    book.tick(T0)
    book.confirm(2, T0)
    restored = GuestBook.from_dict(book.as_dict())
    assert restored == book
