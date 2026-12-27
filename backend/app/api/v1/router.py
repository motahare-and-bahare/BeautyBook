"""Composition of the ``/api/v1`` routers.

Feature routers are added here as they are implemented. The health endpoints are mounted at
the application root instead, because orchestrators expect them outside the versioned API.
"""

from __future__ import annotations

from fastapi import APIRouter

from app.modules.administration.router import router as administration_router
from app.modules.availability.router import owner_router as owner_availability_router
from app.modules.availability.router import public_router as public_availability_router
from app.modules.bookings.router import owner_router as owner_bookings_router
from app.modules.bookings.router import router as bookings_router
from app.modules.identity.router import account_router
from app.modules.identity.router import router as identity_router
from app.modules.salons.router import owner_router as owner_salon_router
from app.modules.salons.router import public_router as public_salons_router
from app.modules.services.router import owner_router as owner_services_router

router = APIRouter()
router.include_router(identity_router)
router.include_router(account_router)
router.include_router(administration_router)
router.include_router(public_salons_router)
router.include_router(public_availability_router)
router.include_router(bookings_router)
router.include_router(owner_salon_router)
router.include_router(owner_services_router)
router.include_router(owner_availability_router)
router.include_router(owner_bookings_router)
