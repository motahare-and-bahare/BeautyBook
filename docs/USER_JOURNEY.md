# User Journey - BeautyBook

**Status:** Documentation baseline (target behavior plus current implementation notes)
**Date:** 2026-12-03
**Owner:** Bahareh
**Sources:** `docs/SRS.md` Sections 4 and 13, `docs/ARCHITECTURE.md` Section 11,
`docs/features/F-001-authentication/SPEC.md`, and `Task-List.md`

---

## 1. Purpose and scope

This document narrates the complete customer journey from the first page view to a confirmed
appointment. It also covers the salon-owner and administrator steps that must happen before a salon
can be booked, because those steps gate the customer journey.

It is a **product and QA reference**, not a replacement for a feature specification. Exact request
and response contracts belong in each feature `SPEC.md`. This document shows the order of events,
the decisions at each step, and the failure paths that must not be lost.

Two labels are used throughout:

- **Target** - the agreed behavior for the completed product.
- **Today** - what the current `banaie` working tree actually implements.

> **Current state in one sentence:** the repository contains the F-001 authentication slice
> (customer registration, login, `/auth/me`, CSRF, cookie sessions) and the F-019 Persian/RTL
> authentication screens. Salon profiles, services, availability, booking, dashboards,
> administration, and browser end-to-end tests are **not** implemented in this working tree. See
> Section 9 for the evidence.

---

## 2. Actors

| Actor | Can do | Cannot do |
|---|---|---|
| Public visitor | Browse published salons, services, prices, photos, and advertised availability. Register as a customer or apply as a salon owner. | Read another person's data; book without satisfying the account decision; choose a role. |
| Customer | Manage their own profile and bookings; book, view, cancel, and (when policy allows) reschedule. | Read or change another customer's bookings; access owner or administrator data. |
| Prospective salon owner (`pending_approval`) | Submit one owner application and read the pending notice after a correct-password login attempt. | Sign in, receive a session, hold the `salon_owner` role, or reach a dashboard. |
| Salon owner | Manage only their own salon, services, photos, working hours, time off, and that salon's bookings. | Read or change another salon's data; access administrator endpoints. |
| Administrator | Review owner applications, manage users and salons, suspend salons, inspect audit records. | Be created through public registration; act without an explicit permission check and audit event. |

The three roles have three separate trust paths. There is no public "I am an admin" or "I am an
owner" selector. See ADR-0010.

---

## 3. Preconditions for a bookable salon

A salon appears in the customer journey only when all of the following are true:

1. The salon exists and its status is `published` (not `draft`, `pending_review`, or `suspended`).
2. The selected service belongs to that salon, is active, and has a positive duration.
3. The salon has valid weekly working hours in its IANA timezone.
4. The requested interval does not overlap time off or an active booking.
5. The requested start satisfies the minimum-notice and booking-horizon rules.
6. The occupied interval (service duration plus buffers) fits inside a working interval.
7. The customer is authenticated, unless the guest-booking decision is explicitly enabled.

The availability shown in the browser is **advisory**. The booking command revalidates all of the
above inside the authoritative database transaction.

---

## 4. Journey map

| # | Stage | Target entry point | Indicative API | Backlog | Today |
|---|---|---|---|---|---|
| 0 | Entry | `/` | Public read | F-008 | `/` redirects to `/login` |
| 1 | Discovery | `/salons?city=...` | `GET /api/v1/salons` | F-008 | Not implemented |
| 2 | Salon profile | `/salons/{slug}` | `GET /api/v1/salons/{slug}` | F-004, F-006 | Not implemented |
| 3 | Service selection | `/salons/{slug}/services` | `GET /api/v1/salons/{slug}/services` | F-005 | Not implemented |
| 4 | Slot selection | `/salons/{slug}/book` | `GET /api/v1/salons/{slug}/availability` | F-007 | Not implemented |
| 5 | Authentication gate | `/login?redirect=...` or `/register` | `POST /api/v1/auth/login`, `POST /api/v1/auth/register/customer` | F-001 | Implemented |
| 6 | Booking summary | In-page review step | No write yet; client builds the summary | F-009 | Not implemented |
| 7 | Confirm | `POST /api/v1/bookings` | Booking command with `Idempotency-Key` | F-009 | Not implemented |
| 8 | Confirmation | `/bookings/{id}` | `GET /api/v1/bookings/{id}` | F-009 | Not implemented |
| 9 | Manage | `/account/bookings` | `GET /api/v1/bookings`, `POST /api/v1/bookings/{id}/cancel` | F-010, F-012 | Not implemented |

