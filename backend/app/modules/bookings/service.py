"""Booking use cases: availability, creation, cancellation, rescheduling, and owner views.

All authoritative checks happen here. Slot availability shown to a browser is advisory; creation
and rescheduling revalidate inside the same transaction that holds a lock on the salon row, and
the PostgreSQL exclusion constraint is the final guard against overlapping confirmed bookings.
"""

from __future__ import annotations

import hashlib
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.modules.availability import service as availability_service
from app.modules.availability.domain import (
    BusyInterval,
    Slot,
    SlotUnavailableError,
    compute_available_slots,
    validate_slot_bookable,
)
from app.modules.bookings import repository
from app.modules.bookings.domain import (
    BOOKING_STATUSES,
    CANCELLED_STATUSES,
    is_owner_transition_target,
    parse_instant,
)
from app.modules.bookings.models import Booking, BookingEvent
from app.modules.bookings.schemas import (
    BookingEventResponse,
    BookingResponse,
    CustomerBookingStats,
    CustomerBookingsResponse,
    OwnerBookingResponse,
    OwnerBookingsResponse,
    OwnerCustomerSummary,
    OwnerDashboardResponse,
    OwnerDashboardStats,
    OwnerStatusBreakdown,
)
from app.modules.identity import service as identity_service
from app.modules.identity.domain import DomainValidationError
from app.modules.salons import service as salons_service
from app.modules.salons.schemas import OwnerSalonResponse
from app.modules.services import service as services_service

VALIDATION_ERROR_CODE = "VALIDATION_ERROR"
SLOT_UNAVAILABLE_CODE = "SLOT_UNAVAILABLE"
INVALID_STATE_TRANSITION_CODE = "INVALID_STATE_TRANSITION"
IDEMPOTENCY_KEY_REUSED_CODE = "IDEMPOTENCY_KEY_REUSED"
BOOKING_NOT_FOUND_CODE = "BOOKING_NOT_FOUND"

NOTES_MAX_LENGTH = 300
REASON_MAX_LENGTH = 240
IDEMPOTENCY_KEY_MAX_LENGTH = 512


@dataclass(frozen=True, slots=True)
class PublicAvailability:
    salon_slug: str
    timezone: str
    date: str
    slots: list[Slot]


def _busy_intervals(rows: list[tuple[datetime, datetime]]) -> list[BusyInterval]:
    return [BusyInterval(start_at=start_at, end_at=end_at) for start_at, end_at in rows]


def _slot_error(error: SlotUnavailableError) -> AppError:
    return AppError(SLOT_UNAVAILABLE_CODE, error.message, 409, error.fields)


def _event_response(event: BookingEvent) -> BookingEventResponse:
    return BookingEventResponse(
        id=event.id,
        event_type=event.event_type,
        actor_role=event.actor_role,
        note=event.note,
        created_at=event.created_at,
    )


def _booking_fields(booking: Booking) -> dict[str, object]:
    return {
        "id": booking.id,
        "salon_id": booking.salon_id,
        "salon_name": booking.salon_name_snapshot,
        "salon_slug": booking.salon_slug_snapshot,
        "salon_timezone": booking.salon_timezone,
        "service_id": booking.service_id,
        "service_name": booking.service_name_snapshot,
        "duration_minutes": booking.duration_minutes_snapshot,
        "buffer_after_minutes": booking.buffer_after_snapshot,
        "price_minor": booking.price_minor_snapshot,
        "currency": booking.currency_snapshot,
        "start_at": booking.start_at,
        "end_at": booking.end_at,
        "occupied_end_at": booking.occupied_end_at,
        "status": booking.status,
        "notes": booking.notes,
        "cancellation_reason": booking.cancellation_reason,
        "created_at": booking.created_at,
        "updated_at": booking.updated_at,
        "events": [
            _event_response(event)
            for event in sorted(booking.events, key=lambda item: item.sequence)
        ],
    }


def to_booking_response(booking: Booking) -> BookingResponse:
    return BookingResponse(**_booking_fields(booking))


def _owner_booking_response(
    booking: Booking,
    profile: identity_service.UserProfile | None,
) -> OwnerBookingResponse:
    if profile is None:
        profile = identity_service.UserProfile(
            id=booking.customer_user_id,
            full_name="",
            phone=None,
        )
    return OwnerBookingResponse(
        **_booking_fields(booking),
        customer=OwnerCustomerSummary(
            id=profile.id,
            full_name=profile.full_name,
            phone=profile.phone,
        ),
    )


