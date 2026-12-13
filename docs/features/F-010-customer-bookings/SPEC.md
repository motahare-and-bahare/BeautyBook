# F-010: Customer Dashboard and Appointment Management (`SPEC.md`)

- **Task ID:** F-010
- **Module:** `customer-dashboard` / `bookings`
- **Status:** In Progress
- **Date:** 2026-12-12
- **Depends on:** F-001 (Authentication), F-009 (Booking Core)

---

## 1. Problem & Objective

After signing in or registering, customers previously saw only a static confirmation card stating that the account dashboard was not yet implemented. Customers need a dedicated Persian RTL dashboard (`/bookings` and `/account/profile`) to view upcoming, past, and cancelled appointments, inspect booking snapshots, book new appointments with real slot availability, reschedule or cancel upcoming appointments, and manage their profile details.

## 2. Actors & Permissions

- **Customer (`customer` role or any active signed-in user):**
  - May view only their own bookings (`booking.customer_user_id === currentUser.id`).
  - May create bookings for published salons and active services.
  - May reschedule or cancel only their own `confirmed` bookings.
  - May view and update only their own `full_name` and `phone`.
- **Guest (unauthenticated):**
  - Redirected by router guard to `/login?redirect=/bookings` (or `/account/profile`).
  - Backend returns `401 UNAUTHENTICATED` on all `/api/v1/bookings*` and `/api/v1/account/profile` endpoints.
- **Other users (IDOR protection):**
  - Attempting to cancel or reschedule another user's booking returns `403 FORBIDDEN` without leaking booking details.

## 3. Functional Requirements

1. **Booking List & Filtering (`/bookings`):**
   - Display 4 KPI summary cards (`نوبت‌های پیشِ‌رو`, `تکمیل‌شده`, `لغوشده`, `مجموع هزینه`) using `tabular-nums`.
   - Segmented filter tabs (`همه`, `پیشِ‌رو`, `گذشته`, `لغوشده`) and live text search by salon or service name.
   - Display Persian status labels with color dot + text (no raw English enums, no pill capsules).
   - Display appointment start/end times in the salon's IANA timezone (`Asia/Tehran`) and price in integer Tomans.
2. **Booking Detail Drawer:**
   - Clicking a booking row opens an accessible `<aside role="dialog" aria-modal="true">` showing the preserved booking snapshot (salon name, service name, duration, buffer, price, timezone, status, notes, and event timeline).
3. **New Booking Flow:**
   - Modal/drawer allowing selection of published salon -> active service -> date -> available time slot fetched from `GET /api/v1/salons/:slug/availability`.
   - Sends `POST /api/v1/bookings` with `Idempotency-Key` header and `X-CSRF-Token`.
4. **Cancel & Reschedule:**
   - Confirmed upcoming bookings can be cancelled (`POST /api/v1/bookings/:id/cancel`) with an optional reason or rescheduled (`POST /api/v1/bookings/:id/reschedule`) to a valid free slot.
   - Server enforces half-open interval `[start_at, occupied_end_at)` non-overlap and returns `409 SLOT_UNAVAILABLE` on conflict.
5. **Customer Profile (`/account/profile`):**
   - View and edit `full_name` and `phone`, display roles and status in Persian, and sign out.

## 4. Business Rules & Invariants

- All appointment timestamps are stored and exchanged in UTC ISO-8601 (`Z`).
- Money is represented as integer minor units (Tomans `IRT`) — never floating point.
- Booking records store immutable snapshots of service name, duration, buffer, price, and salon name/timezone at creation time.
- Every state change appends an immutable event to `booking_events`.
- CSRF double-submit token is required on all `POST`/`PATCH`/`PUT`/`DELETE` requests.

## 5. Acceptance Criteria

- Signing in as `sara.mohammadi@example.com` redirects directly to `/bookings` and displays seeded appointments.
- Creating a booking with an `Idempotency-Key` prevents duplicate creation on retry and rejects overlapping slots with `409 SLOT_UNAVAILABLE`.
- Customer A cannot cancel or reschedule Customer B's booking (`403 FORBIDDEN`).
- Loading, empty, error/retry, and success toast states are implemented cleanly in Persian RTL.
