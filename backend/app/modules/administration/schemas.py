"""Request and response schemas for administration endpoints.

The items reuse the identity module's ``UserResponse`` because it is already the canonical safe
view of an account: id, name, email, roles, status, and creation time, with no hash or token. A
second copy of those fields would drift from the authentication responses.
"""

from __future__ import annotations

from pydantic import BaseModel

from app.modules.identity.schemas import UserResponse


class AdminUserListResponse(BaseModel):
    """One page of accounts plus the cursor for the next page, if any."""

    items: list[UserResponse]
    next_cursor: str | None = None


class DashboardStatsResponse(BaseModel):
    """The four headline numbers of the administrator dashboard.

    ``active_services`` and ``open_tickets`` stay in the contract even though their modules (F-005
    services and support tickets) are not implemented yet: they are honest zeros rather than
    omitted fields, so the UI never has to guess whether a value exists.
    """

    active_users: int
    pending_salon_owners: int
    active_services: int
    open_tickets: int


class MonthlyRegistrationResponse(BaseModel):
    """New account registrations in one UTC calendar month (``YYYY-MM``)."""

    month: str
    count: int


class RoleBreakdownResponse(BaseModel):
    """How many accounts hold one role. A multi-role account is counted in each role."""

    role: str
    count: int


class AdminDashboardResponse(BaseModel):
    """Everything the administrator dashboard renders in one request."""

    stats: DashboardStatsResponse
    user_growth: list[MonthlyRegistrationResponse]
    role_breakdown: list[RoleBreakdownResponse]
