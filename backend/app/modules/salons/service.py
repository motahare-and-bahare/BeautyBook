"""Salon use cases, DTOs, and cross-module public queries.

Other modules call these functions instead of importing the ``Salon`` ORM model directly.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.modules.salons import repository
from app.modules.salons.models import Salon


@dataclass(frozen=True, slots=True)
class SalonRecord:
    id: uuid.UUID
    owner_user_id: uuid.UUID
    slug: str
    name: str
    description: str
    city: str
    address: str
    phone: str
    timezone: str
    is_published: bool
    created_at: datetime


def to_record(salon: Salon) -> SalonRecord:
    return SalonRecord(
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


def list_published(session: Session) -> list[SalonRecord]:
    return [to_record(salon) for salon in repository.list_published(session)]


def resolve_owner_salon(session: Session, owner_user_id: uuid.UUID) -> SalonRecord:
    salon = repository.get_by_owner(session, owner_user_id)
    if salon is None:
        raise AppError(
            "SALON_NOT_FOUND",
            "No salon profile is associated with this owner account.",
            404,
        )
    return to_record(salon)


def get_published_by_slug(session: Session, slug: str) -> SalonRecord | None:
    salon = repository.get_published_by_slug(session, slug)
    return None if salon is None else to_record(salon)


def get_published_for_update(
    session: Session,
    salon_id: uuid.UUID,
) -> SalonRecord | None:
    """Lock a published salon row for the surrounding booking transaction."""

    salon = repository.get_by_id(session, salon_id, for_update=True)
    if salon is None or not salon.is_published:
        return None
    return to_record(salon)


def update_owner_salon(
    session: Session,
    owner_user_id: uuid.UUID,
    *,
    name: str,
    description: str,
    city: str,
    address: str,
    phone: str,
    timezone: str,
    is_published: bool,
) -> SalonRecord:
    salon = repository.get_by_owner(session, owner_user_id)
    if salon is None:
        raise AppError(
            "SALON_NOT_FOUND",
            "No salon profile is associated with this owner account.",
            404,
        )
    salon.name = name
    salon.description = description
    salon.city = city
    salon.address = address
    salon.phone = phone
    salon.timezone = timezone
    salon.is_published = is_published
    session.commit()
    session.refresh(salon)
    return to_record(salon)
