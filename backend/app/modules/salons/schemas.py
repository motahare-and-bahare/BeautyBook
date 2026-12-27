"""Request/response schemas for public discovery and owner salon settings."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import (
    BaseModel,
    ConfigDict,
    StrictBool,
    field_validator,
)

from app.modules.salons.domain import (
    validate_address,
    validate_city,
    validate_phone,
    validate_salon_description,
    validate_salon_name,
    validate_salon_timezone,
)
from app.modules.services.schemas import PublicServiceSummary


class PublicSalonSummary(BaseModel):
    id: uuid.UUID
    slug: str
    name: str
    description: str
    city: str
    address: str
    phone: str
    timezone: str
    services: list[PublicServiceSummary]


class PublicSalonListResponse(BaseModel):
    items: list[PublicSalonSummary]


class OwnerSalonResponse(BaseModel):
    id: uuid.UUID
    owner_user_id: uuid.UUID
    slug: str
    name: str
    description: str
    city: str
    address: str
    phone: str
    timezone: str
    is_published: bool
    created_at: datetime


class UpdateSalonRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    description: str
    city: str
    address: str
    phone: str
    timezone: str
    is_published: StrictBool

    @field_validator("name")
    @classmethod
    def _name(cls, value: str) -> str:
        return validate_salon_name(value)

    @field_validator("description")
    @classmethod
    def _description(cls, value: str) -> str:
        return validate_salon_description(value)

    @field_validator("city")
    @classmethod
    def _city(cls, value: str) -> str:
        return validate_city(value)

    @field_validator("address")
    @classmethod
    def _address(cls, value: str) -> str:
        return validate_address(value)

    @field_validator("phone")
    @classmethod
    def _phone(cls, value: str) -> str:
        return validate_phone(value)

    @field_validator("timezone")
    @classmethod
    def _timezone(cls, value: str) -> str:
        return validate_salon_timezone(value)