API paths are indicative. The exact contracts, status codes, and schemas are fixed in the relevant
feature `SPEC.md` before implementation.

---

## 5. Detailed customer journey

### 5.1 Stage 0 - Entry

**Target**

1. The customer opens BeautyBook in a browser.
2. The page loads without requiring an account and shows a public entry point: search, a list of
   published salons, or a clear "find a salon" call to action.
3. The document is Persian and right to left (`lang="fa" dir="rtl"`), matching the existing
   authentication screens.
4. No personal data, draft salon, or unpublished salon is exposed.

**Today**

- The Vue router has exactly three routes: `/` redirects to `/login`, `/login`, and `/register`.
- There is no public landing page, search page, or salon list.
- The Persian/RTL document settings are in place (`frontend/index.html`).

**Exit condition:** the customer can start discovery without an account.

---

### 5.2 Stage 1 - Discovery

**Target**

1. The customer searches or browses published salons by name, city, or service.
2. Filters may include city, service category, price range, and advertised availability.
3. Results are paginated and ordered predictably.
4. A draft, suspended, or unpublished salon never appears.
5. Each result card shows the salon name, city, cover image (when available), a short description,
   and a representative price range.

**Today**

- Not implemented. This is F-008, which depends on F-004 and F-005.
- There is no salon table, salon endpoint, or discovery UI.

**Failure paths**

- No results: show an empty state with a way to clear filters.
- Invalid filter values: keep the user's safe input and show a field-level explanation.
- A salon becomes unpublished while the list is open: the detail page must reject the request
  rather than show stale private data.

---

### 5.3 Stage 2 - Salon profile

**Target**

1. The customer opens `/salons/{slug}`.
2. The page shows the salon name, description, address, public contact details, IANA timezone,
   photos, active services, and weekly working hours.
3. Only a published, non-suspended salon is readable by the public.
4. The cover photo and gallery are served through a controlled origin or endpoint. File contents,
   not just extensions, were validated at upload time.
5. The page states the salon's timezone explicitly so the customer understands local times.

**Today**

- Not implemented. The `salons` and `portfolio` modules do not exist yet (F-004 and F-006).
- A public request for an unpublished slug must eventually return `404` or a stable "not available"
  error, not the draft content.

---

### 5.4 Stage 3 - Service selection

**Target**

1. The customer selects an active service from the salon profile.
2. The card shows the service name, duration, price in the salon's currency, and any description.
3. The price is displayed from integer minor units, for example `4500` + `EUR` renders as
   `€45.00`. No floating-point money is used anywhere.
4. Buffers are not shown as service duration, but they are included when availability is computed.
5. The customer can change the service without losing the selected salon.

**Today**

- Not implemented. This is F-005.

---

### 5.5 Stage 4 - Slot selection

**Target**

1. The customer chooses a date range and sees available start times.
2. The page states the salon timezone and, when different, the customer's display timezone.
3. Each slot is generated from the salon's local working hours at the configured slot step.
4. The occupied interval uses half-open intervals `[start, end)`: a booking ending at 14:45 does
   not conflict with one starting at 14:45.
5. The calculation includes service duration, pre/post buffers, time off, active bookings, minimum
   notice, booking horizon, and the "fits inside working hours" rule.
6. Nonexistent local times during a spring-forward transition are skipped. Ambiguous local times
   during a fall-back transition use the first occurrence (`fold=0`) until another policy is
   approved.
7. The availability response is treated as advisory; the booking command revalidates it.

**Worked example**

| Item | Value |
|---|---|
| Salon timezone | `Europe/Berlin` |
| Local date | 2026-12-10 (CET, UTC+1) |
| Service | 45 minutes, `4500` minor units, `EUR` |
| Post buffer | 10 minutes |
| Local start | 14:00 |
| UTC start | `2026-12-10T13:00:00Z` |
| Service end | `2026-12-10T13:45:00Z` |
| Blocked until | `2026-12-10T13:55:00Z` |
| Occupied interval | `[13:00Z, 13:55Z)` |

**DST examples**

