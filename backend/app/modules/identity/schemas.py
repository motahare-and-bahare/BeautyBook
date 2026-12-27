"""Request and response schemas for identity endpoints.

Validation delegates to ``domain.py`` so the HTTP layer and the database use the same rules.
``extra="forbid"`` is the guard against mass assignment: a caller cannot send ``role``,
``status``, or ``is_active`` and have it silently ignored.
"""

from __future__ import annotations

import re
import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.modules.identity.domain import (
    normalize_email,
    normalize_full_name,
    validate_password,
)

_PHONE_PATTERN = re.compile(r"^[0-9+\-\s]{7,20}$")


class RegisterCustomerRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    full_name: str
    email: str
    password: str

    @field_validator("full_name")
    @classmethod
    def _normalize_full_name(cls, value: str) -> str:
        return normalize_full_name(value)

    @field_validator("email")
    @classmethod
    def _normalize_email(cls, value: str) -> str:
        return normalize_email(value)

    @field_validator("password")
    @classmethod
    def _validate_password(cls, value: str) -> str:
        return validate_password(value)


class UpdateProfileRequest(BaseModel):
    """Only ``full_name`` and ``phone`` may be changed by the account owner."""

    model_config = ConfigDict(extra="forbid")

    full_name: str | None = None
    phone: str | None = None

    @field_validator("full_name")
    @classmethod
    def _validate_full_name(cls, value: str | None) -> str:
        if value is None:
            raise ValueError("Enter a name of 2-100 characters without control characters.")
        return normalize_full_name(value)

    @field_validator("phone")
    @classmethod
    def _validate_phone(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if value == "":
            return None
        cleaned = value.strip()
        if not _PHONE_PATTERN.fullmatch(cleaned):
            raise ValueError("Enter a valid phone number.")
        return cleaned


class LoginRequest(BaseModel):
    """Credentials for the login flow.

    The email is normalized exactly as during registration. The current password *policy* is not
    re-applied here: an existing password that predates a policy change must still be able to
    sign in, and a wrong short password simply fails verification. Only blank or absurdly long
    input is rejected as malformed.
    """

    model_config = ConfigDict(extra="forbid")

    email: str
    password: str = Field(min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def _normalize_email(cls, value: str) -> str:
        return normalize_email(value)


class UserResponse(BaseModel):
    """The safe public view of an account. Secrets never appear here."""

    id: uuid.UUID
    full_name: str
    email: str
    phone: str | None = None
    roles: list[str]
    status: str
    created_at: datetime
