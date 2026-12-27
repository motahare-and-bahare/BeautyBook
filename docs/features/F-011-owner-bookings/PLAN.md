# Implementation Plan - [F-011] Salon Owner Dashboard

- **Status:** In Progress
- **Related SPEC:** `SPEC.md`
- **Related ADRs:** ADR-0003, ADR-0004, ADR-0008, ADR-0009, ADR-0011 (no new ADR needed)
- **Owner:** engineering agent
- **Last updated:** 2026-12-27

---

## 1. Implementation approach

Restore the previous owner dashboard frontend from `origin/bahare_hw2` while preserving current
phase-2 changes, and implement its exact API contract in FastAPI. Owner routes require the
`salon_owner` role and resolve the salon from `owner_user_id == current_user.id`. The feature
shares additive migration `0004` and the `salons`/`services`/`availability`/`bookings` domain
modules with F-010. No new tables or product features are introduced.

## 2. Preconditions

- [x] SPEC approved by owner (2026-12-27) within limited migration/API permission.
- [x] Task registered in `Task-List.md` and moved to In Progress.
- [x] ADRs cover timezone, money, authorization, SQLite dev profile, session/CSRF.
- [x] Local SQLite database preserved; no reset/deletion.
- [ ] PostgreSQL available for concurrency verification (not available here).

## 3. Ordered TDD tasks

| # | Step | Files/modules | Test to write first (Red) | Minimum implementation (Green) | Refactor / notes |
|---:|---|---|---|---|---|
| 1 | Owner domain rules | `salons/domain.py`, `services/domain.py`, `availability/domain.py`, `bookings/domain.py` | `tests/unit/test_marketplace_domain.py` | validators + transition policy | pure functions |
| 2 | Models + migration | `migrations/versions/0004_dashboard_marketplace.py`, module models, `migrations/env.py`, test cleanup | integration tests fail on missing tables | six tables + constraints/indexes | SQLite upgrade/downgrade |
| 3 | Owner endpoints | module `router.py`/`service.py`/`repository.py`/`schemas.py`, `api/v1/router.py` | `tests/integration/test_owner_dashboard_api.py` | dashboard/bookings/status/salon/services/availability/time-off | test 401/403/404/409/422 |
| 4 | Frontend restore | old `owner-dashboard/**`, `owner.ts`, `client.ts`, `router/index.ts`, `LoginPage.vue`, `labels.ts` | restored `owner-dashboard.spec.ts`, router/login specs | wire owner redirect and guards | preserve phase-2 edits |
| 5 | Local demo seed | `backend/scripts/seed_demo_dashboard_data.py` | script smoke on local SQLite | additive owner/salon/services/sample data | existing rows untouched |
| 6 | Live check | FastAPI + Vite + browser | smoke owner login/dashboard | fix observed defects | report commands/results |

## 4. Database and migration plan

- Uses migration `0004_dashboard_marketplace.py` (`down_revision="0003"`), additive only.
- `salons` unique owner/slug; `services` validation checks/index; `working_hours` 7-day PK;
  `time_off` range check; `bookings` snapshot/status/idempotency/overlap indexes; `booking_events`
  append-only with unique `(booking_id, sequence)`.
- PostgreSQL: conditional `btree_gist` + partial GiST exclusion constraint on confirmed bookings.
- Rollback drops only the six new tables. No existing data migration/backfill.

## 5. API and frontend plan

### API

- `GET /api/v1/owner/dashboard`, `GET /api/v1/owner/bookings?status=`,
  `POST /api/v1/owner/bookings/{id}/status`
- `GET/PUT /api/v1/owner/salon`
- `GET/POST /api/v1/owner/services`, `PATCH /api/v1/owner/services/{id}`
- `GET /api/v1/owner/availability`, `PUT /api/v1/owner/working-hours`,
  `POST /api/v1/owner/time-off`, `DELETE /api/v1/owner/time-off/{id}`

### Frontend

- Restore `frontend/src/modules/owner-dashboard/**` and `owner.ts`; extend `client.ts` methods.
- Merge `/owner*` routes with `roles: ['salon_owner']`, login redirect to `/owner/bookings`.
- Restore owner Vitest spec and router coverage; run typecheck/Vitest.

## 6. Test plan

| Layer | Cases | Tool |
|---|---|---|
| Unit | owner validators, working hours, status transitions, hours/time-off | pytest |
| Integration (SQLite) | owner dashboard/list/filter/status, salon/services validation, schedule/time-off, cross-owner 403, snapshot preservation | pytest + TestClient |
| Frontend unit | owner dashboard pages/modals, route guards, login redirect | Vitest |
| Live | local seed owner login and `/owner/*` pages | browser/HTTP |

PostgreSQL concurrency/integration tests: **not run** in this environment.

## 7. Documentation and completion checklist

- [x] SPEC and PLAN created; Task-List updated
- [ ] Backend owner integration tests pass on SQLite
- [ ] Frontend owner Vitest + typecheck pass
- [ ] Local demo seed run on local SQLite only
- [ ] Live owner dashboard verified
- [ ] Final report lists exact verification and limitations