- `Europe/Berlin`, 2026-03-29: local 02:00 jumps to 03:00. A local 02:30 start is nonexistent and
  must not be offered.
- `Europe/Berlin`, 2026-10-25: local 03:00 falls back to 02:00. A local 02:30 start occurs twice;
  the first occurrence is `00:30Z` and is the documented default (`fold=0`).

**Today**

- Not implemented. This is F-007.
- There is no working-hours table, time-off table, availability endpoint, or timezone conversion
  code in the current tree.

---

### 5.6 Stage 5 - Authentication gate

**Target**

1. When the customer selects a slot, the booking flow checks whether a valid session exists.
2. If not signed in, the customer is sent to `/login` with a safe local return path, for example
   `/login?redirect=/salons/rose-studio/book?service=...`.
3. A new customer can register at `/register` and then return to the same booking context.
4. After authentication, the slot is rechecked because time has passed.
5. The backend, not the frontend, decides whether the session is valid and whether the customer may
   book.
6. The session token stays in an `HttpOnly` cookie. The CSRF token is kept in memory and echoed in
   the `X-CSRF-Token` header. Neither token is written to `localStorage` or `sessionStorage`.

**Guest booking**

The SRS leaves guest booking open (`docs/SRS.md` Section 13, decision 1). This document assumes
**account required** for the first release because F-001 already delivers customer accounts. If the
project owner enables guest booking, a guest identity, abuse prevention, and a "claim this booking"
flow must be specified before F-009 is Ready.

**Today**

- Customer registration and login are implemented end to end:
  - `POST /api/v1/auth/register/customer` creates an active customer, the `customer` role, and a
    session in one transaction.
  - `POST /api/v1/auth/login` verifies Argon2id, handles pending/rejected/suspended accounts, and
    rotates the current session.
  - `GET /api/v1/auth/me` returns the signed-in user with database-backed roles.
  - CSRF double-submit protection is implemented on state-changing requests.
- The frontend shows a Persian success panel after login or registration but does **not** redirect
  to a dashboard or booking flow. There is no auth store and no `/auth/me` bootstrap in the current
  frontend.
- `POST /api/v1/auth/logout` is not implemented.
- There is no owner registration endpoint, administrator review endpoint, or role-grant endpoint
  in the current tree, even though the F-001 SPEC defines them.

**Failure paths**

- Wrong email or password: one generic `401 INVALID_CREDENTIALS` message. Do not reveal whether the
  email exists.
- Correct password but pending application: `403 ACCOUNT_PENDING_APPROVAL`; explain that approval is
  still required.
- Rejected or suspended account: `403 ACCOUNT_REJECTED` or `403 ACCOUNT_SUSPENDED`.
- Expired or revoked session: `401 UNAUTHENTICATED`; send the customer to login with a safe
  `redirect` path.
- CSRF missing or stale: `403 CSRF_INVALID`; the client refreshes the token and retries once.
- Network failure: show a retryable message and never claim the account or booking was created.

---

### 5.7 Stage 6 - Booking summary

**Target**

1. Before the final confirmation, the customer sees one summary containing:
   - salon name and public address,
   - service name and duration,
   - start and end instants in UTC plus local display values,
   - the salon's IANA timezone and the display timezone,
   - price in integer minor units rendered in the salon's currency,
   - the applicable cancellation policy,
   - an optional customer note,
   - the account email that will receive the confirmation.
2. The summary is built from server data, not from client-computed prices.
3. The client generates one idempotency key for this booking attempt and reuses it on retries.
4. The customer explicitly confirms; the button is disabled while the request is in flight to
   prevent a double submission.

**Today**

- Not implemented. There is no booking summary, quote, or booking form.

---

### 5.8 Stage 7 - Confirmation (the authoritative write)

**Target**

1. The client sends `POST /api/v1/bookings` with the session cookie, the CSRF header, the selected
   service and start, the optional note, and an `Idempotency-Key` header.
2. The backend authenticates the customer and validates the request schema.
3. Inside one transaction, the backend:
   - loads the published salon and active service,
   - resolves the salon timezone and policy,
   - validates the slot grid, working hours, time off, minimum notice, horizon, and buffer fit,
   - computes `start_at`, `end_at`, `blocked_from`, and `blocked_until` in UTC,
   - inserts the booking with snapshots of the service name, duration, price, currency, salon
     timezone, and cancellation policy,
   - inserts a `booking_event`,
   - inserts an outbox message for the confirmation email,
   - commits.
