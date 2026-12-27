"""Salon owner dashboard API integration tests (SQLite)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.modules.availability.domain import local_to_utc
from app.modules.availability.models import TimeOff, WorkingHour
from app.modules.identity.domain import Role
from dashboard_helpers import (
    create_owner,
    create_user,
    csrf_headers,
    future_local_datetime,
    iso_z,
    make_booking,
    make_salon,
    make_service,
    make_time_off,
    sign_in,
    week_open,
)


def _parse_instant(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    assert parsed.tzinfo is not None
    return parsed.astimezone(UTC)


def test_owner_endpoints_require_session_and_salon_owner_role(
    api_client: TestClient,
    db_session: Session,
) -> None:
    assert api_client.get("/api/v1/owner/dashboard").status_code == 401

    customer = create_user(db_session)
    sign_in(api_client, db_session, customer)
    forbidden = api_client.get("/api/v1/owner/dashboard")
    assert forbidden.status_code == 403
    assert forbidden.json()["error"]["code"] == "FORBIDDEN"

    admin = create_user(db_session, roles=(Role.ADMIN,))
    sign_in(api_client, db_session, admin)
    assert api_client.get("/api/v1/owner/salon").status_code == 403

    owner_without_salon = create_owner(db_session)
    sign_in(api_client, db_session, owner_without_salon)
    missing = api_client.get("/api/v1/owner/dashboard")
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "SALON_NOT_FOUND"

    no_csrf = api_client.put(
        "/api/v1/owner/salon",
        json={
            "name": "سالن",
            "description": "",
            "city": "تهران",
            "address": "خیابان آزادی ۱۲",
            "phone": "02188694410",
            "timezone": "Asia/Tehran",
            "is_published": True,
        },
    )
    assert no_csrf.status_code == 403
    assert no_csrf.json()["error"]["code"] == "CSRF_INVALID"


def test_owner_dashboard_stats_and_salon_isolation(
    api_client: TestClient,
    db_session: Session,
) -> None:
    owner_a = create_owner(db_session, full_name="صاحب الف")
    owner_b = create_owner(db_session, full_name="صاحب ب")
    salon_a = make_salon(db_session, owner_a, name="سالن الف", slug="owner-a-salon")
    salon_b = make_salon(db_session, owner_b, name="سالن ب", slug="owner-b-salon")
    service_active = make_service(db_session, salon_a, name="فعال ۱", price_minor=100_000)
    make_service(db_session, salon_a, name="فعال ۲", price_minor=100_000)
    make_service(db_session, salon_a, name="غیرفعال", is_active=False)
    service_b = make_service(db_session, salon_b, name="خدمت ب")

    customer = create_user(db_session, full_name="مشتری اصلی", phone="09121112233")
    tz = ZoneInfo(salon_a.timezone)
    today = datetime.now(tz).date()
    # Use local midnight for today's rows so they are always in the past regardless of test time.
    today_start = local_to_utc(today.year, today.month, today.day, 0, 0, salon_a.timezone)
    assert today_start
    tomorrow = today + timedelta(days=1)
    tomorrow_10 = local_to_utc(tomorrow.year, tomorrow.month, tomorrow.day, 10, 0, salon_a.timezone)
    tomorrow_12 = local_to_utc(tomorrow.year, tomorrow.month, tomorrow.day, 12, 0, salon_a.timezone)
    assert tomorrow_10 and tomorrow_12

    today_confirmed = make_booking(
        db_session,
        salon_a,
        service_active,
        customer,
        start_at=today_start,
        price_minor=100_000,
    )
    today_completed = make_booking(
        db_session,
        salon_a,
        service_active,
        customer,
        start_at=today_start,
        status="completed",
        price_minor=200_000,
    )
    tomorrow_confirmed = make_booking(
        db_session,
        salon_a,
        service_active,
        customer,
        start_at=tomorrow_10,
        price_minor=300_000,
    )
    make_booking(
        db_session,
        salon_a,
        service_active,
        customer,
        start_at=tomorrow_12,
        status="cancelled_by_customer",
    )
    make_booking(
        db_session,
        salon_a,
        service_active,
        customer,
        start_at=tomorrow_12,
        status="cancelled_by_owner",
    )
    make_booking(
        db_session,
        salon_a,
        service_active,
        customer,
        start_at=today_start,
        status="no_show",
    )
    # Another owner's booking must never be counted.
    make_booking(
        db_session,
        salon_b,
        service_b,
        customer,
        start_at=tomorrow_10,
        price_minor=9_999_999,
    )

    sign_in(api_client, db_session, owner_a)
    response = api_client.get("/api/v1/owner/dashboard")

    assert response.status_code == 200
    body = response.json()
    assert body["salon"]["id"] == str(salon_a.id)
    assert body["salon"]["slug"] == "owner-a-salon"
    assert body["salon"]["owner_user_id"] == str(owner_a.id)
    assert body["stats"] == {
        "today_bookings": 2,
        "upcoming_bookings": 1,
        "active_services": 2,
        "monthly_revenue_minor": 600_000,
    }
    assert body["status_breakdown"] == [
        {"status": "confirmed", "count": 2},
        {"status": "completed", "count": 1},
        {"status": "cancelled_by_customer", "count": 1},
        {"status": "cancelled_by_owner", "count": 1},
        {"status": "no_show", "count": 1},
    ]

    list_a = api_client.get("/api/v1/owner/bookings", params={"status": "all"})
    assert list_a.status_code == 200
    items_a = list_a.json()["items"]
    assert len(items_a) == 6
    assert {item["salon_id"] for item in items_a} == {str(salon_a.id)}
    assert all(item["customer"]["id"] == str(customer.id) for item in items_a)
    assert all(item["customer"]["full_name"] == "مشتری اصلی" for item in items_a)
    assert all(item["customer"]["phone"] == "09121112233" for item in items_a)
    starts = [_parse_instant(item["start_at"]) for item in items_a]
    assert starts == sorted(starts, reverse=True)

    filtered = api_client.get("/api/v1/owner/bookings", params={"status": "completed"})
    assert [item["id"] for item in filtered.json()["items"]] == [str(today_completed.id)]

    unknown_filter = api_client.get("/api/v1/owner/bookings", params={"status": "bogus"})
    assert unknown_filter.status_code == 200
    assert unknown_filter.json()["items"] == []

    sign_in(api_client, db_session, owner_b)
    dashboard_b = api_client.get("/api/v1/owner/dashboard").json()
    assert dashboard_b["salon"]["id"] == str(salon_b.id)
    assert dashboard_b["stats"]["active_services"] == 1
    assert len(dashboard_b["status_breakdown"]) == 5
    list_b = api_client.get("/api/v1/owner/bookings").json()["items"]
    assert len(list_b) == 1
    assert list_b[0]["salon_id"] == str(salon_b.id)
    assert list_b[0]["customer"]["id"] == str(customer.id)

    # Ensure booking IDs were actually used (avoid accidental unused variable warning).
    assert str(today_confirmed.id) in {item["id"] for item in items_a}
    assert str(tomorrow_confirmed.id) in {item["id"] for item in items_a}


def test_owner_booking_status_transitions_and_cross_owner_protection(
    api_client: TestClient,
    db_session: Session,
) -> None:
    owner = create_owner(db_session)
    other_owner = create_owner(db_session)
    salon = make_salon(db_session, owner)
    other_salon = make_salon(db_session, other_owner)
    service = make_service(db_session, salon)
    other_service = make_service(db_session, other_salon)
    customer = create_user(db_session, full_name="مریم احمدی", phone="09350001122")
    start = future_local_datetime(days_ahead=8, hour=10, minute=0)
    to_complete = make_booking(db_session, salon, service, customer, start_at=start)
    to_cancel = make_booking(
        db_session, salon, service, customer, start_at=start + timedelta(hours=2)
    )
    to_cancel_plain = make_booking(
        db_session, salon, service, customer, start_at=start + timedelta(hours=4)
    )
    to_no_show = make_booking(
        db_session, salon, service, customer, start_at=start + timedelta(hours=6)
    )
    other_booking = make_booking(
        db_session, other_salon, other_service, customer, start_at=start
    )

    sign_in(api_client, db_session, owner)
    completed = api_client.post(
        f"/api/v1/owner/bookings/{to_complete.id}/status",
        json={"status": "completed"},
        headers=csrf_headers(api_client),
    )
    assert completed.status_code == 200
    completed_body = completed.json()
    assert completed_body["status"] == "completed"
    assert completed_body["cancellation_reason"] is None
    assert completed_body["customer"] == {
        "id": str(customer.id),
        "full_name": "مریم احمدی",
        "phone": "09350001122",
    }
    assert completed_body["events"][-1]["event_type"] == "completed"
    assert completed_body["events"][-1]["actor_role"] == "salon_owner"
    assert completed_body["events"][-1]["note"] == "تغییر وضعیت توسط سالن‌دار به completed"

    repeat = api_client.post(
        f"/api/v1/owner/bookings/{to_complete.id}/status",
        json={"status": "no_show"},
        headers=csrf_headers(api_client),
    )
    assert repeat.status_code == 409
    assert repeat.json()["error"]["code"] == "INVALID_STATE_TRANSITION"

    invalid = api_client.post(
        f"/api/v1/owner/bookings/{to_no_show.id}/status",
        json={"status": "confirmed"},
        headers=csrf_headers(api_client),
    )
    assert invalid.status_code == 422
    assert invalid.json()["error"]["code"] == "VALIDATION_ERROR"
    assert "status" in invalid.json()["error"]["fields"]

    cancelled = api_client.post(
        f"/api/v1/owner/bookings/{to_cancel.id}/status",
        json={"status": "cancelled_by_owner", "reason": "  تعطیلی سالن  "},
        headers=csrf_headers(api_client),
    )
    assert cancelled.status_code == 200
    cancelled_body = cancelled.json()
    assert cancelled_body["status"] == "cancelled_by_owner"
    assert cancelled_body["cancellation_reason"] == "تعطیلی سالن"
    assert cancelled_body["events"][-1]["note"] == "تعطیلی سالن"

    cancelled_plain = api_client.post(
        f"/api/v1/owner/bookings/{to_cancel_plain.id}/status",
        json={"status": "cancelled_by_owner"},
        headers=csrf_headers(api_client),
    )
    assert cancelled_plain.status_code == 200
    assert cancelled_plain.json()["events"][-1]["note"] == (
        "تغییر وضعیت توسط سالن‌دار به cancelled_by_owner"
    )

    no_show = api_client.post(
        f"/api/v1/owner/bookings/{to_no_show.id}/status",
        json={"status": "no_show"},
        headers=csrf_headers(api_client),
    )
    assert no_show.status_code == 200
    assert no_show.json()["status"] == "no_show"

    other = api_client.post(
        f"/api/v1/owner/bookings/{other_booking.id}/status",
        json={"status": "completed"},
        headers=csrf_headers(api_client),
    )
    assert other.status_code == 403
    assert other.json()["error"]["code"] == "FORBIDDEN"

    missing = api_client.post(
        f"/api/v1/owner/bookings/{uuid.uuid4()}/status",
        json={"status": "completed"},
        headers=csrf_headers(api_client),
    )
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "BOOKING_NOT_FOUND"

    no_csrf = api_client.post(
        f"/api/v1/owner/bookings/{other_booking.id}/status",
        json={"status": "completed"},
    )
    assert no_csrf.status_code == 403
    assert no_csrf.json()["error"]["code"] == "CSRF_INVALID"


def test_owner_salon_update_validation_and_publication_visibility(
    api_client: TestClient,
    db_session: Session,
) -> None:
    owner = create_owner(db_session)
    salon = make_salon(db_session, owner, name="نام اولیه", slug="salon-update-test")
    sign_in(api_client, db_session, owner)

    loaded = api_client.get("/api/v1/owner/salon")
    assert loaded.status_code == 200
    assert loaded.json()["id"] == str(salon.id)
    assert loaded.json()["slug"] == "salon-update-test"
    assert loaded.json()["is_published"] is True

    valid_payload = {
        "name": "  نام جدید سالن  ",
        "description": "  توضیح تازه  ",
        "city": "  اصفهان ",
        "address": "  خیابان چهارباغ عباسی ۱۰  ",
        "phone": " 0913-123-4567 ",
        "timezone": "Europe/Berlin",
        "is_published": False,
    }
    updated = api_client.put(
        "/api/v1/owner/salon",
        json=valid_payload,
        headers=csrf_headers(api_client),
    )
    assert updated.status_code == 200
    body = updated.json()
    assert body["name"] == "نام جدید سالن"
    assert body["description"] == "توضیح تازه"
    assert body["city"] == "اصفهان"
    assert body["address"] == "خیابان چهارباغ عباسی ۱۰"
    assert body["phone"] == "0913-123-4567"
    assert body["timezone"] == "Europe/Berlin"
    assert body["is_published"] is False

    db_session.expire_all()
    stored = db_session.get(type(salon), salon.id)
    assert stored is not None
    assert stored.name == "نام جدید سالن"
    assert stored.is_published is False

    public_list = api_client.get("/api/v1/salons")
    assert "salon-update-test" not in {item["slug"] for item in public_list.json()["items"]}

    invalid = api_client.put(
        "/api/v1/owner/salon",
        json={
            "name": "x",
            "description": "x" * 501,
            "city": "a",
            "address": "1234",
            "phone": "abc",
            "timezone": "Mars/Phobos",
            "is_published": "yes",
        },
        headers=csrf_headers(api_client),
    )
    assert invalid.status_code == 422
    error = invalid.json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    assert {"name", "description", "city", "address", "phone", "timezone", "is_published"} <= set(
        error["fields"]
    )

    extra = api_client.put(
        "/api/v1/owner/salon",
        json={**valid_payload, "owner_user_id": str(owner.id)},
        headers=csrf_headers(api_client),
    )
    assert extra.status_code == 422


def test_owner_services_crud_validation_isolation_and_booking_snapshot(
    api_client: TestClient,
    db_session: Session,
) -> None:
    owner = create_owner(db_session)
    other_owner = create_owner(db_session)
    salon = make_salon(db_session, owner)
    other_salon = make_salon(db_session, other_owner)
    service = make_service(
        db_session,
        salon,
        name="خدمت اصلی",
        description="توضیح اولیه",
        duration_minutes=45,
        buffer_after_minutes=10,
        price_minor=500_000,
    )
    inactive = make_service(db_session, salon, name="خدمت خاموش", is_active=False)
    other_service = make_service(db_session, other_salon, name="خدمت سالن دیگر")
    customer = create_user(db_session)
    booking = make_booking(
        db_session,
        salon,
        service,
        customer,
        start_at=future_local_datetime(days_ahead=9, hour=10, minute=0),
    )

    sign_in(api_client, db_session, owner)

    listed = api_client.get("/api/v1/owner/services")
    assert listed.status_code == 200
    ids = {item["id"] for item in listed.json()["items"]}
    assert ids == {str(service.id), str(inactive.id)}
    assert all(item["salon_id"] == str(salon.id) for item in listed.json()["items"])

    created = api_client.post(
        "/api/v1/owner/services",
        json={
            "name": "  پاکسازی پوست  ",
            "duration_minutes": 60,
            "price_minor": 1_200_000,
        },
        headers=csrf_headers(api_client),
    )
    assert created.status_code == 201
    created_body = created.json()
    assert created_body["name"] == "پاکسازی پوست"
    assert created_body["description"] == ""
    assert created_body["duration_minutes"] == 60
    assert created_body["buffer_after_minutes"] == 0
    assert created_body["price_minor"] == 1_200_000
    assert created_body["currency"] == "IRT"
    assert created_body["is_active"] is True
    assert created_body["salon_id"] == str(salon.id)

    invalid = api_client.post(
        "/api/v1/owner/services",
        json={
            "name": "x",
            "description": "x" * 301,
            "duration_minutes": 4,
            "buffer_after_minutes": 121,
            "price_minor": -1,
        },
        headers=csrf_headers(api_client),
    )
    assert invalid.status_code == 422
    assert invalid.json()["error"]["code"] == "VALIDATION_ERROR"
    assert {
        "name",
        "description",
        "duration_minutes",
        "buffer_after_minutes",
        "price_minor",
    } <= set(invalid.json()["error"]["fields"])

    fractional = api_client.post(
        "/api/v1/owner/services",
        json={
            "name": "خدمت اعشاری",
            "description": "",
            "duration_minutes": 10.5,
            "buffer_after_minutes": 0,
            "price_minor": 1000,
            "is_active": True,
        },
        headers=csrf_headers(api_client),
    )
    assert fractional.status_code == 422
    assert "duration_minutes" in fractional.json()["error"]["fields"]

    extra = api_client.post(
        "/api/v1/owner/services",
        json={
            "name": "خدمت اضافه",
            "description": "",
            "duration_minutes": 30,
            "buffer_after_minutes": 0,
            "price_minor": 1000,
            "is_active": True,
            "salon_id": str(other_salon.id),
        },
        headers=csrf_headers(api_client),
    )
    assert extra.status_code == 422

    updated = api_client.patch(
        f"/api/v1/owner/services/{service.id}",
        json={
            "name": "  خدمت ویرایش‌شده  ",
            "description": "  توضیح ویرایش  ",
            "duration_minutes": 90,
            "buffer_after_minutes": 20,
            "price_minor": 777_000,
            "is_active": False,
        },
        headers=csrf_headers(api_client),
    )
    assert updated.status_code == 200
    updated_body = updated.json()
    assert updated_body["name"] == "خدمت ویرایش‌شده"
    assert updated_body["description"] == "توضیح ویرایش"
    assert updated_body["duration_minutes"] == 90
    assert updated_body["buffer_after_minutes"] == 20
    assert updated_body["price_minor"] == 777_000
    assert updated_body["is_active"] is False

    # Public listing hides the deactivated service.
    public = api_client.get("/api/v1/salons").json()["items"]
    public_salon = next(item for item in public if item["id"] == str(salon.id))
    assert str(service.id) not in {item["id"] for item in public_salon["services"]}

    invalid_update = api_client.patch(
        f"/api/v1/owner/services/{service.id}",
        json={"duration_minutes": 481, "price_minor": 1.5},
        headers=csrf_headers(api_client),
    )
    assert invalid_update.status_code == 422
    assert "duration_minutes" in invalid_update.json()["error"]["fields"]
    assert "price_minor" in invalid_update.json()["error"]["fields"]

    cross_owner = api_client.patch(
        f"/api/v1/owner/services/{other_service.id}",
        json={"name": "تلاش غیرمجاز"},
        headers=csrf_headers(api_client),
    )
    assert cross_owner.status_code == 403
    assert cross_owner.json()["error"]["code"] == "FORBIDDEN"

    missing = api_client.patch(
        f"/api/v1/owner/services/{uuid.uuid4()}",
        json={"name": "ناموجود"},
        headers=csrf_headers(api_client),
    )
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "SERVICE_NOT_FOUND"

    # Existing booking keeps the snapshot taken at creation, even after the service edit.
    db_session.expire_all()
    stored = db_session.get(type(booking), booking.id)
    assert stored is not None
    assert stored.service_name_snapshot == "خدمت اصلی"
    assert stored.duration_minutes_snapshot == 45
    assert stored.buffer_after_snapshot == 10
    assert stored.price_minor_snapshot == 500_000

    sign_in(api_client, db_session, customer)
    customer_bookings = api_client.get("/api/v1/bookings", params={"scope": "all"})
    assert customer_bookings.status_code == 200
    snapshot = next(
        item for item in customer_bookings.json()["items"] if item["id"] == str(booking.id)
    )
    assert snapshot["service_name"] == "خدمت اصلی"
    assert snapshot["duration_minutes"] == 45
    assert snapshot["buffer_after_minutes"] == 10
    assert snapshot["price_minor"] == 500_000


def test_owner_availability_working_hours_time_off_and_cross_owner_delete(
    api_client: TestClient,
    db_session: Session,
) -> None:
    owner = create_owner(db_session)
    other_owner = create_owner(db_session)
    salon = make_salon(
        db_session,
        owner,
        working_hours=week_open(start="08:00", end="16:00", closed_days=(5,)),
    )
    other_salon = make_salon(db_session, other_owner)
    start = future_local_datetime(days_ahead=10, hour=9, minute=0)
    later = start + timedelta(hours=3)
    make_time_off(db_session, salon, title="بعدی", start_at=later, end_at=later + timedelta(hours=1))
    make_time_off(
        db_session,
        salon,
        title="اولی",
        start_at=start,
        end_at=start + timedelta(hours=1),
    )
    other_time_off = make_time_off(
        db_session,
        other_salon,
        title="دیگری",
        start_at=start,
        end_at=start + timedelta(hours=1),
    )

    sign_in(api_client, db_session, owner)
    availability = api_client.get("/api/v1/owner/availability")
    assert availability.status_code == 200
    body = availability.json()
    assert body["timezone"] == "Asia/Tehran"
    assert len(body["working_hours"]) == 7
    assert [entry["day_of_week"] for entry in body["working_hours"]] == list(range(7))
    assert {entry["start_time"] for entry in body["working_hours"]} == {"08:00"}
    assert [entry["title"] for entry in body["time_off"]] == ["اولی", "بعدی"]
    assert [entry["id"] for entry in body["time_off"]] == sorted(
        [entry["id"] for entry in body["time_off"]],
        key=lambda entry_id: _parse_instant(
            next(item["start_at"] for item in body["time_off"] if item["id"] == entry_id)
        ),
    )

    new_hours = [
        {"day_of_week": 6, "is_open": True, "start_time": "10:00", "end_time": "18:00"},
        {"day_of_week": 0, "is_open": True, "start_time": "09:00", "end_time": "17:00"},
        {"day_of_week": 1, "is_open": True, "start_time": "09:00", "end_time": "17:00"},
        {"day_of_week": 2, "is_open": True, "start_time": "09:00", "end_time": "17:00"},
        {"day_of_week": 3, "is_open": True, "start_time": "09:00", "end_time": "17:00"},
        {"day_of_week": 4, "is_open": True, "start_time": "10:00", "end_time": "14:00"},
        # Closed days still require valid HH:MM fields, but end may precede start.
        {"day_of_week": 5, "is_open": False, "start_time": "12:00", "end_time": "08:00"},
    ]
    saved = api_client.put(
        "/api/v1/owner/working-hours",
        json={"working_hours": new_hours},
        headers=csrf_headers(api_client),
    )
    assert saved.status_code == 200
    assert saved.json()["working_hours"] == new_hours

    reloaded = api_client.get("/api/v1/owner/availability").json()
    by_day = {entry["day_of_week"]: entry for entry in reloaded["working_hours"]}
    assert by_day[6] == new_hours[0]
    assert by_day[5] == new_hours[6]
    db_session.expire_all()
    assert db_session.query(WorkingHour).filter(WorkingHour.salon_id == salon.id).count() == 7

    missing_day = api_client.put(
        "/api/v1/owner/working-hours",
        json={"working_hours": new_hours[:6]},
        headers=csrf_headers(api_client),
    )
    assert missing_day.status_code == 422
    assert missing_day.json()["error"]["code"] == "VALIDATION_ERROR"
    assert "working_hours" in missing_day.json()["error"]["fields"]

    duplicate_day = api_client.put(
        "/api/v1/owner/working-hours",
        json={
            "working_hours": [
                *new_hours[:6],
                {"day_of_week": 0, "is_open": True, "start_time": "09:00", "end_time": "17:00"},
            ]
        },
        headers=csrf_headers(api_client),
    )
    assert duplicate_day.status_code == 422
    assert duplicate_day.json()["error"]["code"] == "VALIDATION_ERROR"

    bad_time = api_client.put(
        "/api/v1/owner/working-hours",
        json={
            "working_hours": [
                *new_hours[:6],
                {"day_of_week": 5, "is_open": False, "start_time": "25:00", "end_time": "08:00"},
            ]
        },
        headers=csrf_headers(api_client),
    )
    assert bad_time.status_code == 422

    reversed_open = api_client.put(
        "/api/v1/owner/working-hours",
        json={
            "working_hours": [
                {"day_of_week": 0, "is_open": True, "start_time": "17:00", "end_time": "09:00"},
                *new_hours[1:],
            ]
        },
        headers=csrf_headers(api_client),
    )
    assert reversed_open.status_code == 422

    time_off_start = future_local_datetime(days_ahead=12, hour=12, minute=0)
    created = api_client.post(
        "/api/v1/owner/time-off",
        json={
            "title": "  تعطیلی نوروز  ",
            "start_at": iso_z(time_off_start),
            "end_at": iso_z(time_off_start + timedelta(hours=4)),
        },
        headers=csrf_headers(api_client),
    )
    assert created.status_code == 201
    created_body = created.json()
    assert created_body["title"] == "تعطیلی نوروز"
    assert created_body["salon_id"] == str(salon.id)
    assert _parse_instant(created_body["start_at"]) == time_off_start

    invalid_range = api_client.post(
        "/api/v1/owner/time-off",
        json={
            "title": "بازه نامعتبر",
            "start_at": iso_z(time_off_start),
            "end_at": iso_z(time_off_start),
        },
        headers=csrf_headers(api_client),
    )
    assert invalid_range.status_code == 422
    assert invalid_range.json()["error"]["code"] == "VALIDATION_ERROR"

    invalid_naive = api_client.post(
        "/api/v1/owner/time-off",
        json={
            "title": "بدون منطقه زمانی",
            "start_at": "2027-01-01T10:00:00",
            "end_at": "2027-01-01T12:00:00",
        },
        headers=csrf_headers(api_client),
    )
    assert invalid_naive.status_code == 422

    invalid_title = api_client.post(
        "/api/v1/owner/time-off",
        json={
            "title": " ",
            "start_at": iso_z(time_off_start),
            "end_at": iso_z(time_off_start + timedelta(hours=1)),
        },
        headers=csrf_headers(api_client),
    )
    assert invalid_title.status_code == 422

    fetched = api_client.get("/api/v1/owner/availability").json()
    assert created_body["id"] in {item["id"] for item in fetched["time_off"]}

    cross_delete = api_client.delete(
        f"/api/v1/owner/time-off/{other_time_off.id}",
        headers=csrf_headers(api_client),
    )
    assert cross_delete.status_code == 403
    assert cross_delete.json()["error"]["code"] == "FORBIDDEN"

    deleted = api_client.delete(
        f"/api/v1/owner/time-off/{created_body['id']}",
        headers=csrf_headers(api_client),
    )
    assert deleted.status_code == 204
    assert deleted.content == b""

    deleted_again = api_client.delete(
        f"/api/v1/owner/time-off/{created_body['id']}",
        headers=csrf_headers(api_client),
    )
    assert deleted_again.status_code == 404
    assert deleted_again.json()["error"]["code"] == "TIME_OFF_NOT_FOUND"

    db_session.expire_all()
    assert db_session.query(TimeOff).filter(TimeOff.salon_id == salon.id).count() == 2
