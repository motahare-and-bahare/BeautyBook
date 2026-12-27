# Feature Specification - [F-011] Salon Owner Dashboard

- **Status:** Approved (owner approval 2026-12-27, limited backend/DB scope)
- **Owner:** BeautyBook project owner / engineering agent
- **Task-List entry:** [F-011](../../../Task-List.md)
- **Module(s):** `salons`, `services`, `availability`, `bookings`, `owner-dashboard`
- **Related ADRs:** ADR-0003, ADR-0004, ADR-0008, ADR-0009, ADR-0011
- **Last updated:** 2026-12-27

---

## 1. Problem and objective

The previous salon owner dashboard (`/owner/bookings`, `/owner/salon`, `/owner/services`,
`/owner/availability`) is absent from the current branch and the FastAPI backend has no owner
marketplace endpoints. The owner account cannot open any management dashboard after login.

Objective: restore the previous owner dashboard UI and exact typed API contract on FastAPI + the
approved additive migration `0004`, without adding new product features.

## 2. Actors and permissions

| Actor | Allowed | Forbidden |
|---|---|---|
| Public visitor | None of the owner APIs | All `/owner/*` |
| Salon owner (`salon_owner` role, active session) | View/manage only the salon where `owner_user_id == currentUser.id`; manage its bookings/services/hours/time-off | Any other owner's salon data or bookings |
| Customer / admin without `salon_owner` role | Own customer/admin APIs | All `/owner/*` APIs (`403 FORBIDDEN`); UI `/forbidden` |
| Guest | Login | `401 UNAUTHENTICATED` on all `/owner/*` |

- The backend resolves the salon exclusively from the authenticated owner id; client-supplied
  `salon_id` is never trusted for ownership.
- Cross-owner resource ids return `403 FORBIDDEN` after existence is established, matching the
  previous API contract.

## 3. User journeys

### Primary journey

1. Active `salon_owner` signs in and is redirected to `/owner/bookings`.
2. Overview shows salon, KPI cards, status filters, search, booking detail drawer, and confirmed
   booking actions.
3. Owner edits salon profile/publishing (`/owner/salon`), creates/edits/toggles services
   (`/owner/services`), and edits 7-day hours plus time-off (`/owner/availability`).

### Alternative paths

- Invalid target transition returns `409 INVALID_STATE_TRANSITION`.
- Service updates do not rewrite existing booking snapshots.
- Time-off entries are sorted by start instant and deletable by id.

### Failure paths

- Missing role `403 FORBIDDEN`; missing session `401 UNAUTHENTICATED`; bad CSRF `403 CSRF_INVALID`.
- Owner with no salon record gets `404 SALON_NOT_FOUND`.
- Invalid fields (duration/buffer/price/salon/timezone/working hours/time range) return
  `422 VALIDATION_ERROR` with field messages.
- Cross-owner mutation returns `403 FORBIDDEN`; absent resource returns `404` with the resource
  error code.

## 4. Scope

### In scope

- Restore previous `frontend/src/modules/owner-dashboard/` UI, `owner.ts` wrapper, owner routes
  and tests.
- Implement owner endpoints matching `owner.ts` on FastAPI:
  - `GET /api/v1/owner/dashboard`
  - `GET /api/v1/owner/bookings?status=`
  - `POST /api/v1/owner/bookings/{id}/status`
  - `GET/PUT /api/v1/owner/salon`
  - `GET/POST /api/v1/owner/services`, `PATCH /api/v1/owner/services/{id}`
  - `GET /api/v1/owner/availability`, `PUT /api/v1/owner/working-hours`
  - `POST /api/v1/owner/time-off`, `DELETE /api/v1/owner/time-off/{id}`
- Shared additive migration `0004` and models (see F-010).
- Integration tests for owner isolation, transitions, validation, snapshot preservation.
- Local SQLite demo salon/owner data only via approved seed script.

### Out of scope

- Portfolio/photos, analytics exports, notifications, payments, multi-staff scheduling.
- Changing admin or customer contracts beyond shared booking views.
- Real owner application approval flow changes.

### Non-goals

- New dashboard pages or capabilities beyond the recovered UI.
- Production deployment changes.

## 5. Functional requirements

- **FR-OWN-001:** All owner endpoints require authenticated `salon_owner`; the salon is resolved
  by owner id.
