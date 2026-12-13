# F-011: Salon Owner Dashboard (`SPEC.md`)

- **Task ID:** F-011
- **Module:** `owner-dashboard` / `salons` / `services` / `availability` / `bookings`
- **Status:** In Progress
- **Date:** 2026-12-12
- **Depends on:** F-001 (Authentication), F-004..F-009

---

## 1. Problem & Objective

Active `salon_owner` accounts had no management panel after login and could not inspect incoming bookings, manage their salon profile, configure services and pricing, or define weekly working hours and time-off periods. This feature delivers the full Persian RTL Salon Owner dashboard under `/owner/*`.

## 2. Actors & Permissions

- **Salon Owner (`salon_owner` role, `status === 'active'`):**
  - Accesses `/owner/bookings`, `/owner/salon`, `/owner/services`, `/owner/availability`.
  - Backend derives the salon strictly from `owner_user_id === currentUser.id` (never trusts a client-supplied `salon_id`).
- **Customer / Admin without `salon_owner` role:**
  - Frontend router guard redirects to `/forbidden`.
  - Backend `requireOwnerMiddleware` returns `403 FORBIDDEN`.
- **Guest:**
  - Redirected to `/login?redirect=/owner/...`; backend returns `401 UNAUTHENTICATED`.

## 3. Functional Requirements

1. **Owner Overview & Bookings (`/owner/bookings`):**
   - 4 KPI summary cards (`نوبت‌های امروز`, `نوبت‌های پیشِ‌رو`, `خدمات فعال`, `درآمد ماه جاری`) with `tabular-nums`.
   - Status filter tabs (`همه`, `تأییدشده`, `تکمیل‌شده`, `لغوشده`, `عدم حضور`) and live search by customer name, phone, or service.
   - Booking detail drawer showing customer info, snapshot price/duration, and event history.
   - Action controls on `confirmed` bookings: `تکمیل نوبت` (`completed`), `عدم حضور` (`no_show`), and `لغو نوبت` (`cancelled_by_owner`).
2. **Salon Profile Management (`/owner/salon`):**
   - View and edit salon `name`, `description`, `city`, `address`, `phone`, `timezone`, and `is_published` visibility toggle.
   - Editing salon metadata never mutates historical booking snapshots.
3. **Services & Pricing Management (`/owner/services`):**
   - List all salon services (active and inactive), create a new service, edit an existing service, and toggle `is_active`.
   - Enforce positive integer `duration_minutes` (> 0) and non-negative integer `price_minor` & `buffer_after_minutes`.
4. **Working Hours & Time Off (`/owner/availability`):**
   - Configure 7-day weekly schedule (`Saturday..Friday` mapped to JS weekdays) with open/closed toggle and `HH:MM` start/end validation.
   - Create and delete time-off blocks (`start_at`, `end_at`, `title`) stored in UTC.

## 4. Acceptance Criteria

- Signing in as `negar.rezaei@example.com` redirects directly to `/owner/bookings`.
- Owner A cannot view or modify Owner B's salon, services, availability, or bookings.
- Changing a service price does not rewrite past or existing booking `price_minor_snapshot` values.
- Customers and non-owners receive `403 FORBIDDEN` on all `/api/v1/owner/*` routes and `/forbidden` in the UI.
