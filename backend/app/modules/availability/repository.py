"""Persistence queries for working hours and unavailable periods."""

from __future__ import annotations

import uuid
from collections.abc import Sequence

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.modules.availability.models import TimeOff, WorkingHour


def list_working_hours(session: Session, salon_id: uuid.UUID) -> list[WorkingHour]:
    statement = (
        select(WorkingHour)
        .where(WorkingHour.salon_id == salon_id)
        .order_by(WorkingHour.day_of_week)
    )
    return list(session.scalars(statement))


def replace_working_hours(
    session: Session,
    salon_id: uuid.UUID,
    entries: Sequence[tuple[int, bool, str, str]],
) -> None:
    """Replace the recurring weekly schedule for one salon inside one transaction."""

    session.execute(delete(WorkingHour).where(WorkingHour.salon_id == salon_id))
    for day_of_week, is_open, start_time, end_time in entries:
        session.add(
            WorkingHour(
                salon_id=salon_id,
                day_of_week=day_of_week,
                is_open=is_open,
                start_time=start_time,
                end_time=end_time,
            )
        )


def list_time_off(session: Session, salon_id: uuid.UUID) -> list[TimeOff]:
    statement = (
        select(TimeOff)
        .where(TimeOff.salon_id == salon_id)
        .order_by(TimeOff.start_at, TimeOff.id)
    )
    return list(session.scalars(statement))


def get_time_off(session: Session, time_off_id: uuid.UUID) -> TimeOff | None:
    return session.get(TimeOff, time_off_id)


def add_time_off(session: Session, entry: TimeOff) -> TimeOff:
    session.add(entry)
    session.flush()
    return entry


def delete_time_off(session: Session, entry: TimeOff) -> None:
    session.delete(entry)
