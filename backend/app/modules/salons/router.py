"""Salon HTTP endpoints: public discovery and owner salon settings."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.infrastructure.database import get_session
from app.modules.identity.dependencies import CurrentUser, require_csrf, require_roles
from app.modules.identity.domain import Role
from app.modules.salons import service as salons_service
from app.modules.salons.schemas import (
    OwnerSalonResponse,
    PublicSalonListResponse,
    PublicSalonSummary,
    UpdateSalonRequest,
)
from app.modules.salons.service import SalonRecord
from app.modules.services import service as services_service
from app.modules.services.schemas import PublicServiceSummary

public_router = APIRouter(tags=["salons"])
owner_router = APIRouter(prefix="/owner", tags=["owner-salon"])

DatabaseSession = Annotated[Session, Depends(get_session)]
OwnerUser = Annotated[CurrentUser, Depends(require_roles(Role.SALON_OWNER))]


def _owner_salon_response(record: SalonRecord) -> OwnerSalonResponse:
    return OwnerSalonResponse(
        id=record.id,
        owner_user_id=record.owner_user_id,
        slug=record.slug,
        name=record.name,
        description=record.description,
        city=record.city,
        address=record.address,
        phone=record.phone,
        timezone=record.timezone,
        is_published=record.is_published,
        created_at=record.created_at,
    )


@public_router.get("/salons", response_model=PublicSalonListResponse)
def list_public_salons(session: DatabaseSession) -> PublicSalonListResponse:
    salons = salons_service.list_published(session)
    grouped = services_service.list_public_active_services_by_salons(
        session,
        [salon.id for salon in salons],
    )
    return PublicSalonListResponse(
        items=[
            PublicSalonSummary(
                id=salon.id,
                slug=salon.slug,
                name=salon.name,
                description=salon.description,
                city=salon.city,
                address=salon.address,
                phone=salon.phone,
                timezone=salon.timezone,
                services=[
                    PublicServiceSummary(
                        id=service.id,
                        name=service.name,
                        description=service.description,
                        duration_minutes=service.duration_minutes,
                        buffer_after_minutes=service.buffer_after_minutes,
                        price_minor=service.price_minor,
                        currency=service.currency,
                    )
                    for service in grouped.get(salon.id, [])
                ],
            )
            for salon in salons
        ]
    )


@owner_router.get("/salon", response_model=OwnerSalonResponse)
def get_owner_salon(
    current_user: OwnerUser,
    session: DatabaseSession,
) -> OwnerSalonResponse:
    record = salons_service.resolve_owner_salon(session, current_user.user.id)
    return _owner_salon_response(record)


@owner_router.put(
    "/salon",
    response_model=OwnerSalonResponse,
    dependencies=[Depends(require_csrf)],
)
def update_owner_salon(
    payload: UpdateSalonRequest,
    current_user: OwnerUser,
    session: DatabaseSession,
) -> OwnerSalonResponse:
    record = salons_service.update_owner_salon(
        session,
        current_user.user.id,
        name=payload.name,
        description=payload.description,
        city=payload.city,
        address=payload.address,
        phone=payload.phone,
        timezone=payload.timezone,
        is_published=payload.is_published,
    )
    return _owner_salon_response(record)
