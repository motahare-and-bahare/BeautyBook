"""Availability use cases: weekly hours, time off, and schedule loading.

The framework-free slot arithmetic lives in ``domain.py``. This service owns persistence and
validation; booking conflict checks stay in the bookings module, which passes confirmed booking
intervals in.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.modules.availability import repository
from app.modules.availability.domain import (
    BusyInterval,
    WorkingHourRule,
    parse_time_minutes,
)
from app.modules.availability.models import TimeOff, WorkingHour
from app.modules.bookings.domain import parse_instant

VALIDATION_ERROR_CODE = "VALIDATION_ERROR"


@dataclass(frozen=True, slots=True)
class WorkingHourRecord:
    day_of_week: int
    is_open: bool
    start_time: str
    end_time: str


@dataclass(frozen=True, slots=True)
class TimeOffRecord:
    id: uuid.UUID
    salon_id: uuid.UUID
    title: str
    start_at: datetime
    end_at: datetime
    created_at: datetime


@dataclass(frozen=True, slots=True)
class OwnerAvailability:
    timezone: str
    working_hours: list[WorkingHourRecord]
    time_off: list[TimeOffRecord]


@dataclass(frozen=True, slots=True)
class Schedule:
    working_hours: list[WorkingHourRule]
    time_off: list[BusyInterval]


def _working_hour_record(row: WorkingHour) -> WorkingHourRecord:
    return WorkingHourRecord(
        day_of_week=row.day_of_week,
        is_open=row.is_open,
        start_time=row.start_time,
        end_time=row.end_time,
    )


def _time_off_record(row: TimeOff) -> TimeOffRecord:
    return TimeOffRecord(
        id=row.id,
        salon_id=row.salon_id,
        title=row.title,
        start_at=row.start_at,
        end_at=row.end_at,
        created_at=row.created_at,
    )


def get_owner_availability(
    session: Session,
    salon_id: uuid.UUID,
    timezone: str,
) -> OwnerAvailability:
    working_hours = [
        _working_hour_record(row) for row in repository.list_working_hours(session, salon_id)
    ]
    time_off = [_time_off_record(row) for row in repository.list_time_off(session, salon_id)]
    return OwnerAvailability(timezone=timezone, working_hours=working_hours, time_off=time_off)


def get_schedule(session: Session, salon_id: uuid.UUID) -> Schedule:
    """Load persisted rules as framework-free domain values for slot calculations."""

    rules = [
        WorkingHourRule(
            day_of_week=row.day_of_week,
            is_open=row.is_open,
            start_time=row.start_time,
            end_time=row.end_time,
        )
        for row in repository.list_working_hours(session, salon_id)
    ]
    time_off = [
        BusyInterval(start_at=row.start_at, end_at=row.end_at)
        for row in repository.list_time_off(session, salon_id)
    ]
    return Schedule(working_hours=rules, time_off=time_off)


def replace_working_hours(
    session: Session,
    salon_id: uuid.UUID,
    raw_entries: object,
) -> list[WorkingHourRecord]:
    """Validate exactly seven unique days and replace the schedule atomically."""

    if not isinstance(raw_entries, list) or len(raw_entries) != 7:
        raise AppError(
            VALIDATION_ERROR_CODE,
            "The request contains invalid values.",
            422,
            {"working_hours": "Provide all 7 days of the week."},
        )

    seen_days: set[int] = set()
    validated: list[WorkingHourRecord] = []
    for item in raw_entries:
        if not isinstance(item, dict):
            raise AppError(VALIDATION_ERROR_CODE, "Invalid working hour entry.", 422)

        day = item.get("day_of_week")
        is_open = item.get("is_open")
        start_time = item.get("start_time")
        end_time = item.get("end_time")

        if (
            not isinstance(day, int)
            or isinstance(day, bool)
            or day < 0
            or day > 6
            or day in seen_days
            or not isinstance(is_open, bool)
            or not isinstance(start_time, str)
            or not isinstance(end_time, str)
        ):
            raise AppError(VALIDATION_ERROR_CODE, "Invalid working hour entry.", 422)

        start_minutes = parse_time_minutes(start_time)
        end_minutes = parse_time_minutes(end_time)
        if (
            start_minutes is None
            or end_minutes is None
            or (is_open and end_minutes <= start_minutes)
        ):
            raise AppError(
                VALIDATION_ERROR_CODE,
                "Start time must be earlier than end time for open days.",
                422,
            )

        seen_days.add(day)
        validated.append(
            WorkingHourRecord(
                day_of_week=day,
                is_open=is_open,
                start_time=start_time,
                end_time=end_time,
            )
        )

    repository.replace_working_hours(
        session,
        salon_id,
        [
            (entry.day_of_week, entry.is_open, entry.start_time, entry.end_time)
            for entry in validated
        ],
    )
    session.commit()
    return validated


def create_time_off(
    session: Session,
    salon_id: uuid.UUID,
    *,
    title: object,
    start_at_raw: object,
    end_at_raw: object,
) -> TimeOffRecord:
    cleaned_title = title.strip() if isinstance(title, str) else ""
    start_at = parse_instant(start_at_raw)
    end_at = parse_instant(end_at_raw)
    if (
        not cleaned_title
        or len(cleaned_title) > 100
        or start_at is None
        or end_at is None
        or end_at <= start_at
    ):
        raise AppError(
            VALIDATION_ERROR_CODE,
            "Provide a valid title and time range where end_at is after start_at.",
            422,
        )

    now = datetime.now(UTC)
    entry = TimeOff(
        id=uuid.uuid4(),
        salon_id=salon_id,
        title=cleaned_title,
        start_at=start_at,
        end_at=end_at,
        created_at=now,
    )
    repository.add_time_off(session, entry)
    session.commit()
    session.refresh(entry)
    return _time_off_record(entry)


def delete_time_off(
    session: Session,
    salon_id: uuid.UUID,
    time_off_id: uuid.UUID,
) -> None:
    entry = repository.get_time_off(session, time_off_id)
    if entry is None:
        raise AppError("TIME_OFF_NOT_FOUND", "Time-off entry not found.", 404)
    if entry.salon_id != salon_id:
        raise AppError("FORBIDDEN", "You cannot delete another salon time-off.", 403)
    repository.delete_time_off(session, entry)
    session.commit()
