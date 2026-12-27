"""Customer booking, availability, and profile API integration tests (SQLite)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.modules.availability.domain import local_to_utc
from app.modules.bookings.models import Booking
from dashboard_helpers import (
    create_owner,
    create_user,
    csrf_headers,
    future_local_date,
    future_local_datetime,
    iso_z,
    make_booking,
    make_salon,
    make_service,
    make_time_off,
    sign_in,
    week_open,
)


def test_public_salons_list_only_published_salons_and_active_services(
    api_client: TestClient,
    db_session: Session,
) -> None:
    owner = create_owner(db_session)
    other_owner = create_owner(db_session)
    published = make_salon(db_session, owner, name="سالن منتشرشده", slug="published-salon")
    active = make_service(db_session, published, name="خدمت فعال", is_active=True)
    make_service(db_session, published, name="خدمت غیرفعال", is_active=False)
    make_salon(
        db_session,
        other_owner,
        name="سالن پیش‌نویس",
        slug="draft-salon",
        is_published=False,
    )

    response = api_client.get("/api/v1/salons")

    assert response.status_code == 200
    items = response.json()["items"]
    assert [item["slug"] for item in items] == ["published-salon"]
    assert items[0]["id"] == str(published.id)
    assert items[0]["name"] == "سالن منتشرشده"
    assert items[0]["timezone"] == "Asia/Tehran"
    assert [service["id"] for service in items[0]["services"]] == [str(active.id)]
    assert items[0]["services"][0]["price_minor"] == 500_000


def test_availability_returns_future_slots_respecting_hours_buffer_and_time_off(
    api_client: TestClient,
    db_session: Session,
) -> None:
    owner = create_owner(db_session)
    salon = make_salon(
        db_session,
        owner,
        slug="availability-salon",
        working_hours=week_open(start="09:00", end="12:00"),
    )
    service = make_service(
        db_session,
        salon,
        duration_minutes=45,
        buffer_after_minutes=15,
    )
    local_date = future_local_date(days_ahead=10)
    time_off_start = local_to_utc(local_date.year, local_date.month, local_date.day, 10, 0, salon.timezone)
    time_off_end = local_to_utc(local_date.year, local_date.month, local_date.day, 11, 0, salon.timezone)
    assert time_off_start is not None and time_off_end is not None
    make_time_off(db_session, salon, start_at=time_off_start, end_at=time_off_end)

    response = api_client.get(
        f"/api/v1/salons/{salon.slug}/availability",
        params={"service_id": str(service.id), "date": local_date.isoformat()},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["salon_slug"] == salon.slug
    assert body["timezone"] == "Asia/Tehran"
    assert body["date"] == local_date.isoformat()
    assert [slot["local_time"] for slot in body["slots"]] == ["09:00", "11:00"]
    first_start = local_to_utc(local_date.year, local_date.month, local_date.day, 9, 0, salon.timezone)
    assert first_start is not None
    assert datetime.fromisoformat(body["slots"][0]["start_at"].replace("Z", "+00:00")) == first_start
    assert datetime.fromisoformat(
        body["slots"][0]["end_at"].replace("Z", "+00:00")
    ) == first_start + timedelta(minutes=45)


def test_availability_validates_date_salon_and_service(
    api_client: TestClient,
    db_session: Session,
) -> None:
    owner = create_owner(db_session)
    salon = make_salon(db_session, owner, slug="validation-salon")
    active = make_service(db_session, salon, is_active=True)
    inactive = make_service(db_session, salon, is_active=False)
    other_owner = create_owner(db_session)
    draft = make_salon(db_session, other_owner, slug="hidden-salon", is_published=False)

    invalid_date = api_client.get(
        f"/api/v1/salons/{salon.slug}/availability",
        params={"service_id": str(active.id), "date": "28-12-2026"},
    )
    assert invalid_date.status_code == 422
    assert invalid_date.json()["error"]["code"] == "VALIDATION_ERROR"
    assert "date" in invalid_date.json()["error"]["fields"]

    unknown_salon = api_client.get(
        "/api/v1/salons/missing-salon/availability",
        params={"service_id": str(active.id), "date": "2027-01-01"},
    )
    assert unknown_salon.status_code == 404
    assert unknown_salon.json()["error"]["code"] == "SALON_NOT_FOUND"

    hidden_salon = api_client.get(
        f"/api/v1/salons/{draft.slug}/availability",
        params={"service_id": str(active.id), "date": "2027-01-01"},
    )
    assert hidden_salon.status_code == 404
    assert hidden_salon.json()["error"]["code"] == "SALON_NOT_FOUND"

    inactive_service = api_client.get(
        f"/api/v1/salons/{salon.slug}/availability",
        params={"service_id": str(inactive.id), "date": "2027-01-01"},
    )
    assert inactive_service.status_code == 404
    assert inactive_service.json()["error"]["code"] == "SERVICE_NOT_FOUND"


def test_authentication_and_csrf_are_required_for_customer_mutations(
    api_client: TestClient,
    db_session: Session,
) -> None:
    owner = create_owner(db_session)
    salon = make_salon(db_session, owner)
    service = make_service(db_session, salon)
    customer = create_user(db_session, full_name="مشتری تست")

    assert api_client.get("/api/v1/bookings").status_code == 401

    sign_in(api_client, db_session, customer)
    start = future_local_datetime(hour=10, minute=0)

    no_csrf_booking = api_client.post(
        "/api/v1/bookings",
        json={
            "salon_id": str(salon.id),
            "service_id": str(service.id),
            "start_at": iso_z(start),
        },
    )
    assert no_csrf_booking.status_code == 403
    assert no_csrf_booking.json()["error"]["code"] == "CSRF_INVALID"

    no_csrf_profile = api_client.patch("/api/v1/account/profile", json={"full_name": "نام جدید"})
    assert no_csrf_profile.status_code == 403
    assert no_csrf_profile.json()["error"]["code"] == "CSRF_INVALID"


def test_booking_creation_idempotency_overlap_and_snapshot_preservation(
    api_client: TestClient,
    db_session: Session,
) -> None:
    owner = create_owner(db_session)
    salon = make_salon(db_session, owner)
    service = make_service(
        db_session,
        salon,
        name="کوتاهی مو",
        duration_minutes=45,
        buffer_after_minutes=15,
        price_minor=750_000,
    )
    customer = create_user(db_session, full_name="سارا محمدی")
    sign_in(api_client, db_session, customer)

    start = future_local_datetime(days_ahead=12, hour=9, minute=30)
    headers = csrf_headers(api_client)
    payload = {
        "salon_id": str(salon.id),
        "service_id": str(service.id),
        "start_at": iso_z(start),
        "notes": "  یادداشت رزرو  ",
    }
    headers["Idempotency-Key"] = "booking-key-1"

    created = api_client.post("/api/v1/bookings", json=payload, headers=headers)

    assert created.status_code == 201
    body = created.json()
    booking_id = body["id"]
    assert body["salon_id"] == str(salon.id)
    assert body["salon_name"] == salon.name
    assert body["salon_slug"] == salon.slug
    assert body["salon_timezone"] == "Asia/Tehran"
    assert body["service_id"] == str(service.id)
    assert body["service_name"] == "کوتاهی مو"
    assert body["duration_minutes"] == 45
    assert body["buffer_after_minutes"] == 15
    assert body["price_minor"] == 750_000
    assert body["currency"] == "IRT"
    assert body["status"] == "confirmed"
    assert body["notes"] == "یادداشت رزرو"
    assert body["cancellation_reason"] is None
    assert "customer" not in body
    assert datetime.fromisoformat(body["start_at"].replace("Z", "+00:00")) == start
    assert datetime.fromisoformat(body["end_at"].replace("Z", "+00:00")) == start + timedelta(minutes=45)
    assert datetime.fromisoformat(
        body["occupied_end_at"].replace("Z", "+00:00")
    ) == start + timedelta(minutes=60)
    assert len(body["events"]) == 1
    assert body["events"][0]["event_type"] == "created"
    assert body["events"][0]["actor_role"] == "customer"
    assert body["events"][0]["note"] == "رزرو توسط مشتری ثبت شد"

    replay = api_client.post("/api/v1/bookings", json=payload, headers=headers)
    assert replay.status_code == 200
    assert replay.json()["id"] == booking_id
    assert len(replay.json()["events"]) == 1

    reused = api_client.post(
        "/api/v1/bookings",
        json={**payload, "notes": "درخواست متفاوت"},
        headers=headers,
    )
    assert reused.status_code == 409
    assert reused.json()["error"]["code"] == "IDEMPOTENCY_KEY_REUSED"

    overlap_headers = csrf_headers(api_client)
    overlap_headers["Idempotency-Key"] = "booking-key-overlap"
    overlap = api_client.post(
        "/api/v1/bookings",
        json={**payload, "start_at": iso_z(start + timedelta(minutes=30))},
        headers=overlap_headers,
    )
    assert overlap.status_code == 409
    assert overlap.json()["error"]["code"] == "SLOT_UNAVAILABLE"

    adjacent_headers = csrf_headers(api_client)
    adjacent_headers["Idempotency-Key"] = "booking-key-adjacent"
    adjacent = api_client.post(
        "/api/v1/bookings",
        json={**payload, "start_at": iso_z(start + timedelta(minutes=60))},
        headers=adjacent_headers,
    )
    assert adjacent.status_code == 201

    past_headers = csrf_headers(api_client)
    past_headers["Idempotency-Key"] = "booking-key-past"
    past_start = datetime.now(UTC) - timedelta(days=1)
    past = api_client.post(
        "/api/v1/bookings",
        json={**payload, "start_at": iso_z(past_start)},
        headers=past_headers,
    )
    assert past.status_code == 409
    assert past.json()["error"]["code"] == "SLOT_UNAVAILABLE"
    assert "start_at" in past.json()["error"]["fields"]

    # Editing a service later must not rewrite existing booking snapshots.
    service.name = "نام ویرایش‌شده"
    service.price_minor = 999_999
    service.duration_minutes = 60
    db_session.commit()

    listed = api_client.get("/api/v1/bookings", params={"scope": "all"})
    assert listed.status_code == 200
    stored = next(item for item in listed.json()["items"] if item["id"] == booking_id)
    assert stored["service_name"] == "کوتاهی مو"
    assert stored["price_minor"] == 750_000
    assert stored["duration_minutes"] == 45
    assert stored["buffer_after_minutes"] == 15


def test_booking_requires_published_salon_and_active_service(
    api_client: TestClient,
    db_session: Session,
) -> None:
    owner = create_owner(db_session)
    draft = make_salon(db_session, owner, is_published=False)
    draft_service = make_service(db_session, draft)
    other_owner = create_owner(db_session)
    published = make_salon(db_session, other_owner)
    inactive = make_service(db_session, published, is_active=False)
    customer = create_user(db_session)
    sign_in(api_client, db_session, customer)
    start = iso_z(future_local_datetime(hour=10, minute=0))

    headers = csrf_headers(api_client)
    headers["Idempotency-Key"] = "not-published"
    draft_response = api_client.post(
        "/api/v1/bookings",
        json={"salon_id": str(draft.id), "service_id": str(draft_service.id), "start_at": start},
        headers=headers,
    )
    assert draft_response.status_code == 404
    assert draft_response.json()["error"]["code"] == "SALON_NOT_FOUND"

    headers = csrf_headers(api_client)
    headers["Idempotency-Key"] = "inactive-service"
    inactive_response = api_client.post(
        "/api/v1/bookings",
        json={"salon_id": str(published.id), "service_id": str(inactive.id), "start_at": start},
        headers=headers,
    )
    assert inactive_response.status_code == 404
    assert inactive_response.json()["error"]["code"] == "SERVICE_NOT_FOUND"


def test_customer_cancel_is_owner_scoped_and_appends_events(
    api_client: TestClient,
    db_session: Session,
) -> None:
    owner = create_owner(db_session)
    salon = make_salon(db_session, owner)
    service = make_service(db_session, salon)
    customer = create_user(db_session, full_name="مشتری اول")
    other = create_user(db_session, full_name="مشتری دوم")
    booking = make_booking(
        db_session,
        salon,
        service,
        customer,
        start_at=future_local_datetime(hour=10, minute=0),
    )
    sign_in(api_client, db_session, other)

    forbidden = api_client.post(
        f"/api/v1/bookings/{booking.id}/cancel",
        json={"reason": "تلاش غیرمجاز"},
        headers=csrf_headers(api_client),
    )
    assert forbidden.status_code == 403
    assert forbidden.json()["error"]["code"] == "FORBIDDEN"

    other_list = api_client.get("/api/v1/bookings", params={"scope": "all"})
    assert other_list.status_code == 200
    assert other_list.json()["items"] == []

    sign_in(api_client, db_session, customer)
    cancelled = api_client.post(
        f"/api/v1/bookings/{booking.id}/cancel",
        json={"reason": "  سفر  "},
        headers=csrf_headers(api_client),
    )
    assert cancelled.status_code == 200
    body = cancelled.json()
    assert body["status"] == "cancelled_by_customer"
    assert body["cancellation_reason"] == "سفر"
    assert [event["event_type"] for event in body["events"]] == ["created", "cancelled_by_customer"]
    assert body["events"][-1]["note"] == "سفر"

    again = api_client.post(
        f"/api/v1/bookings/{booking.id}/cancel",
        json={},
        headers=csrf_headers(api_client),
    )
    assert again.status_code == 409
    assert again.json()["error"]["code"] == "INVALID_STATE_TRANSITION"

    missing = api_client.post(
        f"/api/v1/bookings/{uuid.uuid4()}/cancel",
        json={},
        headers=csrf_headers(api_client),
    )
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "BOOKING_NOT_FOUND"


def test_customer_reschedule_checks_conflicts_ownership_and_excludes_self(
    api_client: TestClient,
    db_session: Session,
) -> None:
    owner = create_owner(db_session)
    salon = make_salon(db_session, owner)
    service = make_service(db_session, salon, duration_minutes=45, buffer_after_minutes=15)
    customer = create_user(db_session, full_name="مشتری اول")
    other = create_user(db_session, full_name="مشتری دوم")
    start = future_local_datetime(days_ahead=14, hour=9, minute=30)
    first = make_booking(db_session, salon, service, customer, start_at=start)
    make_booking(db_session, salon, service, other, start_at=start + timedelta(minutes=90))

    sign_in(api_client, db_session, customer)

    conflict = api_client.post(
        f"/api/v1/bookings/{first.id}/reschedule",
        json={"start_at": iso_z(start + timedelta(minutes=90))},
        headers=csrf_headers(api_client),
    )
    assert conflict.status_code == 409
    assert conflict.json()["error"]["code"] == "SLOT_UNAVAILABLE"

    # 10:00 local touches the other booking that starts at 11:00 local (occupied end 11:00).
    moved = api_client.post(
        f"/api/v1/bookings/{first.id}/reschedule",
        json={"start_at": iso_z(start + timedelta(minutes=30))},
        headers=csrf_headers(api_client),
    )
    assert moved.status_code == 200
    moved_body = moved.json()
    assert datetime.fromisoformat(moved_body["start_at"].replace("Z", "+00:00")) == start + timedelta(
        minutes=30
    )
    assert datetime.fromisoformat(moved_body["occupied_end_at"].replace("Z", "+00:00")) == (
        start + timedelta(minutes=90)
    )
    assert [event["event_type"] for event in moved_body["events"]] == ["created", "rescheduled"]

    # Moving back into the booking's own previous interval is allowed because self is excluded.
    back = api_client.post(
        f"/api/v1/bookings/{first.id}/reschedule",
        json={"start_at": iso_z(start)},
        headers=csrf_headers(api_client),
    )
    assert back.status_code == 200

    invalid = api_client.post(
        f"/api/v1/bookings/{first.id}/reschedule",
        json={"start_at": "not-a-date"},
        headers=csrf_headers(api_client),
    )
    assert invalid.status_code == 409
    assert invalid.json()["error"]["code"] == "SLOT_UNAVAILABLE"

    sign_in(api_client, db_session, other)
    forbidden = api_client.post(
        f"/api/v1/bookings/{first.id}/reschedule",
        json={"start_at": iso_z(start + timedelta(minutes=180))},
        headers=csrf_headers(api_client),
    )
    assert forbidden.status_code == 403
    assert forbidden.json()["error"]["code"] == "FORBIDDEN"


def test_customer_booking_list_stats_scopes_and_profile_update(
    api_client: TestClient,
    db_session: Session,
) -> None:
    owner = create_owner(db_session)
    salon = make_salon(db_session, owner)
    service = make_service(db_session, salon, price_minor=500_000)
    customer = create_user(db_session, full_name="نام قدیمی")
    sign_in(api_client, db_session, customer)

    future = future_local_datetime(days_ahead=11, hour=9, minute=0)
    headers = csrf_headers(api_client)
    headers["Idempotency-Key"] = "stats-upcoming"
    upcoming = api_client.post(
        "/api/v1/bookings",
        json={"salon_id": str(salon.id), "service_id": str(service.id), "start_at": iso_z(future)},
        headers=headers,
    )
    assert upcoming.status_code == 201
    upcoming_id = upcoming.json()["id"]

    headers = csrf_headers(api_client)
    headers["Idempotency-Key"] = "stats-cancelled"
    cancelled = api_client.post(
        "/api/v1/bookings",
        json={
            "salon_id": str(salon.id),
            "service_id": str(service.id),
            "start_at": iso_z(future + timedelta(hours=2)),
        },
        headers=headers,
    )
    assert cancelled.status_code == 201
    cancelled_id = cancelled.json()["id"]
    assert (
        api_client.post(
            f"/api/v1/bookings/{cancelled_id}/cancel",
            json={},
            headers=csrf_headers(api_client),
        ).status_code
        == 200
    )

    past_start = datetime.now(UTC) - timedelta(days=5)
    make_booking(db_session, salon, service, customer, start_at=past_start, status="completed")
    make_booking(db_session, salon, service, customer, start_at=past_start - timedelta(days=1), status="no_show")

    all_response = api_client.get("/api/v1/bookings", params={"scope": "all"})
    assert all_response.status_code == 200
    all_body = all_response.json()
    assert all_body["stats"] == {
        "upcoming_count": 1,
        "completed_count": 1,
        "cancelled_count": 1,
        "total_spent_minor": 500_000,
    }
    assert len(all_body["items"]) == 4
    starts = [
        datetime.fromisoformat(item["start_at"].replace("Z", "+00:00"))
        for item in all_body["items"]
    ]
    assert starts == sorted(starts, reverse=True)

    upcoming_items = api_client.get("/api/v1/bookings", params={"scope": "upcoming"}).json()["items"]
    assert [item["id"] for item in upcoming_items] == [upcoming_id]

    past_items = api_client.get("/api/v1/bookings", params={"scope": "past"}).json()["items"]
    assert {item["status"] for item in past_items} == {"completed", "no_show"}
    assert len(past_items) == 2

    cancelled_items = api_client.get("/api/v1/bookings", params={"scope": "cancelled"}).json()["items"]
    assert [item["id"] for item in cancelled_items] == [cancelled_id]

    profile = api_client.patch(
        "/api/v1/account/profile",
        json={"full_name": "  سارا محمدی  ", "phone": " 0912-999-8877 "},
        headers=csrf_headers(api_client),
    )
    assert profile.status_code == 200
    profile_body = profile.json()
    assert profile_body["full_name"] == "سارا محمدی"
    assert profile_body["phone"] == "0912-999-8877"
    assert profile_body["roles"] == ["customer"]
    assert "password_hash" not in profile_body

    cleared = api_client.patch(
        "/api/v1/account/profile",
        json={"phone": ""},
        headers=csrf_headers(api_client),
    )
    assert cleared.status_code == 200
    assert cleared.json()["phone"] is None

    invalid_phone = api_client.patch(
        "/api/v1/account/profile",
        json={"phone": "abc"},
        headers=csrf_headers(api_client),
    )
    assert invalid_phone.status_code == 422
    assert invalid_phone.json()["error"]["code"] == "VALIDATION_ERROR"
    assert "phone" in invalid_phone.json()["error"]["fields"]

    extra_field = api_client.patch(
        "/api/v1/account/profile",
        json={"email": "new@example.com"},
        headers=csrf_headers(api_client),
    )
    assert extra_field.status_code == 422

    invalid_name = api_client.patch(
        "/api/v1/account/profile",
        json={"full_name": "A"},
        headers=csrf_headers(api_client),
    )
    assert invalid_name.status_code == 422
    assert "full_name" in invalid_name.json()["error"]["fields"]

    stored = db_session.get(Booking, uuid.UUID(upcoming_id))
    assert stored is not None and stored.status == "confirmed"
