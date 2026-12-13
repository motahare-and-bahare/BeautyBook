# F-011: Salon Owner Dashboard Implementation Plan (`PLAN.md`)

- **Task ID:** F-011
- **Date:** 2026-12-12
- **ADR Required:** No new ADR needed — follows existing modular architecture (`server.ts` + `frontend/src/modules/owner-dashboard/`), ADR-0004, ADR-0008, and ADR-0009.

---

## 1. Implementation Steps

1. **Backend API (`server.ts`):**
   - Add `requireOwnerMiddleware` and `resolveOwnerSalon(userId)`.
   - Implement `/api/v1/owner/dashboard`, `/api/v1/owner/bookings`, `POST /api/v1/owner/bookings/:id/status`.
   - Implement `GET/PUT /api/v1/owner/salon`.
   - Implement `GET/POST /api/v1/owner/services` and `PATCH /api/v1/owner/services/:id`.
   - Implement `GET /api/v1/owner/availability`, `PUT /api/v1/owner/working-hours`, `POST /api/v1/owner/time-off`, `DELETE /api/v1/owner/time-off/:id`.
2. **Frontend API Client (`frontend/src/services/api/owner.ts`):**
   - Typed contracts and API functions for all owner endpoints.
3. **Owner UI (`frontend/src/modules/owner-dashboard/`):**
   - `OwnerLayout.vue` (sidebar, topbar, mobile bar, role-aware links).
   - `OwnerBookingsPage.vue` (KPI strip, filters, search, table, detail drawer, status transition buttons).
   - `OwnerSalonPage.vue` (profile form + publish toggle).
   - `OwnerServicesPage.vue` (services table, create/edit modal, toggle active).
   - `OwnerAvailabilityPage.vue` (weekly schedule editor + time-off list/create/delete).
4. **Routing & Tests:**
   - Register `/owner` and `/owner/*` routes in `frontend/src/router/index.ts` with `roles: ['salon_owner']`.
   - Write Vitest unit tests (`owner-dashboard.spec.ts`, `role-dashboards-router.spec.ts`).
   - Run live HTTP API integration tests for owner isolation, RBAC, and booking status transitions.

## 2. Completion Checklist

- [x] `SPEC.md` and `PLAN.md` created
- [x] Backend owner endpoints implemented in `server.ts`
- [x] Owner layout and 4 pages implemented in `frontend/src/modules/owner-dashboard/`
- [x] Unit tests and API integration checks passing
- [x] Documentation updated
