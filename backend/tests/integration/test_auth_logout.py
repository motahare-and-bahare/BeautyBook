"""Logout: revoke the current session and clear the browser cookies.

F-001 Step 9. The endpoint is strict about authentication and CSRF, but the frontend may still
clear its local state when the session has already expired. Revoking one session must never
affect the same user's other sessions.
"""

from __future__ import annotations

import uuid

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import hash_password, hash_session_token
from app.modules.identity.domain import Role
from app.modules.identity.models import AuthSession, User, UserRole
from app.modules.identity.service import create_session_for_user

CSRF_PATH = "/api/v1/auth/csrf"
LOGOUT_PATH = "/api/v1/auth/logout"
ME_PATH = "/api/v1/auth/me"
PASSWORD = "correct horse battery staple"


def unique_email() -> str:
    return f"logout-{uuid.uuid4().hex}@example.com"


def csrf_headers(client: TestClient) -> dict[str, str]:
    response = client.get(CSRF_PATH)
    assert response.status_code == 200
    return {get_settings().csrf_header_name: response.json()["csrf_token"]}


def create_user(db_session: Session) -> User:
    user = User(
        full_name="Logout User",
        email=unique_email(),
        password_hash=hash_password(PASSWORD),
        status="active",
    )
    db_session.add(user)
    db_session.flush()
    db_session.add(UserRole(user_id=user.id, role=Role.CUSTOMER.value))
    db_session.commit()
    return user


def sign_in(api_client: TestClient, db_session: Session, user: User) -> str:
    auth_session, raw_token = create_session_for_user(db_session, user)
    db_session.commit()
    # Mirror a host-only browser cookie so the client jar matches the cookie the server deletes.
    api_client.cookies.set(get_settings().session_cookie_name, raw_token, domain="testserver.local")
    return raw_token


def test_logout_revokes_the_current_session_and_clears_the_cookie(
    api_client: TestClient,
    db_session: Session,
) -> None:
    user = create_user(db_session)
    raw_token = sign_in(api_client, db_session, user)

    response = api_client.post(LOGOUT_PATH, headers=csrf_headers(api_client))

    assert response.status_code == 204
    assert response.content == b""
    # The browser must drop the HttpOnly session cookie.
    assert get_settings().session_cookie_name not in api_client.cookies, response.headers.get_list(
        "set-cookie"
    )

    db_session.expire_all()
    stored = db_session.scalar(
        select(AuthSession).where(AuthSession.token_hash == hash_session_token(raw_token))
    )
    assert stored is not None
    assert stored.revoked_at is not None

    # The old cookie no longer authenticates anything.
    api_client.cookies.set(get_settings().session_cookie_name, raw_token, domain="testserver.local")
    me = api_client.get(ME_PATH)
    assert me.status_code == 401
    assert me.json()["error"]["code"] == "UNAUTHENTICATED"


def test_logout_requires_a_valid_csrf_token(
    api_client: TestClient,
    db_session: Session,
) -> None:
    user = create_user(db_session)
    sign_in(api_client, db_session, user)

    response = api_client.post(LOGOUT_PATH)

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "CSRF_INVALID"
    # A rejected CSRF check must not revoke the session.
    assert api_client.get(ME_PATH).status_code == 200


def test_logout_without_a_session_returns_401(api_client: TestClient) -> None:
    response = api_client.post(LOGOUT_PATH, headers=csrf_headers(api_client))

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHENTICATED"


def test_a_second_logout_is_rejected_once_the_session_is_gone(
    api_client: TestClient,
    db_session: Session,
) -> None:
    user = create_user(db_session)
    sign_in(api_client, db_session, user)

    first = api_client.post(LOGOUT_PATH, headers=csrf_headers(api_client))
    second = api_client.post(LOGOUT_PATH, headers=csrf_headers(api_client))

    assert first.status_code == 204
    assert second.status_code == 401


def test_logout_keeps_the_users_other_sessions_valid(
    api_client: TestClient,
    db_session: Session,
) -> None:
    user = create_user(db_session)
    raw_token = sign_in(api_client, db_session, user)
    _, other_token = create_session_for_user(db_session, user)
    db_session.commit()

    response = api_client.post(LOGOUT_PATH, headers=csrf_headers(api_client))
    assert response.status_code == 204

    api_client.cookies.set(
        get_settings().session_cookie_name, other_token, domain="testserver.local"
    )
    assert api_client.get(ME_PATH).status_code == 200

    db_session.expire_all()
    first = db_session.scalar(
        select(AuthSession).where(AuthSession.token_hash == hash_session_token(raw_token))
    )
    second = db_session.scalar(
        select(AuthSession).where(AuthSession.token_hash == hash_session_token(other_token))
    )
    assert first is not None and first.revoked_at is not None
    assert second is not None and second.revoked_at is None


def test_logout_rotates_the_readable_csrf_token(
    api_client: TestClient,
    db_session: Session,
) -> None:
    user = create_user(db_session)
    sign_in(api_client, db_session, user)
    headers = csrf_headers(api_client)
    original = headers[get_settings().csrf_header_name]

    response = api_client.post(LOGOUT_PATH, headers=headers)

    assert response.status_code == 204
    rotated = response.cookies.get(get_settings().csrf_cookie_name)
    assert rotated
    assert rotated != original
