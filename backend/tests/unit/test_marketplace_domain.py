"""Framework-free marketplace domain rules: timezone, availability, overlap, validation.

These tests exercise pure functions only. They pin the half-open interval rule, DST handling
(nonexistent local times are skipped; ambiguous local times use ``fold=0``), slot generation with
buffers, and the strict validators shared with the database constraints.
"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from app.modules.availability.domain import (
    BusyInterval,
    SlotUnavailableError,
    WorkingHourRule,
    compute_available_slots,
    intervals_overlap,
    local_to_utc,
    validate_slot_bookable,
)
from app.modules.bookings.domain import OWNER_TRANSITION_TARGETS, parse_instant
from app.modules.identity.domain import DomainValidationError
from app.modules.salons.domain import (
    validate_address,
    validate_city,
    validate_phone,
    validate_salon_description,
    validate_salon_name,
)
from app.modules.services.domain import (
    validate_buffer_after_minutes,
    validate_duration_minutes,
    validate_price_minor,
    validate_service_description,
    validate_service_name,
)


def test_half_open_intervals_touch_without_overlapping() -> None:
    assert intervals_overlap(0, 10, 10, 20) is False
    assert intervals_overlap(10, 20, 0, 10) is False
    assert intervals_overlap(0, 10, 9, 20) is True
    assert intervals_overlap(5, 6, 0, 10) is True


def test_local_time_converts_to_utc_and_handles_dst() -> None:
    assert local_to_utc(2026, 12, 28, 9, 30, "Asia/Tehran") == datetime(
        2026, 12, 28, 6, 0, tzinfo=UTC
    )

    # Spring-forward: 02:30 does not exist in Berlin on 2026-03-29.
    assert local_to_utc(2026, 3, 29, 2, 30, "Europe/Berlin") is None

    # Fall-back: 02:30 happens twice; the documented convention is the first occurrence (fold=0).
    assert local_to_utc(2026, 10, 25, 2, 30, "Europe/Berlin") == datetime(
        2026, 10, 25, 0, 30, tzinfo=UTC
    )


def test_available_slots_respect_working_hours_duration_buffer_and_overlap() -> None:
    rules = [
        WorkingHourRule(day_of_week=1, is_open=True, start_time="09:30", end_time="12:00"),
    ]
    # 10:00-10:45 local (Asia/Tehran, +03:30) with a 15-minute buffer blocks until 11:00 local.
    busy = [
        BusyInterval(
            start_at=datetime(2026, 12, 28, 6, 30, tzinfo=UTC),
            end_at=datetime(2026, 12, 28, 7, 30, tzinfo=UTC),
        )
    ]

    slots = compute_available_slots(
        timezone="Asia/Tehran",
        working_hours=rules,
        duration_minutes=45,
        buffer_after_minutes=15,
        booking_intervals=busy,
        time_off_intervals=[],
        date_str="2026-12-28",
        now=datetime(2026, 12, 27, 12, 0, tzinfo=UTC),
    )

    # 09:30 occupies until 10:30 (overlaps 10:00), 10:00 and 10:30 overlap, 11:00 starts at the
    # busy interval's occupied end (touching is allowed) and finishes at 11:45 before closing.
    assert [(slot.local_time, slot.start_at, slot.end_at) for slot in slots] == [
        (
            "11:00",
            datetime(2026, 12, 28, 7, 30, tzinfo=UTC),
            datetime(2026, 12, 28, 8, 15, tzinfo=UTC),
        )
    ]


def test_available_slots_skip_time_off_and_closed_days_and_past_slots() -> None:
    rules = [
        WorkingHourRule(day_of_week=1, is_open=True, start_time="09:00", end_time="11:00"),
        WorkingHourRule(day_of_week=2, is_open=False, start_time="09:00", end_time="11:00"),
    ]
    time_off = [
        BusyInterval(
            start_at=datetime(2026, 12, 28, 6, 0, tzinfo=UTC),  # 09:30 local
            end_at=datetime(2026, 12, 28, 6, 30, tzinfo=UTC),  # 10:00 local
        )
    ]
    now = datetime(2026, 12, 28, 5, 45, tzinfo=UTC)  # 09:15 local

    slots = compute_available_slots(
        timezone="Asia/Tehran",
        working_hours=rules,
        duration_minutes=30,
        buffer_after_minutes=0,
        booking_intervals=[],
        time_off_intervals=time_off,
        date_str="2026-12-28",
        now=now,
    )
    # 09:00 local (05:30Z) is in the past; 09:30 overlaps time off; 10:00 and 10:30 remain.
    assert [slot.local_time for slot in slots] == ["10:00", "10:30"]

    assert (
        compute_available_slots(
            timezone="Asia/Tehran",
            working_hours=rules,
            duration_minutes=30,
            buffer_after_minutes=0,
            booking_intervals=[],
            time_off_intervals=[],
            date_str="2026-12-29",  # Tuesday, closed
            now=now,
        )
        == []
    )

    with pytest.raises(DomainValidationError) as exc_info:
        compute_available_slots(
            timezone="Asia/Tehran",
            working_hours=rules,
            duration_minutes=30,
            buffer_after_minutes=0,
            booking_intervals=[],
            time_off_intervals=[],
            date_str="28-12-2026",
            now=now,
        )
    assert exc_info.value.field == "date"


def test_available_slots_skip_nonexistent_dst_local_times() -> None:
    rules = [
        WorkingHourRule(day_of_week=0, is_open=True, start_time="01:30", end_time="04:00"),
    ]
    slots = compute_available_slots(
        timezone="Europe/Berlin",
        working_hours=rules,
        duration_minutes=30,
        buffer_after_minutes=0,
        booking_intervals=[],
        time_off_intervals=[],
        date_str="2026-03-29",  # Sunday; clocks jump 02:00 -> 03:00
        now=datetime(2026, 3, 1, 0, 0, tzinfo=UTC),
    )
    assert [(slot.local_time, slot.start_at) for slot in slots] == [
        ("01:30", datetime(2026, 3, 29, 0, 30, tzinfo=UTC)),
        ("03:00", datetime(2026, 3, 29, 1, 0, tzinfo=UTC)),
        ("03:30", datetime(2026, 3, 29, 1, 30, tzinfo=UTC)),
    ]


def test_validate_slot_enforces_half_open_occupied_interval() -> None:
    rules = [
        WorkingHourRule(day_of_week=1, is_open=True, start_time="09:00", end_time="12:00"),
    ]
    occupied_until = datetime(2026, 12, 28, 7, 0, tzinfo=UTC)  # 10:30 local
    busy = [
        BusyInterval(
            start_at=datetime(2026, 12, 28, 6, 0, tzinfo=UTC),
            end_at=occupied_until,
        )
    ]
    now = datetime(2026, 12, 27, 0, 0, tzinfo=UTC)

    # Starting exactly at the occupied end is allowed.
    start, end, occupied_end = validate_slot_bookable(
        timezone="Asia/Tehran",
        working_hours=rules,
        duration_minutes=45,
        buffer_after_minutes=15,
        booking_intervals=busy,
        time_off_intervals=[],
        start_at=datetime(2026, 12, 28, 7, 0, tzinfo=UTC),
        now=now,
    )
    assert start == datetime(2026, 12, 28, 7, 0, tzinfo=UTC)
    assert end == datetime(2026, 12, 28, 7, 45, tzinfo=UTC)
    assert occupied_end == datetime(2026, 12, 28, 8, 0, tzinfo=UTC)

    with pytest.raises(SlotUnavailableError):
        validate_slot_bookable(
            timezone="Asia/Tehran",
            working_hours=rules,
            duration_minutes=45,
            buffer_after_minutes=15,
            booking_intervals=busy,
            time_off_intervals=[],
            start_at=datetime(2026, 12, 28, 6, 45, tzinfo=UTC),  # occupied until 10:30 local
            now=now,
        )

    with pytest.raises(SlotUnavailableError):
        validate_slot_bookable(
            timezone="Asia/Tehran",
            working_hours=rules,
            duration_minutes=45,
            buffer_after_minutes=15,
            booking_intervals=[],
            time_off_intervals=[],
            start_at=datetime(2026, 12, 28, 8, 15, tzinfo=UTC),  # 11:45 local ends after close
            now=now,
        )

    with pytest.raises(SlotUnavailableError):
        validate_slot_bookable(
            timezone="Asia/Tehran",
            working_hours=rules,
            duration_minutes=45,
            buffer_after_minutes=15,
            booking_intervals=[],
            time_off_intervals=[],
            start_at=datetime(2026, 12, 27, 8, 0, tzinfo=UTC),  # in the past
            now=now,
        )


def test_parse_instant_requires_an_aware_instant() -> None:
    assert parse_instant("2026-12-28T06:00:00Z") == datetime(2026, 12, 28, 6, 0, tzinfo=UTC)
    assert parse_instant("2026-12-28T09:30:00+03:30") == datetime(
        2026, 12, 28, 6, 0, tzinfo=UTC
    )
    assert parse_instant("2026-12-28T06:00:00") is None
    assert parse_instant("not-a-date") is None


def test_owner_transition_targets_are_limited() -> None:
    assert OWNER_TRANSITION_TARGETS == frozenset(
        {"completed", "no_show", "cancelled_by_owner"}
    )


@pytest.mark.parametrize(
    ("validator", "value", "field"),
    [
        (validate_salon_name, " a ", "name"),
        (validate_salon_description, "x" * 501, "description"),
        (validate_city, "a", "city"),
        (validate_address, "1234", "address"),
        (validate_phone, "12ab", "phone"),
        (validate_service_name, "a", "name"),
        (validate_service_description, "x" * 301, "description"),
        (validate_duration_minutes, 4, "duration_minutes"),
        (validate_duration_minutes, 481, "duration_minutes"),
        (validate_duration_minutes, 10.5, "duration_minutes"),
        (validate_buffer_after_minutes, -1, "buffer_after_minutes"),
        (validate_buffer_after_minutes, 121, "buffer_after_minutes"),
        (validate_price_minor, -1, "price_minor"),
        (validate_price_minor, 1.5, "price_minor"),
        (validate_price_minor, True, "price_minor"),
    ],
)
def test_marketplace_validators_reject_invalid_values(
    validator: object,
    value: object,
    field: str,
) -> None:
    with pytest.raises(DomainValidationError) as exc_info:
        validator(value)  # type: ignore[operator]
    assert exc_info.value.field == field


def test_marketplace_validators_normalize_valid_values() -> None:
    assert validate_salon_name("  سالن نگار  ") == "سالن نگار"
    assert validate_salon_description("  توضیح  ") == "توضیح"
    assert validate_city("  تهران ") == "تهران"
    assert validate_address("  خیابان آزادی ۱۲ ")
    assert validate_phone(" 021-88694410 ") == "021-88694410"
    assert validate_service_name("  کوتاهی مو ") == "کوتاهی مو"
    assert validate_service_description("") == ""
    assert validate_duration_minutes(45) == 45
    assert validate_buffer_after_minutes(15) == 15
    assert validate_price_minor(0) == 0
