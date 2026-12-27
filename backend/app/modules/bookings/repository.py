"""Persistence queries for bookings and append-only booking events."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.modules.bookings.models import Booking, BookingEvent


def _with_events(statement):
    return statement.options(selectinload(Booking.events))


def get_by_id(
    session: Session,
    booking_id: uuid.UUID,
    *,
    for_update: bool = False,
) -> Booking | None:
    statement = _with_events(select(Booking).where(Booking.id == booking_id))
    if for_update:
        statement = statement.with_for_update()
    return session.scalar(statement)


def get_by_customer_and_key(
    session: Session,
    customer_user_id: uuid.UUID,
    idempotency_key: str,
) -> Booking | None:
    statement = _with_events(
        select(Booking).where(
            Booking.customer_user_id == customer_user_id,
            Booking.idempotency_key == idempotency_key,
        )
    )
    return session.scalar(statement)


def list_for_customer(session: Session, customer_user_id: uuid.UUID) -> list[Booking]:
    statement = _with_events(
        select(Booking)
        .where(Booking.customer_user_id == customer_user_id)
        .order_by(Booking.start_at.desc(), Booking.id)
    )
    return list(session.scalars(statement))


def list_for_salon(session: Session, salon_id: uuid.UUID) -> list[Booking]:
    statement = _with_events(
        select(Booking)
        .where(Booking.salon_id == salon_id)
        .order_by(Booking.start_at.desc(), Booking.id)
    )
    return list(session.scalars(statement))


def list_confirmed_intervals(
    session: Session,
    salon_id: uuid.UUID,
    *,
    exclude_booking_id: uuid.UUID | None = None,
) -> list[tuple[datetime, datetime]]:
    statement = select(Booking.start_at, Booking.occupied_end_at).where(
        Booking.salon_id == salon_id,
        Booking.status == "confirmed",
    )
    if exclude_booking_id is not None:
        statement = statement.where(Booking.id != exclude_booking_id)
    return [(row[0], row[1]) for row in session.execute(statement).all()]


def add_booking(session: Session, booking: Booking) -> Booking:
    session.add(booking)
    return booking


def add_event(session: Session, event: BookingEvent) -> BookingEvent:
    session.add(event)
    return event
