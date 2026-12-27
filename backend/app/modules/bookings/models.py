"""SQLAlchemy mappings for bookings, immutable snapshots, and append-only events."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    CHAR,
    CheckConstraint,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.infrastructure.database import Base, UTCDateTime
from app.modules.bookings.domain import BOOKING_STATUSES


def _status_in_clause() -> str:
    quoted = ", ".join(f"'{status}'" for status in BOOKING_STATUSES)
    return f"status IN ({quoted})"


class Booking(Base):
    __tablename__ = "bookings"
    __table_args__ = (
        CheckConstraint(_status_in_clause(), name="ck_bookings_status"),
        CheckConstraint("end_at > start_at", name="ck_bookings_end_after_start"),
        CheckConstraint(
            "occupied_end_at >= end_at",
            name="ck_bookings_occupied_end",
        ),
        UniqueConstraint(
            "customer_user_id",
            "idempotency_key",
            name="uq_bookings_customer_idempotency_key",
        ),
        Index("ix_bookings_salon_start_at", "salon_id", "start_at"),
        Index("ix_bookings_customer_start_at", "customer_user_id", "start_at"),
        Index("ix_bookings_salon_status", "salon_id", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    salon_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("salons.id", ondelete="CASCADE"),
        nullable=False,
    )
    customer_user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    service_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("services.id", ondelete="CASCADE"),
        nullable=False,
    )

    salon_name_snapshot: Mapped[str] = mapped_column(String(100), nullable=False)
    salon_slug_snapshot: Mapped[str] = mapped_column(String(120), nullable=False)
    salon_timezone: Mapped[str] = mapped_column(String(64), nullable=False)
    service_name_snapshot: Mapped[str] = mapped_column(String(100), nullable=False)
    duration_minutes_snapshot: Mapped[int] = mapped_column(Integer, nullable=False)
    buffer_after_snapshot: Mapped[int] = mapped_column(Integer, nullable=False)
    price_minor_snapshot: Mapped[int] = mapped_column(Integer, nullable=False)
    currency_snapshot: Mapped[str] = mapped_column(CHAR(3), nullable=False)

    start_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    end_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    occupied_end_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    status: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="confirmed",
        server_default="confirmed",
    )
    notes: Mapped[str | None] = mapped_column(String(300), nullable=True)
    cancellation_reason: Mapped[str | None] = mapped_column(String(240), nullable=True)

    idempotency_key: Mapped[str | None] = mapped_column(String(512), nullable=True)
    idempotency_fingerprint: Mapped[str | None] = mapped_column(String(64), nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime(),
        nullable=False,
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime(),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    events: Mapped[list[BookingEvent]] = relationship(
        back_populates="booking",
        order_by="BookingEvent.sequence",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class BookingEvent(Base):
    __tablename__ = "booking_events"
    __table_args__ = (
        UniqueConstraint(
            "booking_id",
            "sequence",
            name="uq_booking_events_booking_sequence",
        ),
        Index("ix_booking_events_booking_sequence", "booking_id", "sequence"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    booking_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("bookings.id", ondelete="CASCADE"),
        nullable=False,
    )
    sequence: Mapped[int] = mapped_column(Integer, nullable=False)
    event_type: Mapped[str] = mapped_column(String(40), nullable=False)
    actor_role: Mapped[str] = mapped_column(String(20), nullable=False)
    note: Mapped[str | None] = mapped_column(String(300), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime(),
        nullable=False,
        server_default=func.now(),
    )

    booking: Mapped[Booking] = relationship(back_populates="events")