4. PostgreSQL's exclusion constraint over `(salon_id, tstzrange(blocked_from, blocked_until, '[)'))`
   is the final protection against two customers booking the same interval. An application-level
   "SELECT then INSERT" is not sufficient.
5. A conflict is translated into `409 SLOT_UNAVAILABLE`. The frontend refreshes the slots and
   keeps the salon and service context.
6. The same idempotency key with the same request returns the original booking, not a duplicate.
   The same key with a different request returns `409 IDEMPOTENCY_KEY_REUSED`.
7. No email, storage, or payment network call happens while the transaction or row lock is held.

**Booking status**

- Instant confirmation creates `CONFIRMED` directly.
- If approval mode is enabled, the booking is created as `PENDING_CONFIRMATION`, blocks the
  interval until it expires, and the owner confirms or rejects it. The booking mode is still an
  open product decision (`docs/SRS.md` Section 13, decision 3).

**Today**

- Not implemented. There is no booking table, booking service, exclusion constraint, or booking
  endpoint. ADR-0003 remains `Proposed` and must be finalized before F-009.

---

### 5.9 Stage 8 - Confirmation screen

**Target**

1. The customer sees a confirmation with a booking reference, status, salon, service, local start
   and end time, timezone, price, and cancellation policy.
2. The booking appears in the customer dashboard immediately.
3. An email confirmation is delivered asynchronously from the outbox. Email failure never
   invalidates the booking.
4. If approval is required, the screen explains that the appointment is pending owner confirmation
   and what happens next.

**Today**

- Not implemented. No booking confirmation screen, dashboard, or email outbox exists.

---

### 5.10 Stage 9 - Manage the booking

**Target**

1. The customer opens "My bookings" and sees upcoming and past bookings with status and local time.
2. The customer can open one booking and see the service snapshot, price, salon contact details,
   policy, and history.
3. The customer may cancel within the allowed window. The backend validates the cutoff, updates the
   booking transactionally, frees the interval, records a `booking_event`, and notifies the salon.
4. The customer may reschedule only when policy allows it. The new slot is revalidated exactly like a
   new booking; if it is taken, the original booking stays unchanged.
5. Cancelled, completed, and no-show bookings are terminal and cannot be made active again in the
   MVP.
6. A customer can never read or modify another customer's booking. Ownership is checked on the
   server for every request.

**Today**

- Not implemented. The customer dashboard is F-010; cancellation and rescheduling are F-012.

---

## 6. Failure and edge paths

| Situation | Required behavior | What the customer sees |
|---|---|---|
| Slot taken between display and confirm | Return `409 SLOT_UNAVAILABLE`; do not create a second active booking; refresh slots. | A clear conflict message and alternative times. |
| Network loss after submit | Retry with the same idempotency key; return the original booking. | One booking, not two. |
| Same idempotency key, different payload | Return `409 IDEMPOTENCY_KEY_REUSED`; change nothing. | Ask the customer to start a new attempt. |
| Session expired mid-flow | Return `401 UNAUTHENTICATED`; send to login with a safe local return path. | Login screen, then return to the booking context. |
| CSRF token missing or stale | Return `403 CSRF_INVALID`; refresh the token and retry once. | A short "security token expired" message if the retry also fails. |
| Salon unpublished or suspended | Stop the flow with a stable "not available" error. | The salon is not accepting appointments. |
| Service deactivated during the flow | Reject the booking; do not silently substitute another service. | Choose another service. |
| Price changed between display and confirm | Use the authoritative server price in the snapshot; require the customer to confirm any changed total. | Updated total before the final confirmation. |
| Working hours changed after the slot was shown | Revalidate inside the transaction; reject if the interval no longer fits. | A conflict message and refreshed availability. |
| DST spring-forward gap | Do not generate or accept a nonexistent local time. | The slot is not offered. |
| DST fall-back overlap | Use the documented first occurrence (`fold=0`). | One unambiguous local time, with the UTC instant stored. |
| Too many login or booking attempts | Rate-limit with `429` (F-003/F-018). | A short wait-and-retry message. |
| Pending owner tries to sign in | Return `403 ACCOUNT_PENDING_APPROVAL` after the password is verified. | "Your application is still under review." |
| Customer calls an owner/admin endpoint | Return `403 FORBIDDEN` or `404` without leaking whether the resource exists. | No private data. |
| Owner reads another salon's booking | Deny on the server, not only in the UI. | Forbidden or not found. |

