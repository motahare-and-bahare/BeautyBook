"""Request/response schemas for customer and owner booking endpoints."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict

from app.modules.salons.schemas import OwnerSalonResponse


class BookingEventResponse(BaseModel):
    id: uuid.UUID
    event_type: str
    actor_role: str
    note: str | None
    created_at: datetime


class BookingResponse(BaseModel):
    id: uuid.UUID
    salon_id: uuid.UUID
    salon_name: str
    salon_slug: str
    salon_timezone: str
    service_id: uuid.UUID
    service_name: str
    duration_minutes: int
    buffer_after_minutes: int
    price_minor: int
    currency: str
    start_at: datetime
    end_at: datetime
    occupied_end_at: datetime
    status: str
    notes: str | None
    cancellation_reason: str | None
    created_at: datetime
    updated_at: datetime
    events: list[BookingEventResponse]


class OwnerCustomerSummary(BaseModel):
    id: uuid.UUID
    full_name: str
    phone: str | None


class OwnerBookingResponse(BookingResponse):
    customer: OwnerCustomerSummary


class CustomerBookingStats(BaseModel):
    upcoming_count: int
    completed_count: int
    cancelled_count: int
    total_spent_minor: int


class CustomerBookingsResponse(BaseModel):
    stats: CustomerBookingStats
    items: list[BookingResponse]


class OwnerBookingsResponse(BaseModel):
    items: list[OwnerBookingResponse]


class OwnerDashboardStats(BaseModel):
    today_bookings: int
    upcoming_bookings: int
    active_services: int
    monthly_revenue_minor: int


class OwnerStatusBreakdown(BaseModel):
    status: str
    count: int


class OwnerDashboardResponse(BaseModel):
    salon: OwnerSalonResponse
    stats: OwnerDashboardStats
    status_breakdown: list[OwnerStatusBreakdown]


class CreateBookingRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    salon_id: uuid.UUID
    service_id: uuid.UUID
    start_at: str
    notes: str | None = None


class CancelBookingRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str | None = None


class RescheduleBookingRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    start_at: str


class UpdateBookingStatusRequest(BaseModel):
    """Status values are checked in the service so the error names the ``status`` field."""

    model_config = ConfigDict(extra="forbid")

    status: Any
    reason: Any = None
