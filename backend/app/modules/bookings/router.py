"""Customer and owner booking HTTP endpoints."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Response
from sqlalchemy.orm import Session

from app.infrastructure.database import get_session
from app.modules.bookings import service as bookings_service
from app.modules.bookings.schemas import (
    BookingResponse,
    CancelBookingRequest,
    CreateBookingRequest,
    CustomerBookingsResponse,
    OwnerBookingResponse,
    OwnerBookingsResponse,
    OwnerDashboardResponse,
    RescheduleBookingRequest,
    UpdateBookingStatusRequest,
)
from app.modules.identity.dependencies import (
    CurrentUser,
    CurrentUserDep,
    require_csrf,
    require_roles,
)
from app.modules.identity.domain import Role

router = APIRouter(prefix="/bookings", tags=["bookings"])
owner_router = APIRouter(prefix="/owner", tags=["owner-bookings"])

DatabaseSession = Annotated[Session, Depends(get_session)]
OwnerUser = Annotated[CurrentUser, Depends(require_roles(Role.SALON_OWNER))]


@router.get("", response_model=CustomerBookingsResponse)
def list_customer_bookings(
    current_user: CurrentUserDep,
    session: DatabaseSession,
    scope: str = "all",
) -> CustomerBookingsResponse:
    return bookings_service.list_customer_bookings(session, current_user.user.id, scope)


@router.post(
    "",
    response_model=BookingResponse,
    dependencies=[Depends(require_csrf)],
)
def create_booking(
    payload: CreateBookingRequest,
    response: Response,
    current_user: CurrentUserDep,
    session: DatabaseSession,
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> BookingResponse:
    booking, created = bookings_service.create_booking(
        session,
        current_user.user.id,
        salon_id=payload.salon_id,
        service_id=payload.service_id,
        start_at_raw=payload.start_at,
        notes_raw=payload.notes,
        idempotency_key_raw=idempotency_key,
    )
    response.status_code = 201 if created else 200
    return booking


@router.post(
    "/{booking_id}/cancel",
    response_model=BookingResponse,
    dependencies=[Depends(require_csrf)],
)
def cancel_booking(
    booking_id: uuid.UUID,
    current_user: CurrentUserDep,
    session: DatabaseSession,
    payload: CancelBookingRequest | None = None,
) -> BookingResponse:
    reason = payload.reason if payload is not None else None
    return bookings_service.cancel_booking(
        session,
        current_user.user.id,
        booking_id,
        reason,
    )


@router.post(
    "/{booking_id}/reschedule",
    response_model=BookingResponse,
    dependencies=[Depends(require_csrf)],
)
def reschedule_booking(
    booking_id: uuid.UUID,
    payload: RescheduleBookingRequest,
    current_user: CurrentUserDep,
    session: DatabaseSession,
) -> BookingResponse:
    return bookings_service.reschedule_booking(
        session,
        current_user.user.id,
        booking_id,
        payload.start_at,
    )


@owner_router.get("/dashboard", response_model=OwnerDashboardResponse)
def get_owner_dashboard(
    current_user: OwnerUser,
    session: DatabaseSession,
) -> OwnerDashboardResponse:
    return bookings_service.owner_dashboard(session, current_user.user.id)


@owner_router.get("/bookings", response_model=OwnerBookingsResponse)
def list_owner_bookings(
    current_user: OwnerUser,
    session: DatabaseSession,
    status: str = "all",
) -> OwnerBookingsResponse:
    return bookings_service.list_owner_bookings(session, current_user.user.id, status)


@owner_router.post(
    "/bookings/{booking_id}/status",
    response_model=OwnerBookingResponse,
    dependencies=[Depends(require_csrf)],
)
def update_owner_booking_status(
    booking_id: uuid.UUID,
    payload: UpdateBookingStatusRequest,
    current_user: OwnerUser,
    session: DatabaseSession,
) -> OwnerBookingResponse:
    return bookings_service.update_owner_booking_status(
        session,
        current_user.user.id,
        booking_id,
        payload.status,
        payload.reason,
    )