---

## 7. Salon-owner journey (the gate before a salon can be booked)

1. The visitor opens `/register/owner` and enters personal details plus basic salon information:
   salon name, city, phone, IANA timezone, ISO 4217 currency, and an optional description.
2. The backend creates a `pending_approval` account and a `pending` owner application in one
   transaction. It creates **no session** and grants **no `salon_owner` role**.
3. The visitor sees a clear "application received, waiting for administrator approval" screen. They
   are not signed in.
4. An administrator reviews the application and approves or rejects it with a reason.
5. Approval atomically sets the application to `approved`, the account to `active`, grants the
   `salon_owner` role, and records the reviewer and timestamp. Rejection records the reason and
   grants no role.
6. The approved owner signs in, completes the salon profile, adds services, working hours, time off,
   and photos, previews the public page, and publishes the salon.
7. **Approval unlocks the dashboard. It does not publish the salon.** A published salon is what
   makes the customer journey possible.
8. The owner then receives and manages that salon's appointments.

**Today**

- Customer registration and login are implemented.
- There is no `/register/owner` route, no owner application endpoint, no administrator review
  endpoint, and no owner dashboard. The backend `identity` router currently exposes only
  `/auth/csrf`, `/auth/register/customer`, `/auth/login`, and `/auth/me`.
- `backend/app/cli.py` is a placeholder: the `create-admin` command described in the F-001 SPEC is
  not implemented.

---

## 8. Administrator journey

1. The first administrator is created out of band by an operator with database access. There is no
   public administrator signup.
2. The administrator signs in and opens the owner-application review queue.
3. The administrator approves or rejects applications with a reason. Every decision is authorized,
   audited, and protected against double review.
4. The administrator can later manage users and salons, suspend a salon, inspect bookings for
   support, and review audit records.

**Today**

- There is no administrator dashboard, review queue, role-grant endpoint, audit table, or CLI
  bootstrap command in this working tree. The claim that an admin dashboard and automated tests are
  complete does not match this branch; see Section 9.

---

## 9. Current implementation status

This matrix is intentionally conservative. It describes what can be demonstrated from the files in
this working tree, not what the roadmap plans.

| Capability | Backend | Frontend | Status |
|---|---|---|---|
| Customer registration | `POST /api/v1/auth/register/customer` | `/register` form, Persian, success panel | Implemented |
| Customer login | `POST /api/v1/auth/login` | `/login` form, Persian, status-aware errors | Implemented |
| Current user | `GET /api/v1/auth/me` | Not wired on startup; no auth store | Backend only |
| CSRF | `GET /api/v1/auth/csrf` + header check | Typed client bootstraps and retries once | Implemented |
| Session cookies | HttpOnly, SameSite=Lax, Secure in production | Not readable by JavaScript | Implemented |
| Logout | Not implemented | No logout control | Missing |
| Owner application | No endpoint | No `/register/owner` page | Missing |
| Administrator review | No endpoint | No admin page | Missing |
| Administrator bootstrap | `cli.py` placeholder | Not applicable | Missing |
| Salon profile | No `salons` module | No public salon page | Missing |
| Services and pricing | No `services` module | No service UI | Missing |
| Photos and portfolio | No `portfolio` module | No upload or gallery | Missing |
| Working hours and time off | No `availability` module | No hours UI | Missing |
| Availability slots | No endpoint | No slot picker | Missing |
| Booking | No `bookings` module | No summary or confirmation | Missing |
| Customer dashboard | No endpoints | No `/account` or `/bookings` page | Missing |
| Owner dashboard | No endpoints | No owner page | Missing |
| Notifications / outbox | No module | Not applicable | Missing |
| Browser end-to-end tests | Not configured | Not configured | Missing |
| Backend unit/integration tests | `backend/tests/unit`, `integration`, `concurrency` exist | Not applicable | Present for implemented slices |
| Frontend unit tests | Not applicable | `frontend/tests/unit` | Present for implemented slices |

**What this means for the journey:** the only part of the target journey that can be exercised end
to end today is the authentication gate (register, login, and the backend `/auth/me`). Discovery,
salon pages, availability, booking, and dashboards must be built in F-004 through F-012 before this
document's booking stages can be demonstrated.

