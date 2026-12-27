# Implementation Plan - [F-010] Customer Dashboard and Appointment Management

- **Status:** In Progress
- **Related SPEC:** `SPEC.md`
- **Related ADRs:** ADR-0003, ADR-0004, ADR-0005, ADR-0008, ADR-0009, ADR-0011 (no new ADR needed;
  this restores existing design within approved scope)
- **Owner:** engineering agent
- **Last updated:** 2026-12-27

---

## 1. Implementation approach

Restore the previous dashboard frontend from `origin/bahare_hw2` while preserving current
phase-2 changes, and implement its exact API contract in the current modular FastAPI backend.
Add one additive Alembic migration (`0004`) for the six marketplace/booking tables. Use existing
identity session/CSRF/ownership boundaries. Booking writes lock the salon row, revalidate the
half-open occupied interval inside the transaction, and keep immutable snapshots plus append-only
events. The PostgreSQL partial exclusion constraint is installed conditionally by migration 0004;
SQLite remains the local/test backend and is not treated as concurrency proof.

## 2. Preconditions

- [x] SPEC approved by owner (2026-12-27) with explicit limited migration/API permission.
- [x] Task registered in `Task-List.md` and moved to In Progress.
- [x] Required ADRs exist (0003/0004/0005/0008/0009/0011); no material new decision.
- [x] Existing local database identified; no reset/deletion planned.
- [ ] PostgreSQL available for concurrency verification (not available in this environment).

## 3. Ordered TDD tasks

| # | Step | Files/modules | Test to write first (Red) | Minimum implementation (Green) | Refactor / notes |
|---:|---|---|---|---|---|
| 1 | Domain rules | `salons/domain.py`, `services/domain.py`, `availability/domain.py`, `bookings/domain.py` | `tests/unit/test_marketplace_domain.py` | pure validators, DST slot/overlap helpers | keep framework-free |
| 2 | Schema + migration | `migrations/versions/0004_dashboard_marketplace.py`, module `models.py`, `migrations/env.py`, `tests/conftest.py` cleanup | integration tests fail on missing tables/routes | create tables/constraints/indexes, register metadata, clean test tables | verify SQLite upgrade/downgrade |
| 3 | Public/customer API | `salons`, `services`, `availability`, `bookings` modules, `identity/account_router.py`, `api/v1/router.py` | `tests/integration/test_customer_dashboard_api.py` | list salons, availability, booking CRUD, profile | ownership/CSRF/idempotency/conflict tests |
| 4 | Owner API | `salons`, `services`, `availability`, `bookings` routers/services | `tests/integration/test_owner_dashboard_api.py` | dashboard/bookings/status/salon/services/schedule | owner isolation tests |
| 5 | Frontend restore | old branch dashboard folders, `customer.ts`, `owner.ts`, `client.ts`, `labels.ts`, `router/index.ts`, `LoginPage.vue`, `RegisterCustomerPage.vue` | restored `customer-dashboard.spec.ts`, `role-dashboards-router.spec.ts`, `login-form.spec.ts` | merge changes preserving phase-2 work | run Vitest + typecheck |
| 6 | Local demo data | `backend/scripts/seed_demo_dashboard_data.py` | manual/local script check | additive, idempotent SQLite seed | never overwrite existing rows |
| 7 | Live verification | FastAPI + Vite | browser/API smoke | fix only observed defects | report exactly what ran |

### Test-first order

1. Domain unit tests (timezone/DST, slot overlap, validators).
2. Migration/API integration tests against migrated SQLite.
3. Frontend component/router tests after restoring UI (Red before fixing core wiring).
4. Live API + browser journey (register, login, dashboards).

## 4. Database and migration plan

- Tables added: `salons` (one unique owner), `services`, `working_hours`, `time_off`,
  `bookings` (snapshots, idempotency hash/fingerprint, UTC instants), `booking_events`
  (append-only with per-booking sequence).
- Constraints: unique salon slug/owner, service checks (duration 5..480, buffer 0..120, price >=0),
  working-hours PK `(salon_id, day_of_week)`, booking status/end/occupied checks, unique
  `(customer_user_id, idempotency_key)`, FKs with appropriate cascade/restrict; indexes for
  salon/time, customer/time, salon/status, event timeline.
- PostgreSQL-specific: conditionally `CREATE EXTENSION IF NOT EXISTS btree_gist` and a partial
  exclusion constraint over `(salon_id, tstzrange(start_at, occupied_end_at, '[)'))` for confirmed
  bookings. No SQLite-only SQL in application code.
- Migration: `backend/migrations/versions/0004_dashboard_marketplace.py`, `down_revision="0003"`.
- Data backfill: none; existing rows untouched.
- Rollback: drop `booking_events`, `bookings`, `time_off`, `working_hours`, `services`, `salons`.
- Verification: `alembic upgrade/downgrade` in SQLite tests; PostgreSQL not run here.

## 5. API and frontend plan

### API

- `GET /api/v1/salons`, `GET /api/v1/salons/{slug}/availability`
- `GET/POST /api/v1/bookings`, `POST /api/v1/bookings/{id}/cancel`,
  `POST /api/v1/bookings/{id}/reschedule`
- `PATCH /api/v1/account/profile`
- Owner endpoints implemented with F-011.
- Error envelope unchanged; strict schemas reject extra fields; UTC ISO instants serialized with
  `Z`; integer money.

### Frontend

- Restore `frontend/src/modules/customer-dashboard/**`, `frontend/src/services/api/customer.ts`.
- Extend `client.ts` with `put`/`patch`/`delete` + custom headers; preserve current phase-2 behavior.
- Merge routes `/bookings`, `/account/profile`; role-aware login redirect preserving current
  logout/error handling; update registration success link.
- Restore Vitest specs and verify with `npm run test:unit` and `npm run typecheck`.

## 6. Test plan

| Layer | Cases | Tool |
|---|---|---|
| Unit | validation, DST skip/fold, overlap/buffer, phone/name, money | pytest |
| Integration (SQLite) | public list/availability, booking create/idempotency/conflict, cancel/reschedule, IDOR, profile, owner isolation | pytest + TestClient |
| Frontend unit | dashboard interactions, routes/guards, login redirect | Vitest |
| Live | FastAPI+Vite registration/login/customer+owner dashboards | browser/HTTP |

PostgreSQL concurrency/integration tests: **not run** unless a PostgreSQL URL is provided.

## 7. Documentation and completion checklist

- [x] SPEC and PLAN created; Task-List updated
- [ ] Backend unit/integration tests pass on SQLite
- [ ] Frontend Vitest + typecheck pass
- [ ] Local demo seed script run only against local SQLite
- [ ] Live registration/login/customer+owner dashboard verified
- [ ] Final report states commands, results, and PostgreSQL limitation
