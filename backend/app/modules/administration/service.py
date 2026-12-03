"""Administration use cases.

The administrator user list is a read-only projection: it returns accounts with their roles and
never exposes password hashes, session tokens, or owner-application details. Authorization is
enforced by the router's role dependency; this use case only applies the pagination rules.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.modules.administration import repository
from app.modules.administration.domain import (
    DEFAULT_PAGE_LIMIT,
    decode_cursor,
    encode_cursor,
    ensure_limit_is_supported,
)
from app.modules.identity.domain import OwnerApplicationStatus, Role, UserStatus
from app.modules.identity.models import User

logger = logging.getLogger(__name__)

# The growth chart always shows a fixed window, so a month with no signups still appears as a zero
# point instead of collapsing the line.
GROWTH_WINDOW_MONTHS = 6


@dataclass(frozen=True, slots=True)
class AdminUser:
    """One account with the roles read from the database."""

    user: User
    roles: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class AdminUserPage:
    """One page of accounts and the cursor that continues the list."""

    items: tuple[AdminUser, ...]
    next_cursor: str | None


def list_users(
    session: Session,
    *,
    limit: int = DEFAULT_PAGE_LIMIT,
    cursor: str | None = None,
) -> AdminUserPage:
    """Return one page of accounts, newest first.

    One extra row is fetched to learn whether another page exists without a second count query.
    The cursor is only issued when there really is more data, so a client can rely on
    ``next_cursor is None`` meaning "the end".
    """

    ensure_limit_is_supported(limit)
    after = decode_cursor(cursor) if cursor else None

    users = repository.list_users_page(session, limit=limit + 1, after=after)
    has_more = len(users) > limit
    visible = users[:limit]

    roles_by_user = repository.roles_for_users(session, [user.id for user in visible])
    items = tuple(
        AdminUser(user=user, roles=tuple(roles_by_user.get(user.id, []))) for user in visible
    )

    next_cursor = None
    if has_more and visible:
        last = visible[-1]
        next_cursor = encode_cursor(last.created_at, last.id)

    logger.info("admin_user_list_viewed count=%s has_more=%s", len(items), has_more)
    return AdminUserPage(items=items, next_cursor=next_cursor)


@dataclass(frozen=True, slots=True)
class DashboardStats:
    """The four headline numbers, read from the database in this request."""

    active_users: int
    pending_salon_owners: int
    active_services: int
    open_tickets: int


@dataclass(frozen=True, slots=True)
class MonthlyRegistration:
    """Registrations in one UTC calendar month, labelled ``YYYY-MM``."""

    month: str
    count: int


@dataclass(frozen=True, slots=True)
class RoleBreakdown:
    """The number of accounts holding one role."""

    role: str
    count: int


@dataclass(frozen=True, slots=True)
class AdminDashboard:
    """The dashboard payload: headline stats, growth points, and role shares."""

    stats: DashboardStats
    user_growth: tuple[MonthlyRegistration, ...]
    role_breakdown: tuple[RoleBreakdown, ...]


def _month_start(moment: datetime) -> datetime:
    """Return the first instant of the UTC calendar month that contains ``moment``."""

    utc_moment = moment if moment.tzinfo is not None else moment.replace(tzinfo=UTC)
    utc_moment = utc_moment.astimezone(UTC)
    return utc_moment.replace(day=1, hour=0, minute=0, second=0, microsecond=0)


def _recent_months(now: datetime, window: int) -> list[datetime]:
    """Return the starts of the last ``window`` UTC months, oldest first, ending this month."""

    current = _month_start(now)
    starts: list[datetime] = []
    for offset in range(window - 1, -1, -1):
        year = current.year
        month = current.month - offset
        while month <= 0:
            month += 12
            year -= 1
        starts.append(current.replace(year=year, month=month))
    return starts


def get_dashboard(session: Session, *, now: datetime | None = None) -> AdminDashboard:
    """Build the administrator dashboard from the database.

    Two of the cards are zero on purpose. The services module (F-005) and support tickets are not
    implemented yet, so there is no table to count. Reporting a fabricated number would be worse
    than reporting zero, and the UI labels both cards as not yet available.

    The growth series buckets creation instants in Python over a bounded six-month window. That
    keeps the query identical on PostgreSQL and SQLite; it also never scans the whole ``users``
    table, because the repository filters on ``created_at >= window start``.
    """

    moment = now or datetime.now(UTC)
    months = _recent_months(moment, GROWTH_WINDOW_MONTHS)

    growth_counts = {month: 0 for month in months}
    for created_at in repository.registration_instants_since(session, months[0]):
        bucket = _month_start(created_at)
        if bucket in growth_counts:
            growth_counts[bucket] += 1

    per_role = repository.count_users_per_role(session)

    dashboard = AdminDashboard(
        stats=DashboardStats(
            active_users=repository.count_users_by_status(session, UserStatus.ACTIVE.value),
            pending_salon_owners=repository.count_owner_applications_by_status(
                session, OwnerApplicationStatus.PENDING.value
            ),
            active_services=0,
            open_tickets=0,
        ),
        user_growth=tuple(
            MonthlyRegistration(month=month.strftime("%Y-%m"), count=growth_counts[month])
            for month in months
        ),
        role_breakdown=tuple(
            RoleBreakdown(role=role.value, count=per_role.get(role.value, 0)) for role in Role
        ),
    )

    logger.info(
        "admin_dashboard_viewed active_users=%s pending_owners=%s",
        dashboard.stats.active_users,
        dashboard.stats.pending_salon_owners,
    )
    return dashboard