def _append_event(
    booking: Booking,
    *,
    event_type: str,
    actor_role: str,
    note: str | None,
    now: datetime,
) -> BookingEvent:
    next_sequence = max((event.sequence for event in booking.events), default=0) + 1
    event = BookingEvent(
        id=uuid.uuid4(),
        booking_id=booking.id,
        sequence=next_sequence,
        event_type=event_type,
        actor_role=actor_role,
        note=note,
        created_at=now,
    )
    booking.events.append(event)
    return event


def _today_in_timezone(timezone: str) -> str:
    return datetime.now(ZoneInfo(timezone)).date().isoformat()


def get_public_availability(
    session: Session,
    *,
    slug: str,
    service_id_raw: str,
    date_raw: str | None,
) -> PublicAvailability:
    """Return future bookable slots for a published salon and its active service."""

    salon = salons_service.get_published_by_slug(session, slug)
    if salon is None:
        raise AppError("SALON_NOT_FOUND", "Salon not found.", 404)

    try:
        service_id = uuid.UUID(service_id_raw)
    except (ValueError, AttributeError, TypeError):
        raise AppError("SERVICE_NOT_FOUND", "Active service not found.", 404) from None

    service = services_service.get_active_service_for_salon(session, salon.id, service_id)
    if service is None:
        raise AppError("SERVICE_NOT_FOUND", "Active service not found.", 404)

    date_str = date_raw if date_raw else _today_in_timezone(salon.timezone)
    schedule = availability_service.get_schedule(session, salon.id)
    booking_intervals = _busy_intervals(
        repository.list_confirmed_intervals(session, salon.id)
    )
    try:
        slots = compute_available_slots(
            timezone=salon.timezone,
            working_hours=schedule.working_hours,
            duration_minutes=service.duration_minutes,
            buffer_after_minutes=service.buffer_after_minutes,
            booking_intervals=booking_intervals,
            time_off_intervals=schedule.time_off,
            date_str=date_str,
            now=datetime.now(UTC),
        )
    except DomainValidationError as error:
        raise AppError(
            VALIDATION_ERROR_CODE,
            "The request contains invalid values.",
            422,
            {error.field or "date": error.message},
        ) from error

    return PublicAvailability(
        salon_slug=salon.slug,
        timezone=salon.timezone,
        date=date_str,
        slots=slots,
    )


def list_customer_bookings(
    session: Session,
    customer_user_id: uuid.UUID,
    scope: str,
) -> CustomerBookingsResponse:
    mine = repository.list_for_customer(session, customer_user_id)
    now = datetime.now(UTC)

    stats = CustomerBookingStats(
        upcoming_count=sum(
            1 for item in mine if item.status == "confirmed" and item.start_at >= now
        ),
        completed_count=sum(1 for item in mine if item.status == "completed"),
        cancelled_count=sum(1 for item in mine if item.status in CANCELLED_STATUSES),
        total_spent_minor=sum(
            item.price_minor_snapshot for item in mine if item.status == "completed"
        ),
    )

    if scope == "upcoming":
        filtered = [
            item for item in mine if item.status == "confirmed" and item.start_at >= now
        ]
    elif scope == "past":
        filtered = [
            item
            for item in mine
            if item.status in {"completed", "no_show"}
            or (item.status == "confirmed" and item.start_at < now)
        ]
    elif scope == "cancelled":
        filtered = [item for item in mine if item.status in CANCELLED_STATUSES]
    else:
        filtered = mine

    return CustomerBookingsResponse(
        stats=stats,
        items=[to_booking_response(item) for item in filtered],
    )


def _fingerprint(
    salon_id: uuid.UUID,
    service_id: uuid.UUID,
    start_at_raw: str,
    notes: str | None,
) -> str:
    raw = f"{salon_id}|{service_id}|{start_at_raw}|{notes or ''}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _replayed_or_reused(
    existing: Booking,
    fingerprint: str,
) -> tuple[BookingResponse, bool]:
    if existing.idempotency_fingerprint != fingerprint:
        raise AppError(
            IDEMPOTENCY_KEY_REUSED_CODE,
            "This Idempotency-Key was already used with a different booking request.",
            409,
        )
    return to_booking_response(existing), False