---

## 10. QA acceptance scenarios (target behavior)

These scenarios are written for the feature tests that will be added with F-004 through F-012. They
are **not** currently automated.

1. **Public browsing:** Given a published salon with an active service, when a visitor opens the
   salon page, then the service, price, duration, timezone, and working hours are visible without
   signing in.
2. **Private salon hidden:** Given a draft or suspended salon, when a visitor requests its public
   slug, then the response does not reveal its profile or services.
3. **Authentication gate:** Given a visitor selects a slot, when they are not signed in, then they
   are sent to `/login` with a safe local return path and returned to the same booking context after
   signing in.
4. **Successful booking:** Given a free slot and a signed-in customer, when they confirm with a
   valid idempotency key, then one `CONFIRMED` booking is created with the correct UTC instants,
   price snapshot, currency, salon timezone, and policy snapshot.
5. **Double-booking race:** Given two customers confirm the same occupied interval at the same
   time, when both requests reach PostgreSQL, then exactly one booking is created and the other
   receives `409 SLOT_UNAVAILABLE`; only one active booking exists.
6. **Idempotent retry:** Given a booking request succeeded but the response was lost, when the
   client retries with the same idempotency key and payload, then the original booking is returned
   and no second booking is created.
7. **Slot disappears:** Given a slot becomes unavailable after it was displayed, when the customer
   confirms, then the UI shows a conflict, refreshes availability, and keeps the salon and service
   context.
8. **DST correctness:** Given a spring-forward date, when availability is requested, then
   nonexistent local times are absent; given a fall-back date, then the ambiguous local time maps to
   the first occurrence and the stored UTC instant is unambiguous.
9. **Tenant isolation:** Given owner A and owner B, when owner A requests owner B's salon or
   bookings, then the server denies the request; the UI is not the only protection.
10. **Customer isolation:** Given customer A and customer B, when A requests B's booking, then the
    server denies the request and returns no private data.
11. **Cancellation cutoff:** Given a booking outside the allowed cancellation window, when the
    customer cancels, then the request is rejected with a policy explanation and the booking stays
    active; inside the window, cancellation succeeds and frees the interval exactly once.
12. **Owner approval gate:** Given a pending owner application, when the applicant tries to sign in,
    then login is refused with `ACCOUNT_PENDING_APPROVAL`; after approval, sign-in succeeds and the
    salon is still unpublished until the owner explicitly publishes it.

---

## 11. Open product decisions that affect this journey

| Decision | SRS reference | Working assumption in this document | Impact if changed |
|---|---|---|---|
| Guest booking | Section 13, decision 1 | Account required | Adds guest identity, claim flow, abuse prevention, and a different auth step. |
| Booking mode | Section 13, decision 3 | Instant confirmation | Adds `PENDING_CONFIRMATION`, owner approval/rejection, and expiry notifications. |
| Capacity | Section 13, decision 5 | One active booking per salon at a time | Requires staff/resource modeling and a different overlap constraint. |
| Cancellation policy | Section 13, decision 7 | Policy is defined per salon and snapshotted at booking | Changes Stage 9 and the notification content. |
| Booking rules | Section 13, decision 8 | Slot step, minimum notice, horizon, and pending expiry are configurable | Changes availability and the booking validation. |
| Deposit or payment | Section 13, decision 9 | No deposit in the first release | Adds a payment step between summary and confirmation. |
| Product language | Section 13, decision 15 | Auth screens are Persian (F-019); the rest is undecided | A language decision affects every screen and error message. |
| Existing customer applying as owner | F-001 SPEC, Section 3.2 | Not supported yet | Adds a second owner-application path and duplicate-email handling. |

---

## 12. Related documents

- `docs/SRS.md` - approved requirements baseline and user journeys.
- `docs/ARCHITECTURE.md` - module boundaries, time model, booking transaction, and concurrency.
- `docs/features/F-001-authentication/SPEC.md` - implemented authentication slice and its deferred
  security controls.
- `docs/adr/0003-booking-concurrency.md` - proposed exclusion-constraint design (must be finalized
  before F-009).
- `docs/adr/0004-timezone-model.md` - UTC instants and IANA timezones.
- `docs/adr/0010-role-assignment.md` - three registration trust paths.
- `Task-List.md` - delivery queue and current status.
