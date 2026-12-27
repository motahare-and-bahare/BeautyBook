"""Shared helpers for dashboard integration tests."""

from __future__ import annotations

import uuid
from collections.abc import Iterable
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import hash_password
from app.modules.availability.domain import local_to_utc
from app.modules.availability.models import TimeOff, WorkingHour
from app.modules.bookings.models import Booking, BookingEvent
from app.modules.identity.domain import Role, UserStatus
from app.modules.identity.models import User, UserRole
from app.modules.identity.service import create_session_for_user
from app.modules.salons.models import Salon
from app.modules.services.models import Service

PASSWORD = "correct horse battery staple"


def unique_email(label: str) -> str:
    return f"{label}-{uuid.uuid4().hex}@example.com"


def create_user(
    db_session: Session,
    *,
    email: str | None = None,
    roles: tuple[Role, ...] = (Role.CUSTOMER,),
    full_name: str = "Customer User",
    phone: str | None = None,
    status: UserStatus = UserStatus.ACTIVE,
) -> User:
    user = User(
        full_name=full_name,
        email=email or unique_email("user"),
        phone=phone,
        password_hash=hash_password(PASSWORD),
        status=status.value,
    )
    db_session.add(user)
    db_session.flush()
    for role in roles:
        db_session.add(UserRole(user_id=user.id, role=role.value))
    db_session.commit()
    db_session.refresh(user)
    return user


def create_owner(db_session: Session, *, full_name: str = "Salon Owner") -> User:
    return create_user(
        db_session,
        roles=(Role.CUSTOMER, Role.SALON_OWNER),
        full_name=full_name,
        email=unique_email("owner"),
        phone="09120000000",
    )


def sign_in(client: TestClient, db_session: Session, user: User) -> None:
    _, raw_token = create_session_for_user(db_session, user)
    db_session.commit()
    client.cookies.set(get_settings().session_cookie_name, raw_token)


def csrf_headers(client: TestClient) -> dict[str, str]:
    response = client.get("/api/v1/auth/csrf")
    assert response.status_code == 200
    token = response.json()["csrf_token"]
    return {get_settings().csrf_header_name: token}


def week_open(
    *,
    start: str = "09:00",
    end: str = "18:00",
    closed_days: Iterable[int] = (),
) -> list[tuple[int, bool, str, str]]:
    closed = set(closed_days)
    return [
        (day, day not in closed, start, end)
        for day in range(7)
    ]


def make_salon(
    db_session: Session,
    owner: User,
    *,
    slug: str | None = None,
    name: str = "سالن آزمایشی",
    description: str = "توضیح سالن آزمایشی",
    city: str = "تهران",
    address: str = "خیابان آزادی، پلاک ۱۲۳",
    phone: str = "02188694410",
    timezone: str = "Asia/Tehran",
    is_published: bool = True,
    working_hours: list[tuple[int, bool, str, str]] | None = None,
) -> Salon:
    salon = Salon(
        id=uuid.uuid4(),
        owner_user_id=owner.id,
        slug=slug or f"salon-{uuid.uuid4().hex[:10]}",
        name=name,
        description=description,
        city=city,
        address=address,
        phone=phone,
        timezone=timezone,
        is_published=is_published,
    )
    db_session.add(salon)
    db_session.flush()
    for day, is_open, start_time, end_time in (working_hours or week_open()):
        db_session.add(
            WorkingHour(
                salon_id=salon.id,
                day_of_week=day,
                is_open=is_open,
                start_time=start_time,
                end_time=end_time,
            )
        )
    db_session.commit()
    db_session.refresh(salon)
    return salon


def make_service(
    db_session: Session,
    salon: Salon,
    *,
    name: str = "خدمت آزمایشی",
    description: str = "توضیح خدمت",
    duration_minutes: int = 45,
    buffer_after_minutes: int = 15,
    price_minor: int = 500_000,
    currency: str = "IRT",
    is_active: bool = True,
) -> Service:
    service = Service(
        id=uuid.uuid4(),
        salon_id=salon.id,
        name=name,
        description=description,
        duration_minutes=duration_minutes,
        buffer_after_minutes=buffer_after_minutes,
        price_minor=price_minor,
        currency=currency,
        is_active=is_active,
    )
    db_session.add(service)
    db_session.commit()
    db_session.refresh(service)
    return service


def make_time_off(
    db_session: Session,
    salon: Salon,
    *,
    title: str = "مرخصی",
    start_at: datetime,
    end_at: datetime,
) -> TimeOff:
    entry = TimeOff(
        id=uuid.uuid4(),
        salon_id=salon.id,
        title=title,
        start_at=start_at,
        end_at=end_at,
    )
    db_session.add(entry)
    db_session.commit()
    db_session.refresh(entry)
    return entry


def make_booking(
    db_session: Session,
    salon: Salon,
    service: Service,
    customer: User,
    *,
    start_at: datetime,
    end_at: datetime | None = None,
    occupied_end_at: datetime | None = None,
    status: str = "confirmed",
    notes: str | None = None,
    price_minor: int | None = None,
) -> Booking:
    start_utc = start_at.astimezone(UTC)
    service_end = end_at or start_utc + timedelta(minutes=service.duration_minutes)
    occupied_end = occupied_end_at or start_utc + timedelta(
        minutes=service.duration_minutes + service.buffer_after_minutes
    )
    booking = Booking(
        id=uuid.uuid4(),
        salon_id=salon.id,
        customer_user_id=customer.id,
        service_id=service.id,
        salon_name_snapshot=salon.name,
        salon_slug_snapshot=salon.slug,
        salon_timezone=salon.timezone,
        service_name_snapshot=service.name,
        duration_minutes_snapshot=service.duration_minutes,
        buffer_after_snapshot=service.buffer_after_minutes,
        price_minor_snapshot=service.price_minor if price_minor is None else price_minor,
        currency_snapshot=service.currency,
        start_at=start_utc,
        end_at=service_end.astimezone(UTC),
        occupied_end_at=occupied_end.astimezone(UTC),
        status=status,
        notes=notes,
        cancellation_reason=None,
    )
    db_session.add(booking)
    db_session.flush()
    db_session.add(
        BookingEvent(
            id=uuid.uuid4(),
            booking_id=booking.id,
            sequence=1,
            event_type="created",
            actor_role="customer",
            note="رزرو توسط مشتری ثبت شد",
        )
    )
    db_session.commit()
    db_session.refresh(booking)
    return booking


def future_local_datetime(
    timezone: str = "Asia/Tehran",
    *,
    days_ahead: int = 10,
    hour: int = 9,
    minute: int = 30,
) -> datetime:
    """Return a future aware UTC instant at the requested local wall time."""

    local_today = datetime.now(ZoneInfo(timezone)).date()
    local_date = local_today + timedelta(days=days_ahead)
    instant = local_to_utc(
        local_date.year,
        local_date.month,
        local_date.day,
        hour,
        minute,
        timezone,
    )
    assert instant is not None
    return instant


def future_local_date(
    timezone: str = "Asia/Tehran",
    *,
    days_ahead: int = 10,
) -> date:
    return datetime.now(ZoneInfo(timezone)).date() + timedelta(days=days_ahead)


def iso_z(value: datetime) -> str:
    return value.astimezone(UTC).isoformat().replace("+00:00", "Z")


def booking_events(db_session: Session, booking_id: uuid.UUID) -> list[BookingEvent]:
    return list(
        db_session.scalars(
            select(BookingEvent)
            .where(BookingEvent.booking_id == booking_id)
            .order_by(BookingEvent.sequence)
        )
    )
