"""Service use cases and public DTOs shared with availability and bookings."""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.modules.identity.domain import DomainValidationError
from app.modules.services import repository
from app.modules.services.domain import (
    validate_buffer_after_minutes,
    validate_duration_minutes,
    validate_price_minor,
    validate_service_description,
    validate_service_name,
)
from app.modules.services.models import Service


@dataclass(frozen=True, slots=True)
class ServiceRecord:
    id: uuid.UUID
    salon_id: uuid.UUID
    name: str
    description: str
    duration_minutes: int
    buffer_after_minutes: int
    price_minor: int
    currency: str
    is_active: bool
    created_at: datetime


def to_record(service: Service) -> ServiceRecord:
    return ServiceRecord(
        id=service.id,
        salon_id=service.salon_id,
        name=service.name,
        description=service.description,
        duration_minutes=service.duration_minutes,
        buffer_after_minutes=service.buffer_after_minutes,
        price_minor=service.price_minor,
        currency=service.currency,
        is_active=service.is_active,
        created_at=service.created_at,
    )


def list_public_active_services_by_salons(
    session: Session,
    salon_ids: Sequence[uuid.UUID],
) -> dict[uuid.UUID, list[ServiceRecord]]:
    grouped: dict[uuid.UUID, list[ServiceRecord]] = {}
    for service in repository.list_by_salons(session, salon_ids, active_only=True):
        grouped.setdefault(service.salon_id, []).append(to_record(service))
    return grouped


def list_owner_services(session: Session, salon_id: uuid.UUID) -> list[ServiceRecord]:
    return [to_record(service) for service in repository.list_by_salons(session, [salon_id])]


def get_service_record(session: Session, service_id: uuid.UUID) -> ServiceRecord | None:
    service = repository.get_by_id(session, service_id)
    return None if service is None else to_record(service)


def get_active_service_for_salon(
    session: Session,
    salon_id: uuid.UUID,
    service_id: uuid.UUID,
) -> ServiceRecord | None:
    service = repository.get_by_id(session, service_id)
    if service is None or service.salon_id != salon_id or not service.is_active:
        return None
    return to_record(service)


def create_owner_service(
    session: Session,
    salon_id: uuid.UUID,
    *,
    name: str,
    description: str,
    duration_minutes: int,
    buffer_after_minutes: int,
    price_minor: int,
    is_active: bool,
) -> ServiceRecord:
    service = Service(
        salon_id=salon_id,
        name=name,
        description=description,
        duration_minutes=duration_minutes,
        buffer_after_minutes=buffer_after_minutes,
        price_minor=price_minor,
        currency="IRT",
        is_active=is_active,
    )
    session.add(service)
    session.commit()
    session.refresh(service)
    return to_record(service)


def update_owner_service(
    session: Session,
    salon_id: uuid.UUID,
    service_id: uuid.UUID,
    raw_updates: dict[str, object],
) -> ServiceRecord:
    """Validate every supplied partial field and apply it atomically.

    All validation errors are collected so the client sees every invalid field in one response.
    """

    service = repository.get_by_id(session, service_id)
    if service is None:
        raise AppError("SERVICE_NOT_FOUND", "Service not found.", 404)
    if service.salon_id != salon_id:
        raise AppError("FORBIDDEN", "You cannot modify another salon service.", 403)

    errors: dict[str, str] = {}
    cleaned: dict[str, object] = {}

    def apply(field: str, validator: object, value: object) -> None:
        try:
            cleaned[field] = validator(value)  # type: ignore[operator]
        except DomainValidationError as error:
            errors[field] = error.message

    if "name" in raw_updates:
        apply("name", validate_service_name, raw_updates["name"])
    if "description" in raw_updates:
        apply("description", validate_service_description, raw_updates["description"])
    if "duration_minutes" in raw_updates:
        apply("duration_minutes", validate_duration_minutes, raw_updates["duration_minutes"])
    if "buffer_after_minutes" in raw_updates:
        apply(
            "buffer_after_minutes",
            validate_buffer_after_minutes,
            raw_updates["buffer_after_minutes"],
        )
    if "price_minor" in raw_updates:
        apply("price_minor", validate_price_minor, raw_updates["price_minor"])
    if "is_active" in raw_updates:
        value = raw_updates["is_active"]
        if not isinstance(value, bool):
            errors["is_active"] = "Active flag must be boolean."
        else:
            cleaned["is_active"] = value

    if errors:
        raise AppError(
            "VALIDATION_ERROR",
            "The request contains invalid values.",
            422,
            errors,
        )

    for field, value in cleaned.items():
        setattr(service, field, value)
    session.commit()
    session.refresh(service)
    return to_record(service)
