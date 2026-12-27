"""Persistence queries for salons. No business decisions live here."""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.salons.models import Salon


def list_published(session: Session) -> list[Salon]:
    statement = (
        select(Salon)
        .where(Salon.is_published.is_(True))
        .order_by(Salon.created_at, Salon.id)
    )
    return list(session.scalars(statement))


def get_published_by_slug(session: Session, slug: str) -> Salon | None:
    return session.scalar(
        select(Salon).where(Salon.slug == slug, Salon.is_published.is_(True))
    )


def get_by_id(
    session: Session,
    salon_id: uuid.UUID,
    *,
    for_update: bool = False,
) -> Salon | None:
    statement = select(Salon).where(Salon.id == salon_id)
    if for_update:
        statement = statement.with_for_update()
    return session.scalar(statement)


def get_by_owner(session: Session, owner_user_id: uuid.UUID) -> Salon | None:
    return session.scalar(select(Salon).where(Salon.owner_user_id == owner_user_id))
