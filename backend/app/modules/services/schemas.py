"""Service request/response schemas.

Money is an integer number of minor units; durations and buffers are strict integers so floats,
booleans, and numeric strings are rejected instead of silently coerced.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import (
    BaseModel,
    ConfigDict,
    StrictBool,
    StrictInt,
    field_validator,
)

from app.modules.identity.domain import DomainValidationError
from app.modules.services.domain import (
    validate_buffer_after_minutes,
    validate_duration_minutes,
    validate_price_minor,
    validate_service_description,
    validate_service_name,
)


class PublicServiceSummary(BaseModel):
    id: uuid.UUID
    name: str
    description: str
    duration_minutes: int
    buffer_after_minutes: int
    price_minor: int
    currency: str


class OwnerServiceResponse(BaseModel):
    id: uuid.UUID
    salon_id: uuid.UUID
    name: str
    description: str
    duration_minutes: int
    buffer_after_minutes: int
    price_minor: int
    currency: str
    is_active: bool
    created_at: datetime


class OwnerServiceListResponse(BaseModel):
    items: list["OwnerServiceResponse"]


class CreateServiceRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    description: str = ""
    duration_minutes: StrictInt
    buffer_after_minutes: StrictInt = 0
    price_minor: StrictInt
    is_active: StrictBool = True

    @field_validator("name")
    @classmethod
    def _name(cls, value: str) -> str:
        return validate_service_name(value)

    @field_validator("description")
    @classmethod
    def _description(cls, value: str) -> str:
        return validate_service_description(value)

    @field_validator("duration_minutes")
    @classmethod
    def _duration(cls, value: int) -> int:
        return validate_duration_minutes(value)

    @field_validator("buffer_after_minutes")
    @classmethod
    def _buffer(cls, value: int) -> int:
        return validate_buffer_after_minutes(value)

    @field_validator("price_minor")
    @classmethod
    def _price(cls, value: int) -> int:
        return validate_price_minor(value)


class UpdateServiceRequest(BaseModel):
    """Fields are validated in the service so every invalid field is reported together."""

    model_config = ConfigDict(extra="forbid")

    name: Any = None
    description: Any = None
    duration_minutes: Any = None
    buffer_after_minutes: Any = None
    price_minor: Any = None
    is_active: Any = None


def service_dto(record: Any) -> OwnerServiceResponse:
    return OwnerServiceResponse(
        id=record.id,
        salon_id=record.salon_id,
        name=record.name,
        description=record.description,
        duration_minutes=record.duration_minutes,
        buffer_after_minutes=record.buffer_after_minutes,
        price_minor=record.price_minor,
        currency=record.currency,
        is_active=record.is_active,
        created_at=record.created_at,
    )
