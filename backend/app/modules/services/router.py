"""Owner service management endpoints."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.infrastructure.database import get_session
from app.modules.identity.dependencies import CurrentUser, require_csrf, require_roles
from app.modules.identity.domain import Role
from app.modules.salons import service as salons_service
from app.modules.services import service as services_service
from app.modules.services.schemas import (
    CreateServiceRequest,
    OwnerServiceListResponse,
    OwnerServiceResponse,
    UpdateServiceRequest,
    service_dto,
)

owner_router = APIRouter(prefix="/owner", tags=["owner-services"])

DatabaseSession = Annotated[Session, Depends(get_session)]
OwnerUser = Annotated[CurrentUser, Depends(require_roles(Role.SALON_OWNER))]


@owner_router.get("/services", response_model=OwnerServiceListResponse)
def list_owner_services(
    current_user: OwnerUser,
    session: DatabaseSession,
) -> OwnerServiceListResponse:
    salon = salons_service.resolve_owner_salon(session, current_user.user.id)
    services = services_service.list_owner_services(session, salon.id)
    return OwnerServiceListResponse(items=[service_dto(service) for service in services])


@owner_router.post(
    "/services",
    response_model=OwnerServiceResponse,
    status_code=201,
    dependencies=[Depends(require_csrf)],
)
def create_owner_service(
    payload: CreateServiceRequest,
    current_user: OwnerUser,
    session: DatabaseSession,
) -> OwnerServiceResponse:
    salon = salons_service.resolve_owner_salon(session, current_user.user.id)
    record = services_service.create_owner_service(
        session,
        salon.id,
        name=payload.name,
        description=payload.description,
        duration_minutes=payload.duration_minutes,
        buffer_after_minutes=payload.buffer_after_minutes,
        price_minor=payload.price_minor,
        is_active=payload.is_active,
    )
    return service_dto(record)


@owner_router.patch(
    "/services/{service_id}",
    response_model=OwnerServiceResponse,
    dependencies=[Depends(require_csrf)],
)
def update_owner_service(
    service_id: uuid.UUID,
    payload: UpdateServiceRequest,
    current_user: OwnerUser,
    session: DatabaseSession,
) -> OwnerServiceResponse:
    salon = salons_service.resolve_owner_salon(session, current_user.user.id)
    updates = payload.model_dump(exclude_unset=True)
    record = services_service.update_owner_service(session, salon.id, service_id, updates)
    return service_dto(record)
