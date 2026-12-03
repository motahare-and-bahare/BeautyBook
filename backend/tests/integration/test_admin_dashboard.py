"""Administrator dashboard: role gate, database-backed stats, and growth buckets.

The numbers must come from the database, not from a constant. The two modules that do not exist
yet (services and support tickets) must report zero instead of inventing data.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import hash_password
from app.modules.administration import service
from app.modules.identity.domain import Role, UserStatus
from app.modules.identity.models import OwnerApplication, User, UserRole
from app.modules.identity.service import create_session_for_user

DASHBOARD_PATH = "/api/v1/admin/dashboard"
PASSWORD = "correct horse battery staple"


def unique_email(label: str) -> str:
    return f"{label}-{uuid.uuid4().hex}@example.com"


def create_user(
    db_session: Session,
    *,
    email: str,
    roles: tuple[Role, ...] = (Role.CUSTOMER,),
    created_at: datetime | None = None,
    status: UserStatus = UserStatus.ACTIVE,
) -> User:
    user = User(
        full_name="Dashboard User",
        email=email,
        password_hash=hash_password(PASSWORD),
        status=status.value,
    )
    if created_at is not None:
        user.created_at = created_at
        user.updated_at = created_at
    db_session.add(user)
    db_session.flush()
    for role in roles:
        db_session.add(UserRole(user_id=user.id, role=role.value))
    db_session.commit()
    return user


def sign_in(api_client: TestClient, db_session: Session, user: User) -> None:
    _, raw_token = create_session_for_user(db_session, user)
    db_session.commit()
    api_client.cookies.set(get_settings().session_cookie_name, raw_token)


def create_admin(api_client: TestClient, db_session: Session) -> User:
    admin = create_user(
        db_session,
        email=unique_email("admin"),
        roles=(Role.ADMIN, Role.CUSTOMER),
    )
    sign_in(api_client, db_session, admin)
    return admin


def test_an_unauthenticated_request_is_401(api_client: TestClient) -> None:
    response = api_client.get(DASHBOARD_PATH)

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHENTICATED"


def test_a_non_admin_is_forbidden(api_client: TestClient, db_session: Session) -> None:
    customer = create_user(db_session, email=unique_email("customer"))
    sign_in(api_client, db_session, customer)

    response = api_client.get(DASHBOARD_PATH)

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "FORBIDDEN"


def test_a_salon_owner_is_forbidden(api_client: TestClient, db_session: Session) -> None:
    owner = create_user(
        db_session,
        email=unique_email("owner"),
        roles=(Role.CUSTOMER, Role.SALON_OWNER),
    )
    sign_in(api_client, db_session, owner)

    response = api_client.get(DASHBOARD_PATH)

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "FORBIDDEN"


def test_the_dashboard_returns_database_values_only(
    api_client: TestClient,
    db_session: Session,
) -> None:
    admin = create_admin(api_client, db_session)
    create_user(
        db_session,
        email=unique_email("owner"),
        roles=(Role.CUSTOMER, Role.SALON_OWNER),
    )
    suspended = create_user(
        db_session,
        email=unique_email("suspended"),
        status=UserStatus.SUSPENDED,
    )
    db_session.add(
        OwnerApplication(
            user_id=suspended.id,
            salon_name="Salon Noor",
            city="Tehran",
            phone="02100000000",
            timezone="Asia/Tehran",
            currency="IRR",
        )
    )
    db_session.commit()

    response = api_client.get(DASHBOARD_PATH)

    assert response.status_code == 200
    body = response.json()
    # The admin, the owner, and the suspended account are three rows; only two are active.
    assert body["stats"] == {
        "active_users": 2,
        "pending_salon_owners": 1,
        "active_services": 0,
        "open_tickets": 0,
    }
    assert [item["role"] for item in body["role_breakdown"]] == [
        "customer",
        "salon_owner",
        "admin",
    ]
    by_role = {item["role"]: item["count"] for item in body["role_breakdown"]}
    assert by_role["customer"] == 3
    assert by_role["salon_owner"] == 1
    assert by_role["admin"] == 1
    assert len(body["user_growth"]) == service.GROWTH_WINDOW_MONTHS
    assert admin.password_hash not in response.text
    assert "password_hash" not in response.text


def test_growth_buckets_count_registrations_per_month(db_session: Session) -> None:
    now = datetime(2026, 12, 3, 12, 0, tzinfo=UTC)
    create_user(db_session, email=unique_email("this-month"), created_at=now)
    create_user(
        db_session,
        email=unique_email("this-month-2"),
        created_at=now - timedelta(days=2),
    )
    create_user(
        db_session,
        email=unique_email("two-months-ago"),
        created_at=now - timedelta(days=61),
    )
    create_user(
        db_session,
        email=unique_email("outside-window"),
        created_at=now - timedelta(days=200),
    )

    dashboard = service.get_dashboard(db_session, now=now)

    months = [point.month for point in dashboard.user_growth]
    assert months == ["2026-07", "2026-08", "2026-09", "2026-10", "2026-11", "2026-12"]
    counts = {point.month: point.count for point in dashboard.user_growth}
    assert counts["2026-12"] == 2
    assert counts["2026-10"] == 1
    assert sum(counts.values()) == 3
    assert dashboard.stats.active_users == 4
    assert dashboard.stats.active_services == 0
    assert dashboard.stats.open_tickets == 0


@pytest.mark.parametrize("role", [Role.CUSTOMER, Role.SALON_OWNER])
def test_role_breakdown_does_not_require_an_admin_role(
    db_session: Session,
    role: Role,
) -> None:
    create_user(db_session, email=unique_email("one"), roles=(role,))

    dashboard = service.get_dashboard(db_session)

    counts = {item.role: item.count for item in dashboard.role_breakdown}
    assert counts[role.value] == 1
