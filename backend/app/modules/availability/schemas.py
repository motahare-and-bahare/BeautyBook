"""Request/response schemas for availability and owner scheduling."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict


class AvailableSlotResponse(BaseModel):
    start_at: datetime
    end_at: datetime
    local_time: str


class SalonAvailabilityResponse(BaseModel):
    salon_slug: str
    timezone: str
    date: str
    slots: list[AvailableSlotResponse]


class WorkingHourEntryResponse(BaseModel):
    day_of_week: int
    is_open: bool
    start_time: str
    end_time: str


class OwnerAvailabilityResponse(BaseModel):
    timezone: str
    working_hours: list[WorkingHourEntryResponse]
    time_off: list["TimeOffEntryResponse"]


class TimeOffEntryResponse(BaseModel):
    id: uuid.UUID
    salon_id: uuid.UUID
    title: str
    start_at: datetime
    end_at: datetime
    created_at: datetime


class UpdateWorkingHoursRequest(BaseModel):
    """Entries are validated in the service so every malformed row gets one clear error."""

    model_config = ConfigDict(extra="forbid")

    working_hours: Any


class WorkingHoursResponse(BaseModel):
    working_hours: list[WorkingHourEntryResponse]


class CreateTimeOffRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str
    start_at: str
    end_at: str


OwnerAvailabilityResponse.model_rebuild()
