"""Persistence queries for salon services."""

from __future__ import annotations

import uuid
from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.services.models import Service


def list_by_salons(
    session: Session,
    salon_ids: Sequence[uuid.UUID],
    *,
    active_only: bool = False,
) -> list[Service]:
    if not salon_ids:
        return []
    statement = select(Service).where(Service.salon_id.in_(salon_ids))
    if active_only:
        statement = statement.where(Service.is_active.is_(True))
    statement = statement.order_by(Service.created_at, Service.id)
    return list(session.scalars(statement))


def get_by_id(session: Session, service_id: uuid.UUID) -> Service | None:
    return session.get(Service, service_id)
