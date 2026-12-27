# Feature Specification - [F-010] Customer Dashboard and Appointment Management

- **Status:** Approved (owner approval 2026-12-27, limited backend/DB scope)
- **Owner:** BeautyBook project owner / engineering agent
- **Task-List entry:** [F-010](../../../Task-List.md)
- **Module(s):** `identity`, `salons`, `services`, `availability`, `bookings`, `customer-dashboard`
- **Related ADRs:** ADR-0003 (booking concurrency), ADR-0004 (UTC + IANA zones), ADR-0005
  (sessions/CSRF), ADR-0008 (integer money), ADR-0009 (ownership), ADR-0011 (SQLite dev profile)
- **Last updated:** 2026-12-27

---

## 1. Problem and objective

The current branch lost the customer dashboard that previously existed: `/bookings` and
`/account/profile` have no routes, the dashboard folders contain only `.gitkeep`, and the
FastAPI backend has no salon, service, availability, or booking tables/endpoints. As a result a
customer cannot open a dashboard after login/registration.

Objective: restore the previous customer dashboard UI and its exact typed API contract on the
current FastAPI + SQLite development stack, without building a new dashboard or unrelated
features.

## 2. Actors and permissions

| Actor | Allowed | Forbidden |
|---|---|---|
| Public visitor | Read published salons and active-service availability | Customer bookings, profile updates |
| Customer (any active authenticated account) | List own bookings, create bookings, cancel/reschedule own `confirmed` bookings, read/update own `full_name` and `phone` | Reading or modifying another customer's bookings; owner/admin APIs |
| Salon owner | Same customer rights for own bookings | Customer dashboard ownership bypass; other modules' owner endpoints are F-011 |
| Administrator | Existing admin APIs; may hold customer role | Bypassing booking ownership checks |

- Backend ownership rule: `booking.customer_user_id` must equal the authenticated user's id for
  every customer booking mutation, and every customer list query filters by that id.
- Guests receive `401 UNAUTHENTICATED`; authenticated non-owners of a booking receive
  `403 FORBIDDEN`.

## 3. User journeys

### Primary journey

1. A visitor registers or signs in and is redirected to `/bookings` (an administrator goes to
   `/admin`; a salon owner goes to `/owner/bookings`).
2. `/bookings` loads the customer's appointments with KPI stats and filter tabs.
3. The customer opens the new-booking flow, selects a published salon, active service, date, and
   an available slot, then submits `POST /api/v1/bookings` with an `Idempotency-Key`.
4. The customer opens `/account/profile`, edits `full_name`/`phone`, and saves.

### Alternative paths

- The customer reschedules or cancels an own `confirmed` booking.
- A safe `?redirect=` target is honoured after login when the role allows it.
- A retry with the same `Idempotency-Key` and identical payload returns the original booking.

### Failure paths

- A past/invalid/unavailable slot or an overlap (including buffer) returns
  `409 SLOT_UNAVAILABLE`.
- Reusing an idempotency key with a different payload returns `409 IDEMPOTENCY_KEY_REUSED`.
- Invalid service/salon returns `404 SERVICE_NOT_FOUND` / `404 SALON_NOT_FOUND`.
- Cancelling/rescheduling a non-confirmed booking returns `409 INVALID_STATE_TRANSITION`.
- Attempting to mutate another customer's booking returns `403 FORBIDDEN`.
- Missing/invalid CSRF returns `403 CSRF_INVALID` before any mutation.

## 4. Scope

### In scope

- Restore the previous `frontend/src/modules/customer-dashboard/` UI, `customer.ts` API wrapper,
  routes, labels, login/registration navigation, and Vitest coverage.
- Add `backend/migrations/versions/0004_dashboard_marketplace.py` creating `salons`, `services`,
  `working_hours`, `time_off`, `bookings`, `booking_events` without altering/deleting existing
  rows.
- Implement the dashboard endpoints in FastAPI matching `customer.ts`:
  - `GET /api/v1/salons`
  - `GET /api/v1/salons/{slug}/availability?service_id=&date=`
  - `GET /api/v1/bookings?scope=all|upcoming|past|cancelled`
  - `POST /api/v1/bookings` (`Idempotency-Key`)
  - `POST /api/v1/bookings/{id}/cancel`
  - `POST /api/v1/bookings/{id}/reschedule`
  - `PATCH /api/v1/account/profile`
- Add focused backend unit/integration tests and a local-only seed script for demonstration data.

### Out of scope

- New UI pages or features beyond the restored previous dashboard.
- Online payments, reviews, notifications, gallery/photos, email verification.
- Changing existing users, existing data, or the authentication contract.
- Rewriting or resetting the local database; commits/pushes.

### Non-goals

- Production deployment changes.
- Multi-staff capacity.

## 5. Functional requirements

- **FR-CUST-001:** Published salons and their active services shall be readable publicly.
- **FR-CUST-002:** Availability shall return future 30-minute slots in the salon timezone that
  finish inside working hours and do not overlap active bookings (`[start, occupied_end)`) or
  time-off intervals.