- **FR-OWN-002:** Dashboard returns owner salon, stats (`today_bookings`, `upcoming_bookings`,
  `active_services`, `monthly_revenue_minor`) and counts for all five statuses.
- **FR-OWN-003:** Owner booking list returns only own salon bookings, optional status filter,
  sorted newest start first, with customer `{id, full_name, phone}` and events.
- **FR-OWN-004:** Status update accepts only `completed`, `no_show`, `cancelled_by_owner` from
  `confirmed`, appends event, sets cancellation reason for owner cancellation.
- **FR-OWN-005:** Owner salon profile is readable/updatable with validated name/description/city/
  address/phone/IANA timezone/publish flag.
- **FR-OWN-006:** Services can be listed (including inactive), created, and partially updated;
  `duration_minutes` integer 5..480, `buffer_after_minutes` 0..120, `price_minor` non-negative
  integer, currency `IRT`.
- **FR-OWN-007:** Availability returns 7 working-hour rules and sorted time-off; owner can replace
  all 7 unique weekday rules and validated `HH:MM` (open requires `end > start`).
- **FR-OWN-008:** Owner can create/delete own time-off entries with `end_at > start_at` in UTC.
- **FR-OWN-009:** Changing service/salon does not alter historical booking snapshots.

## 6. Business rules and invariants

- **BR-OWN-001:** Ownership is enforced server-side on every request; role alone is insufficient.
- **BR-OWN-002:** Service/salon validation mirrors DB constraints and the previous API contract;
  UTC instants and integer money only.
- **BR-OWN-003:** Timezone is a valid IANA identifier via `zoneinfo`; availability uses local
  working hours converted to UTC.
- **BR-OWN-004:** Time-off deletion is hard delete of the block only; bookings/history remain.
- **BR-OWN-005:** Booking transitions are append-only in `booking_events`; no silent status
  rewrite or snapshot update.

## 7. UX and API behavior

- Restore Persian RTL owner shell/pages with loading/empty/error/retry/toast/drawer/modal states.
- Router guard requires authentication + `salon_owner`; `/owner` redirects to `/owner/bookings`;
  unauthorized users reach `/forbidden`; guests reach login with redirect query.
- Status updates return the owner booking shape including customer; delete time-off returns `204`.
- Errors use the existing `{error:{code,message,fields,request_id}}` envelope.

## 8. Data impact

- Uses the six additive tables from migration `0004` (no separate schema changes).
- One owner may have at most one salon (unique constraint). Existing rows are not modified.
- Rollback drops only migration-0004 tables.

## 9. Security and privacy impact

- Customer contact data is returned only to the owner of the booking's salon.
- Strict schemas, CSRF on mutations, UUID checks, integer bounds, no secret logging.
- Cross-owner/IDOR attempts are denied server-side, not only in UI.

## 10. Edge cases

- Owner with no salon; non-owner role (including admin) accessing `/owner/*`.
- Deleting another owner's time-off; updating another salon's service/booking.
- Inactive service hidden publicly but still listed to its owner.
- Updating hours with duplicate/missing days, invalid times, or closed day with end <= start
  (closed day still must have valid HH:MM times; end comparison only enforced when open).
- Booking status update on already completed/cancelled booking.
- Invalid status target returns 422; wrong state returns 409.

## 11. Acceptance criteria

- Active salon owner signs in and is redirected to `/owner/bookings`; owner UI loads real data.
- Owner A cannot view or mutate Owner B's salon/services/hours/time-off/bookings.
- Customer/admin receives `403 FORBIDDEN` on owner APIs and `/forbidden` route.
- Service price/duration changes do not change existing booking snapshot values.
- All restored owner UI tests, router tests, and backend owner integration tests pass on SQLite.

## 12. Test strategy

- Unit: service/salon validation, working-hours/time-off validation, owner transition policy.
- Integration (SQLite): owner dashboard/bookings/status/salon/services/availability/time-off,
  permissions/CSRF, cross-owner 403, snapshot immutability.
- Frontend: restored `owner-dashboard.spec.ts`, `role-dashboards-router.spec.ts`; typecheck.
- Live: local seed data for one demo salon/owner; browser owner dashboard verification.
- PostgreSQL concurrency not claimed from SQLite.

## 13. Open questions

- None blocking the approved restoration. Production PostgreSQL concurrency proof remains a
  follow-up and is reported honestly.