def create_booking(
    session: Session,
    customer_user_id: uuid.UUID,
    *,
    salon_id: uuid.UUID,
    service_id: uuid.UUID,
    start_at_raw: str,
    notes_raw: str | None,
    idempotency_key_raw: str | None,
) -> tuple[BookingResponse, bool]:
    """Create a confirmed booking, or replay the original for the same idempotency key."""

    notes = (
        notes_raw.strip()[:NOTES_MAX_LENGTH]
        if isinstance(notes_raw, str) and notes_raw.strip()
        else None
    )
    idempotency_key = (
        idempotency_key_raw.strip()
        if isinstance(idempotency_key_raw, str) and idempotency_key_raw.strip()
        else None
    )
    if idempotency_key is not None and len(idempotency_key) > IDEMPOTENCY_KEY_MAX_LENGTH:
        raise AppError(
            VALIDATION_ERROR_CODE,
            "The request contains invalid values.",
            422,
            {"Idempotency-Key": "Use at most 512 characters."},
        )

    fingerprint = _fingerprint(salon_id, service_id, start_at_raw, notes)
    if idempotency_key is not None:
        existing = repository.get_by_customer_and_key(
            session,
            customer_user_id,
            idempotency_key,
        )
        if existing is not None:
            return _replayed_or_reused(existing, fingerprint)

    # Serialize booking commands for one salon so overlap checks and inserts are atomic.
    try:
        salon = salons_service.get_published_for_update(session, salon_id)
    except Exception:
        session.rollback()
        raise
    if salon is None:
        session.rollback()
        raise AppError(
            "SALON_NOT_FOUND",
            "The selected salon is not available.",
            404,
        )

    try:
        service = services_service.get_active_service_for_salon(
            session,
            salon.id,
            service_id,
        )
    except Exception:
        session.rollback()
        raise
    if service is None:
        session.rollback()
        raise AppError(
            "SERVICE_NOT_FOUND",
            "The selected service is not active.",
            404,
        )

    start_at = parse_instant(start_at_raw)
    if start_at is None:
        session.rollback()
        raise AppError(
            SLOT_UNAVAILABLE_CODE,
            "The selected time is in the past or invalid.",
            409,
            {"start_at": "Choose an upcoming available time slot."},
        )

    try:
        schedule = availability_service.get_schedule(session, salon.id)
        busy = _busy_intervals(repository.list_confirmed_intervals(session, salon.id))
        now = datetime.now(UTC)
        start_utc, end_at, occupied_end_at = validate_slot_bookable(
            timezone=salon.timezone,
            working_hours=schedule.working_hours,
            duration_minutes=service.duration_minutes,
            buffer_after_minutes=service.buffer_after_minutes,
            booking_intervals=busy,
            time_off_intervals=schedule.time_off,
            start_at=start_at,
            now=now,
        )
    except SlotUnavailableError as error:
        session.rollback()
        raise _slot_error(error) from error
    except Exception:
        session.rollback()
        raise

    booking_id = uuid.uuid4()
    booking = Booking(
        id=booking_id,
        salon_id=salon.id,
        customer_user_id=customer_user_id,
        service_id=service.id,
        salon_name_snapshot=salon.name,
        salon_slug_snapshot=salon.slug,
        salon_timezone=salon.timezone,
        service_name_snapshot=service.name,
        duration_minutes_snapshot=service.duration_minutes,
        buffer_after_snapshot=service.buffer_after_minutes,
        price_minor_snapshot=service.price_minor,
        currency_snapshot=service.currency,
        start_at=start_utc,
        end_at=end_at,
        occupied_end_at=occupied_end_at,
        status="confirmed",
        notes=notes,
        cancellation_reason=None,
        idempotency_key=idempotency_key,
        idempotency_fingerprint=fingerprint if idempotency_key is not None else None,
        created_at=now,
        updated_at=now,
    )
    booking.events = [
        BookingEvent(
            id=uuid.uuid4(),
            booking_id=booking_id,
            sequence=1,
            event_type="created",
            actor_role="customer",
            note="رزرو توسط مشتری ثبت شد",
            created_at=now,
        )
    ]
    repository.add_booking(session, booking)

    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        if idempotency_key is not None:
            existing = repository.get_by_customer_and_key(
                session,
                customer_user_id,
                idempotency_key,
            )
            if existing is not None:
                return _replayed_or_reused(existing, fingerprint)
        raise AppError(
            SLOT_UNAVAILABLE_CODE,
            "The selected time is no longer available.",
            409,
        ) from None

    return to_booking_response(booking), True


