# F-010: Customer Dashboard Implementation Plan (`PLAN.md`)

- **Task ID:** F-010
- **Date:** 2026-12-12
- **ADR Required:** No new ADR needed — follows accepted ADR-0004 (timezone model), ADR-0005 (session/CSRF), ADR-0008 (integer money), and ADR-0009 (authorization/ownership).

---

## 1. Implementation Steps

1. **Backend API (`server.ts`):**
   - Add seeded salons, active services, working hours, time-off periods, and bookings in UTC.
   - Implement public discovery endpoints: `GET /api/v1/salons` and `GET /api/v1/salons/:slug/availability`.
   - Implement customer endpoints: `GET /api/v1/bookings`, `POST /api/v1/bookings` (with `Idempotency-Key` and half-open `[start, end)` overlap validation), `POST /api/v1/bookings/:id/cancel`, `POST /api/v1/bookings/:id/reschedule`, and `PATCH /api/v1/account/profile`.
2. **Frontend API Client & Types (`frontend/src/services/api/`):**
   - Extend `client.ts` with `put`, `patch`, `delete`, and custom headers (`Idempotency-Key`).
   - Create `customer.ts` with typed payloads and responses.
3. **Customer UI (`frontend/src/modules/customer-dashboard/`):**
   - Build `CustomerLayout.vue` matching the BeautyBook Persian RTL shell.
   - Build `CustomerBookingsPage.vue` (KPIs, filters, table, detail drawer, new booking modal, reschedule modal, cancel confirmation, toast notifications).
   - Build `CustomerProfilePage.vue` (profile form, role/status info, logout).
4. **Routing & Labels (`frontend/src/router/index.ts`, `labels.ts`, `LoginPage.vue`, `RegisterCustomerPage.vue`):**
   - Register `/bookings` and `/account/profile` routes with `requiresAuth: true`.
   - Redirect customers after login to `/bookings` (unless a safe `redirect` query exists).
5. **Tests & Verification:**
   - Write Vitest unit tests (`customer-dashboard.spec.ts`, `role-dashboards-router.spec.ts`, update `login-form.spec.ts`).
   - Run live HTTP API integration tests covering booking creation, overlap `409`, idempotency, and IDOR `403`.

## 2. Documentation Changes

- Update `docs/dashboard-specification.md`, `docs/role-permission-matrix.md`, `docs/test-plan.md`, and `Task-List.md`.

## 3. Completion Checklist

- [x] `SPEC.md` and `PLAN.md` created
- [x] Backend customer & booking endpoints implemented in `server.ts`
- [x] `CustomerLayout.vue`, `CustomerBookingsPage.vue`, `CustomerProfilePage.vue` implemented
- [x] Unit tests and API integration checks passing
- [x] Documentation updated
