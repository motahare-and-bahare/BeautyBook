"""Framework-free salon profile validation shared by owner endpoints and seeds.

The browser validates the same fields for convenience, but the backend is authoritative. Values
are trimmed and checked here so every caller stores the same normalized representation.
"""

from __future__ import annotations

import re

from app.modules.identity.domain import DomainValidationError, validate_timezone

SALON_NAME_MIN_LENGTH = 2
SALON_NAME_MAX_LENGTH = 100
SALON_DESCRIPTION_MAX_LENGTH = 500
SALON_CITY_MIN_LENGTH = 2
SALON_CITY_MAX_LENGTH = 100
SALON_ADDRESS_MIN_LENGTH = 5
SALON_ADDRESS_MAX_LENGTH = 300
PHONE_PATTERN = re.compile(r"^[0-9+\-\s]{7,20}$")


def _require_text(value: object, message: str, field: str) -> str:
    if not isinstance(value, str):
        raise DomainValidationError("VALIDATION_ERROR", message, field)
    return value.strip()


def validate_salon_name(value: object) -> str:
    name = _require_text(value, "Salon name must be 2-100 characters.", "name")
    if len(name) < SALON_NAME_MIN_LENGTH or len(name) > SALON_NAME_MAX_LENGTH:
        raise DomainValidationError(
            "VALIDATION_ERROR",
            "Salon name must be 2-100 characters.",
            "name",
        )
    return name


def validate_salon_description(value: object) -> str:
    description = _require_text(
        value,
        "Description must be at most 500 characters.",
        "description",
    )
    if len(description) > SALON_DESCRIPTION_MAX_LENGTH:
        raise DomainValidationError(
            "VALIDATION_ERROR",
            "Description must be at most 500 characters.",
            "description",
        )
    return description


def validate_city(value: object) -> str:
    city = _require_text(value, "City is required.", "city")
    if len(city) < SALON_CITY_MIN_LENGTH:
        raise DomainValidationError("VALIDATION_ERROR", "City is required.", "city")
    if len(city) > SALON_CITY_MAX_LENGTH:
        raise DomainValidationError(
            "VALIDATION_ERROR",
            "City must be at most 100 characters.",
            "city",
        )
    return city


def validate_address(value: object) -> str:
    address = _require_text(
        value,
        "Address must be at least 5 characters.",
        "address",
    )
    if len(address) < SALON_ADDRESS_MIN_LENGTH:
        raise DomainValidationError(
            "VALIDATION_ERROR",
            "Address must be at least 5 characters.",
            "address",
        )
    if len(address) > SALON_ADDRESS_MAX_LENGTH:
        raise DomainValidationError(
            "VALIDATION_ERROR",
            "Address must be at most 300 characters.",
            "address",
        )
    return address


def validate_phone(value: object) -> str:
    phone = _require_text(value, "Enter a valid phone number.", "phone")
    if not PHONE_PATTERN.fullmatch(phone):
        raise DomainValidationError("VALIDATION_ERROR", "Enter a valid phone number.", "phone")
    return phone


def validate_salon_timezone(value: object) -> str:
    if not isinstance(value, str):
        raise DomainValidationError(
            "VALIDATION_ERROR",
            "Provide a valid IANA timezone.",
            "timezone",
        )
    try:
        timezone = validate_timezone(value)
    except DomainValidationError as error:
        raise DomainValidationError(
            "VALIDATION_ERROR",
            "Provide a valid IANA timezone.",
            "timezone",
        ) from error
    return timezone