- **FR-CUST-003:** Booking creation shall validate salon/service/past/slot rules authoritatively
  in the transaction and return `201`.
- **FR-CUST-004:** A per-customer `Idempotency-Key` shall return the original booking on an
  identical retry and `409 IDEMPOTENCY_KEY_REUSED` for a different payload.
- **FR-CUST-005:** Booking creation/reschedule shall not double-book overlapping occupied
  intervals; conflicts return `409 SLOT_UNAVAILABLE`.
- **FR-CUST-006:** The customer list shall return `stats` and filtered `items`, each with preserved
  salon/service snapshots and event timeline.
- **FR-CUST-007:** Only the owning customer may cancel or reschedule a `confirmed` booking.
- **FR-CUST-008:** Cancellation/reschedule shall append immutable `booking_events`.
- **FR-CUST-009:** `PATCH /account/profile` shall update only `full_name`/`phone` for the current
  user with validation and return the safe user shape.

## 6. Business rules and invariants

- **BR-CUST-001:** Appointment instants are stored/exchanged in UTC; working hours use the
  salon's IANA timezone and `zoneinfo`; nonexistent DST local times are skipped, ambiguous times
  use `fold=0`.
- **BR-CUST-002:** Money is stored as integer minor units (`price_minor`) with currency `IRT`;
  no floating point.
- **BR-CUST-003:** Booking snapshots (`salon_name`, `salon_slug`, `salon_timezone`,
  `service_name`, `duration_minutes`, `buffer_after_minutes`, `price_minor`, `currency`) are
  immutable after creation; service edits never rewrite bookings.
- **BR-CUST-004:** Occupied intervals are half-open `[start_at, occupied_end_at)` and include
  `buffer_after_minutes`; touching endpoints do not overlap.
- **BR-CUST-005:** Booking writes lock the salon row (`SELECT ... FOR UPDATE`) before
  availability/overlap revalidation and insert; on PostgreSQL migration `0004` also installs a
  partial GiST exclusion constraint for confirmed bookings as defence in depth. SQLite provides
  only serialized local execution and is not concurrency evidence.
- **BR-CUST-006:** Only `confirmed` bookings can transition to
  `cancelled_by_customer`, `completed`, `no_show`, or `cancelled_by_owner`.
- **BR-CUST-007:** Booking IDs, profile fields, passwords, hashes, and session tokens are never
  exposed in another user's response.

## 7. UX and API behavior

- Restore Persian RTL UI for `/bookings` and `/account/profile`, including loading, empty,
  error/retry, success, toast, detail drawer, filters, create/reschedule flow, and cancellation.
- Router guards require authentication; guests are sent to `/login?redirect=...`.
- API uses the existing `{ "error": { code, message, fields, request_id } }` envelope.
- Successful booking create returns `201`; idempotent replay `200`; cancel/reschedule `200`;
  profile `200`; validation `422`; unauthenticated `401`; unauthorized `403`; conflicts `409`.

## 8. Data impact

- New tables only: `salons`, `services`, `working_hours`, `time_off`, `bookings`,
  `booking_events`; booking idempotency hashes are columns on `bookings`.
- Existing `users` rows (including phone column) and other tables are untouched.
- Rollback drops only the six new tables.

## 9. Security and privacy impact

- Session cookie authentication, CSRF on all state-changing requests, server-side ownership checks,
  strict request schemas (`extra="forbid"`), validation of UUIDs/instants/IANA timezones/phone/
  integer money, no secrets in responses or logs.
- Public endpoints expose only published salons and active services.

## 10. Edge cases

- Buffer extends occupied interval beyond service end; adjacent bookings allowed.
- Service duration/buffer/price changes after booking do not modify snapshots.
- Reschedule into own old interval is allowed; into another confirmed booking returns 409.
- Non-published salon or inactive service is not publicly/bookably available.
- Invalid `date`, malformed `start_at`, naive timestamps, past times, overlapping time-off.
- Empty profile patch is a no-op; clearing phone sets `null`.

## 11. Acceptance criteria

- Signing in as a customer redirects to `/bookings`; salon owner redirects to `/owner/bookings`;
  admin to `/admin`.
- The restored customer UI tests and new backend tests pass.
- The listed scenarios (create, idempotent retry/reuse, overlap, IDOR, cancel, reschedule,
  profile, availability) are covered by passing tests on SQLite.
- PostgreSQL concurrency/exclusion verification is explicitly reported as not run if PostgreSQL
  is unavailable.

## 12. Test strategy

- Unit: domain validation, timezone/DST slot calculation, half-open overlap, state helpers.
- Integration (SQLite via Alembic): full HTTP flows, auth/CSRF/ownership, idempotency, overlap,
  snapshot immutability, profile.
- Frontend: Vitest restored dashboard specs, router guard spec, login redirect spec; typecheck.
- Manual/live: run FastAPI + Vite, exercise registration/login/dashboard with real data; local
  demo seed script for owner salon sample data.

## 13. Open questions

- None blocking this approved limited restoration. Production PostgreSQL concurrency proof
  remains a follow-up and must not be inferred from SQLite.
