"""Availability HTTP endpoints: public slots and owner schedule management."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.infrastructure.database import get_session
from app.modules.availability import service as availability_service
from app.modules.availability.schemas import (
    AvailableSlotResponse,
    CreateTimeOffRequest,
    OwnerAvailabilityResponse,
    SalonAvailabilityResponse,
    TimeOffEntryResponse,
    UpdateWorkingHoursRequest,
    WorkingHourEntryResponse,
    WorkingHoursResponse,
)
from app.modules.bookings import service as bookings_service
from app.modules.identity.dependencies import CurrentUser, require_csrf, require_roles
from app.modules.identity.domain import Role
from app.modules.salons import service as salons_service

public_router = APIRouter(tags=["availability"])
owner_router = APIRouter(prefix="/owner", tags=["owner-availability"])

DatabaseSession = Annotated[Session, Depends(get_session)]
OwnerUser = Annotated[CurrentUser, Depends(require_roles(Role.SALON_OWNER))]


def _working_hour_entry(
    record: availability_service.WorkingHourRecord,
) -> WorkingHourEntryResponse:
    return WorkingHourEntryResponse(
        day_of_week=record.day_of_week,
        is_open=record.is_open,
        start_time=record.start_time,
        end_time=record.end_time,
    )


def _time_off_entry(record: availability_service.TimeOffRecord) -> TimeOffEntryResponse:
    return TimeOffEntryResponse(
        id=record.id,
        salon_id=record.salon_id,
        title=record.title,
        start_at=record.start_at,
        end_at=record.end_at,
        created_at=record.created_at,
    )


@public_router.get(
    "/salons/{slug}/availability",
    response_model=SalonAvailabilityResponse,
)
def get_salon_availability(
    slug: str,
    session: DatabaseSession,
    service_id: str = Query(default=""),
    date: str | None = Query(default=None),
) -> SalonAvailabilityResponse:
    availability = bookings_service.get_public_availability(
        session,
        slug=slug,
        service_id_raw=service_id,
        date_raw=date,
    )
    return SalonAvailabilityResponse(
        salon_slug=availability.salon_slug,
        timezone=availability.timezone,
        date=availability.date,
        slots=[
            AvailableSlotResponse(
                start_at=slot.start_at,
                end_at=slot.end_at,
                local_time=slot.local_time,
            )
            for slot in availability.slots
        ],
    )


@owner_router.get("/availability", response_model=OwnerAvailabilityResponse)
def get_owner_availability(
    current_user: OwnerUser,
    session: DatabaseSession,
) -> OwnerAvailabilityResponse:
    salon = salons_service.resolve_owner_salon(session, current_user.user.id)
    availability = availability_service.get_owner_availability(
        session,
        salon.id,
        salon.timezone,
    )
    return OwnerAvailabilityResponse(
        timezone=availability.timezone,
        working_hours=[
            _working_hour_entry(entry) for entry in availability.working_hours
        ],
        time_off=[_time_off_entry(entry) for entry in availability.time_off],
    )


@owner_router.put(
    "/working-hours",
    response_model=WorkingHoursResponse,
    dependencies=[Depends(require_csrf)],
)
def update_owner_working_hours(
    payload: UpdateWorkingHoursRequest,
    current_user: OwnerUser,
    session: DatabaseSession,
) -> WorkingHoursResponse:
    salon = salons_service.resolve_owner_salon(session, current_user.user.id)
    records = availability_service.replace_working_hours(
        session,
        salon.id,
        payload.working_hours,
    )
    return WorkingHoursResponse(
        working_hours=[_working_hour_entry(entry) for entry in records]
    )


@owner_router.post(
    "/time-off",
    response_model=TimeOffEntryResponse,
    status_code=201,
    dependencies=[Depends(require_csrf)],
)
def create_owner_time_off(
    payload: CreateTimeOffRequest,
    current_user: OwnerUser,
    session: DatabaseSession,
) -> TimeOffEntryResponse:
    salon = salons_service.resolve_owner_salon(session, current_user.user.id)
    record = availability_service.create_time_off(
        session,
        salon.id,
        title=payload.title,
        start_at_raw=payload.start_at,
        end_at_raw=payload.end_at,
    )
    return _time_off_entry(record)


@owner_router.delete(
    "/time-off/{time_off_id}",
    status_code=204,
    dependencies=[Depends(require_csrf)],
)
def delete_owner_time_off(
    time_off_id: uuid.UUID,
    current_user: OwnerUser,
    session: DatabaseSession,
) -> None:
    salon = salons_service.resolve_owner_salon(session, current_user.user.id)
    availability_service.delete_time_off(session, salon.id, time_off_id)
