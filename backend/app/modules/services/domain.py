"""Framework-free service validation. Money is always an integer in minor units."""

from __future__ import annotations

from app.modules.identity.domain import DomainValidationError

SERVICE_NAME_MIN_LENGTH = 2
SERVICE_NAME_MAX_LENGTH = 100
SERVICE_DESCRIPTION_MAX_LENGTH = 300
SERVICE_DURATION_MIN_MINUTES = 5
SERVICE_DURATION_MAX_MINUTES = 480
SERVICE_BUFFER_MIN_MINUTES = 0
SERVICE_BUFFER_MAX_MINUTES = 120


def _require_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def validate_service_name(value: object) -> str:
    if not isinstance(value, str):
        raise DomainValidationError(
            "VALIDATION_ERROR",
            "Service name must be 2-100 characters.",
            "name",
        )
    name = value.strip()
    if len(name) < SERVICE_NAME_MIN_LENGTH or len(name) > SERVICE_NAME_MAX_LENGTH:
        raise DomainValidationError(
            "VALIDATION_ERROR",
            "Service name must be 2-100 characters.",
            "name",
        )
    return name


def validate_service_description(value: object) -> str:
    if not isinstance(value, str) or len(value) > SERVICE_DESCRIPTION_MAX_LENGTH:
        raise DomainValidationError(
            "VALIDATION_ERROR",
            "Description must be at most 300 characters.",
            "description",
        )
    return value.strip()


def validate_duration_minutes(value: object) -> int:
    if (
        not _require_int(value)
        or value < SERVICE_DURATION_MIN_MINUTES
        or value > SERVICE_DURATION_MAX_MINUTES
    ):
        raise DomainValidationError(
            "VALIDATION_ERROR",
            "Duration must be an integer between 5 and 480 minutes.",
            "duration_minutes",
        )
    return int(value)


def validate_buffer_after_minutes(value: object) -> int:
    if (
        not _require_int(value)
        or value < SERVICE_BUFFER_MIN_MINUTES
        or value > SERVICE_BUFFER_MAX_MINUTES
    ):
        raise DomainValidationError(
            "VALIDATION_ERROR",
            "Buffer must be an integer between 0 and 120 minutes.",
            "buffer_after_minutes",
        )
    return int(value)


def validate_price_minor(value: object) -> int:
    if not _require_int(value) or value < 0:
        raise DomainValidationError(
            "VALIDATION_ERROR",
            "Price must be a non-negative integer.",
            "price_minor",
        )
    return int(value)
