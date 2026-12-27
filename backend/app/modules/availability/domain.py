"""Framework-free availability rules using IANA timezones and half-open intervals.

Salons define recurring local-time working hours. Candidate slots are converted to UTC instants
before comparison or persistence. ``zoneinfo`` handles DST: nonexistent local times are skipped
and ambiguous local times use the first occurrence (``fold=0``).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

from app.modules.identity.domain import DomainValidationError

DATE_YMD_PATTERN = re.compile(r"^(\d{4})-(\d{2})-(\d{2})$")
TIME_HHMM_PATTERN = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")
SLOT_STEP_MINUTES = 30


@dataclass(frozen=True, slots=True)
class WorkingHourRule:
    day_of_week: int
    is_open: bool
    start_time: str
    end_time: str


@dataclass(frozen=True, slots=True)
class BusyInterval:
    start_at: datetime
    end_at: datetime


@dataclass(frozen=True, slots=True)
class Slot:
    start_at: datetime
    end_at: datetime
    local_time: str


class SlotUnavailableError(Exception):
    """A requested booking time cannot be reserved, mapped to ``409 SLOT_UNAVAILABLE``."""

    def __init__(self, message: str, fields: dict[str, str] | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.fields = fields or {}


def parse_time_minutes(value: object) -> int | None:
    """Return minutes after local midnight for ``HH:MM`` or ``None`` when malformed."""

    if not isinstance(value, str):
        return None
    match = TIME_HHMM_PATTERN.fullmatch(value)
    if not match:
        return None
    return int(match.group(1)) * 60 + int(match.group(2))


def local_to_utc(
    year: int,
    month: int,
    day: int,
    hour: int,
    minute: int,
    time_zone: str,
) -> datetime | None:
    """Convert a local wall time to UTC, skipping nonexistent DST times.

    Ambiguous local times are interpreted as their first occurrence (``fold=0``). The round-trip
    check detects a spring-forward gap because the converted instant maps to a different wall
    time in the same zone.
    """

    try:
        zone = ZoneInfo(time_zone)
        local = datetime(year, month, day, hour, minute, tzinfo=zone, fold=0)
    except ValueError:
        return None
    instant = local.astimezone(UTC)
    back = instant.astimezone(zone)
    if (back.year, back.month, back.day, back.hour, back.minute) != (
        year,
        month,
        day,
        hour,
        minute,
    ):
        return None
    return instant


def intervals_overlap(
    a_start: datetime,
    a_end: datetime,
    b_start: datetime,
    b_end: datetime,
) -> bool:
    """Half-open ``[start, end)`` overlap: touching boundaries do not conflict."""

    return a_start < b_end and b_start < a_end


def _day_of_week(value: date) -> int:
    """Return the stored weekday convention: 0=Sunday, 1=Monday, ..., 6=Saturday."""

    return (value.weekday() + 1) % 7


def compute_available_slots(
    *,
    timezone: str,
    working_hours: list[WorkingHourRule],
    duration_minutes: int,
    buffer_after_minutes: int,
    booking_intervals: list[BusyInterval],
    time_off_intervals: list[BusyInterval],
    date_str: str,
    now: datetime,
) -> list[Slot]:
    """Return future bookable slots for one local date in the salon timezone."""

    match = DATE_YMD_PATTERN.fullmatch(date_str)
    if not match:
        raise DomainValidationError(
            "VALIDATION_ERROR",
            "Use YYYY-MM-DD format.",
            "date",
        )
    year, month, day = (int(part) for part in match.groups())
    try:
        local_date = date(year, month, day)
    except ValueError:
        return []

    rule = next(
        (item for item in working_hours if item.day_of_week == _day_of_week(local_date)),
        None,
    )
    if rule is None or not rule.is_open:
        return []

    open_minutes = parse_time_minutes(rule.start_time)
    close_minutes = parse_time_minutes(rule.end_time)
    if open_minutes is None or close_minutes is None or close_minutes <= open_minutes:
        return []

    close_instant = local_to_utc(
        year,
        month,
        day,
        close_minutes // 60,
        close_minutes % 60,
        timezone,
    )
    if close_instant is None:
        return []

    now_utc = now.astimezone(UTC)
    slots: list[Slot] = []
    minute_of_day = open_minutes
    while minute_of_day + duration_minutes <= close_minutes:
        hour = minute_of_day // 60
        minute = minute_of_day % 60
        start_instant = local_to_utc(year, month, day, hour, minute, timezone)
        minute_of_day += SLOT_STEP_MINUTES
        if start_instant is None or start_instant <= now_utc:
            continue

        service_end = start_instant + timedelta(minutes=duration_minutes)
        occupied_end = start_instant + timedelta(
            minutes=duration_minutes + buffer_after_minutes
        )
        if service_end > close_instant:
            continue
        if any(
            intervals_overlap(start_instant, occupied_end, busy.start_at, busy.end_at)
            for busy in (*booking_intervals, *time_off_intervals)
        ):
            continue

        slots.append(
            Slot(
                start_at=start_instant,
                end_at=service_end,
                local_time=f"{hour:02d}:{minute:02d}",
            )
        )
    return slots


def validate_slot_bookable(
    *,
    timezone: str,
    working_hours: list[WorkingHourRule],
    duration_minutes: int,
    buffer_after_minutes: int,
    booking_intervals: list[BusyInterval],
    time_off_intervals: list[BusyInterval],
    start_at: datetime,
    now: datetime,
) -> tuple[datetime, datetime, datetime]:
    """Authoritative slot check returning ``(start, service_end, occupied_end)`` in UTC."""

    def unavailable(message: str, fields: dict[str, str] | None = None) -> SlotUnavailableError:
        return SlotUnavailableError(message, fields)

    start_utc = start_at.astimezone(UTC) if start_at.tzinfo is not None else None
    if start_utc is None or start_utc <= now.astimezone(UTC):
        raise unavailable(
            "The selected time is in the past or invalid.",
            {"start_at": "Choose an upcoming available time slot."},
        )

    zone = ZoneInfo(timezone)
    local = start_utc.astimezone(zone)
    rule = next(
        (item for item in working_hours if item.day_of_week == _day_of_week(local.date())),
        None,
    )
    if rule is None or not rule.is_open:
        raise unavailable("The salon is closed on the selected day.")

    open_minutes = parse_time_minutes(rule.start_time)
    close_minutes = parse_time_minutes(rule.end_time)
    if open_minutes is None or close_minutes is None or close_minutes <= open_minutes:
        raise unavailable("The selected time falls outside salon working hours.")

    open_instant = local_to_utc(
        local.year,
        local.month,
        local.day,
        open_minutes // 60,
        open_minutes % 60,
        timezone,
    )
    close_instant = local_to_utc(
        local.year,
        local.month,
        local.day,
        close_minutes // 60,
        close_minutes % 60,
        timezone,
    )
    service_end = start_utc + timedelta(minutes=duration_minutes)
    occupied_end = start_utc + timedelta(minutes=duration_minutes + buffer_after_minutes)
    if (
        open_instant is None
        or close_instant is None
        or start_utc < open_instant
        or service_end > close_instant
    ):
        raise unavailable("The selected time falls outside salon working hours.")

    if any(
        intervals_overlap(start_utc, occupied_end, busy.start_at, busy.end_at)
        for busy in time_off_intervals
    ):
        raise unavailable("The selected time overlaps a salon unavailable period.")

    if any(
        intervals_overlap(start_utc, occupied_end, busy.start_at, busy.end_at)
        for busy in booking_intervals
    ):
        raise unavailable("The selected time is no longer available.")

    return start_utc, service_end, occupied_end
