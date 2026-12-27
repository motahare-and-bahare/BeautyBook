"""Framework-free booking rules: statuses, owner transitions, and instant parsing."""

from __future__ import annotations

from datetime import UTC, datetime

BOOKING_STATUSES: tuple[str, ...] = (
    "confirmed",
    "completed",
    "cancelled_by_customer",
    "cancelled_by_owner",
    "no_show",
)

# An owner can only resolve a confirmed booking. Customers cancel/reschedule confirmed bookings
# through their own endpoints.
OWNER_TRANSITION_TARGETS: frozenset[str] = frozenset(
    {"completed", "no_show", "cancelled_by_owner"}
)

CANCELLED_STATUSES: frozenset[str] = frozenset(
    {"cancelled_by_customer", "cancelled_by_owner"}
)


def parse_instant(value: object) -> datetime | None:
    """Parse an ISO 8601 instant with an explicit offset; naive values are rejected."""

    if not isinstance(value, str):
        return None
    text = value.strip()
    if not text:
        return None
    if text.endswith(("Z", "z")):
        text = f"{text[:-1]}+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        return None
    return parsed.astimezone(UTC)


def is_owner_transition_target(value: object) -> bool:
    return isinstance(value, str) and value in OWNER_TRANSITION_TARGETS