def cancel_booking(
    session: Session,
    customer_user_id: uuid.UUID,
    booking_id: uuid.UUID,
    reason_raw: str | None,
) -> BookingResponse:
    booking = repository.get_by_id(session, booking_id, for_update=True)
    if booking is None:
        raise AppError(BOOKING_NOT_FOUND_CODE, "Booking not found.", 404)
    if booking.customer_user_id != customer_user_id:
        session.rollback()
        raise AppError(
            "FORBIDDEN",
            "You do not have permission to cancel this booking.",
            403,
        )
    if booking.status != "confirmed":
        session.rollback()
        raise AppError(
            INVALID_STATE_TRANSITION_CODE,
            "Only confirmed bookings can be cancelled.",
            409,
        )

    reason = (
        reason_raw.strip()[:REASON_MAX_LENGTH]
        if isinstance(reason_raw, str) and reason_raw.strip()
        else None
    )
    now = datetime.now(UTC)
    booking.status = "cancelled_by_customer"
    booking.cancellation_reason = reason
    booking.updated_at = now
    _append_event(
        booking,
        event_type="cancelled_by_customer",
        actor_role="customer",
        note=reason or "لغو توسط مشتری",
        now=now,
    )
    session.commit()
    return to_booking_response(booking)


def reschedule_booking(
    session: Session,
    customer_user_id: uuid.UUID,
    booking_id: uuid.UUID,
    start_at_raw: str,
) -> BookingResponse:
    booking = repository.get_by_id(session, booking_id, for_update=True)
    if booking is None:
        raise AppError(BOOKING_NOT_FOUND_CODE, "Booking not found.", 404)
    if booking.customer_user_id != customer_user_id:
        session.rollback()
        raise AppError(
            "FORBIDDEN",
            "You do not have permission to reschedule this booking.",
            403,
        )
    if booking.status != "confirmed":
        session.rollback()
        raise AppError(
            INVALID_STATE_TRANSITION_CODE,
            "Only confirmed bookings can be rescheduled.",
            409,
        )

    salon = salons_service.get_published_for_update(session, booking.salon_id)
    service = services_service.get_service_record(session, booking.service_id)
    if salon is None or service is None:
        session.rollback()
        raise AppError(
            "SALON_NOT_FOUND",
            "Salon or service is no longer available.",
            409,
        )

    start_at = parse_instant(start_at_raw)
    if start_at is None:
        session.rollback()
        raise AppError(
            SLOT_UNAVAILABLE_CODE,
            "The selected time is in the past or invalid.",
            409,
            {"start_at": "Choose an upcoming available time slot."},
        )

    try:
        schedule = availability_service.get_schedule(session, salon.id)
        busy = _busy_intervals(
            repository.list_confirmed_intervals(
                session,
                salon.id,
                exclude_booking_id=booking.id,
            )
        )
        now = datetime.now(UTC)
        # Keep the material terms snapshotted at creation; only the time changes.
        start_utc, end_at, occupied_end_at = validate_slot_bookable(
            timezone=salon.timezone,
            working_hours=schedule.working_hours,
            duration_minutes=booking.duration_minutes_snapshot,
            buffer_after_minutes=booking.buffer_after_snapshot,
            booking_intervals=busy,
            time_off_intervals=schedule.time_off,
            start_at=start_at,
            now=now,
        )
    except SlotUnavailableError as error:
        session.rollback()
        raise _slot_error(error) from error
    except Exception:
        session.rollback()
        raise

    booking.start_at = start_utc
    booking.end_at = end_at
    booking.occupied_end_at = occupied_end_at
    booking.updated_at = now
    _append_event(
        booking,
        event_type="rescheduled",
        actor_role="customer",
        note="تغییر زمان نوبت توسط مشتری",
        now=now,
    )
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise AppError(
            SLOT_UNAVAILABLE_CODE,
            "The selected time is no longer available.",
            409,
        ) from None
    return to_booking_response(booking)


def owner_dashboard(
    session: Session,
    owner_user_id: uuid.UUID,
) -> OwnerDashboardResponse:
    salon = salons_service.resolve_owner_salon(session, owner_user_id)
    salon_bookings = repository.list_for_salon(session, salon.id)
    salon_services = services_service.list_owner_services(session, salon.id)
    now = datetime.now(UTC)
    zone = ZoneInfo(salon.timezone)
    today = datetime.now(zone).date()

    today_count = sum(
        1
        for booking in salon_bookings
        if booking.status in {"confirmed", "completed"}
        and booking.start_at.astimezone(zone).date() == today
    )
    upcoming_count = sum(
        1
        for booking in salon_bookings
        if booking.status == "confirmed" and booking.start_at >= now
    )
    revenue_minor = sum(
        booking.price_minor_snapshot
        for booking in salon_bookings
        if booking.status in {"confirmed", "completed"}
    )

    status_counts = {status: 0 for status in BOOKING_STATUSES}
    for booking in salon_bookings:
        if booking.status in status_counts:
            status_counts[booking.status] += 1

    salon_response = OwnerSalonResponse(
        id=salon.id,
        owner_user_id=salon.owner_user_id,
        slug=salon.slug,
        name=salon.name,
        description=salon.description,
        city=salon.city,
        address=salon.address,
        phone=salon.phone,
        timezone=salon.timezone,
        is_published=salon.is_published,
        created_at=salon.created_at,
    )
    return OwnerDashboardResponse(
        salon=salon_response,
        stats=OwnerDashboardStats(
            today_bookings=today_count,
            upcoming_bookings=upcoming_count,
            active_services=sum(1 for service in salon_services if service.is_active),
            monthly_revenue_minor=revenue_minor,
        ),
        status_breakdown=[
            OwnerStatusBreakdown(status=status, count=status_counts[status])
            for status in BOOKING_STATUSES
        ],
    )


def list_owner_bookings(
    session: Session,
    owner_user_id: uuid.UUID,
    status_filter: str,
) -> OwnerBookingsResponse:
    salon = salons_service.resolve_owner_salon(session, owner_user_id)
    salon_bookings = repository.list_for_salon(session, salon.id)
    if status_filter != "all":
        salon_bookings = [
            booking for booking in salon_bookings if booking.status == status_filter
        ]
    profiles = identity_service.list_user_profiles(
        session,
        [booking.customer_user_id for booking in salon_bookings],
    )
    return OwnerBookingsResponse(
        items=[
            _owner_booking_response(booking, profiles.get(booking.customer_user_id))
            for booking in salon_bookings
        ]
    )


def update_owner_booking_status(
    session: Session,
    owner_user_id: uuid.UUID,
    booking_id: uuid.UUID,
    status_raw: object,
    reason_raw: object,
) -> OwnerBookingResponse:
    salon = salons_service.resolve_owner_salon(session, owner_user_id)
    booking = repository.get_by_id(session, booking_id, for_update=True)
    if booking is None:
        raise AppError(BOOKING_NOT_FOUND_CODE, "Booking not found.", 404)
    if booking.salon_id != salon.id:
        session.rollback()
        raise AppError(
            "FORBIDDEN",
            "You do not have permission to manage bookings for another salon.",
            403,
        )
    if not is_owner_transition_target(status_raw):
        session.rollback()
        raise AppError(
            VALIDATION_ERROR_CODE,
            "The request contains invalid values.",
            422,
            {"status": "Choose completed, no_show, or cancelled_by_owner."},
        )
    if booking.status != "confirmed":
        session.rollback()
        raise AppError(
            INVALID_STATE_TRANSITION_CODE,
            "Only confirmed bookings can be updated.",
            409,
        )

    target_status = str(status_raw)
    reason = (
        reason_raw.strip()[:REASON_MAX_LENGTH]
        if isinstance(reason_raw, str) and reason_raw.strip()
        else None
    )
    now = datetime.now(UTC)
    booking.status = target_status
    if target_status == "cancelled_by_owner":
        booking.cancellation_reason = reason
    booking.updated_at = now
    _append_event(
        booking,
        event_type=target_status,
        actor_role="salon_owner",
        note=reason or f"تغییر وضعیت توسط سالن‌دار به {target_status}",
        now=now,
    )
    session.commit()

    profiles = identity_service.list_user_profiles(session, [booking.customer_user_id])
    return _owner_booking_response(booking, profiles.get(booking.customer_user_id))
