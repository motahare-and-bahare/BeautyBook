# ماتریس نقش‌ها، دسترسی‌ها و تخصیص نقش BeautyBook (`Role & Permission Matrix`)

- **پروژه:** BeautyBook — پلتفرم رزرو آنلاین سالن‌های زیبایی
- **منابع مرجع:** `server.ts`، `frontend/src/router/index.ts`، `frontend/src/router/access.ts`، `docs/SRS.md`، `docs/ARCHITECTURE.md` (§۹) و `docs/adr/0009`, `0010`
- **تاریخ:** 2026-12-12

---

## ۱. تعریف نقش‌ها و وضعیت‌های حساب

در کد پروژه (`server.ts` و `frontend/src/modules/auth/labels.ts`) نقش‌ها و وضعیت‌های حساب به‌صورت زیر تعریف و به فارسی نگاشت شده‌اند:

### ۱.۱ نقش‌ها (`Role`)
| کلید انگلیسی (API) | برچسب فارسی (UI) | توضیح کاربردی |
|---|---|---|
| `customer` | مشتری | نقش پایه برای رزرو نوبت، مشاهده تاریخچه و مدیریت رزروهای شخصی |
| `salon_owner` | سالن‌دار | مدیریت سالن اختصاصی، خدمات، تقویم کاری، تصاویر و نوبت‌های همان سالن |
| `admin` | مدیر | نظارت بر کاربران، بررسی درخواست‌های سالن‌داری، مدیریت سالن‌ها، تنظیمات و ممیزی |

### ۱.۲ وضعیت‌های حساب (`UserStatus`) و اثر آن‌ها در احراز هویت
| وضعیت (`status`) | برچسب فارسی | نتیجه ورود با رمز صحیح (`POST /api/v1/auth/login`) | نتیجه ورود با رمز غلط / ایمیل ناموجود | وضعیت سشن‌های قبلی (`/auth/me`) |
|---|---|---|---|---|
| `active` | فعال | `200 OK` + صدور سشن `HttpOnly` و چرخش CSRF | `401 INVALID_CREDENTIALS` | معتبر |
| `pending_approval` | در انتظار تأیید | `403 ACCOUNT_PENDING_APPROVAL` | `401 INVALID_CREDENTIALS` | باطل (`401 UNAUTHENTICATED`) |
| `rejected` | رد شده | `403 ACCOUNT_REJECTED` | `401 INVALID_CREDENTIALS` | باطل (`401 UNAUTHENTICATED`) |
| `suspended` | تعلیق‌شده | `403 ACCOUNT_SUSPENDED` | `401 INVALID_CREDENTIALS` | باطل (`401 UNAUTHENTICATED`) |

> **حفاظت در برابر Enumeration:** بک‌اند در `POST /api/v1/auth/login` ابتدا رمز عبور را (حتی برای ایمیل ناموجود با `dummyHash`) بررسی می‌کند تا پاسخ `403` مربوط به وضعیت حساب فقط پس از اثبات دانستن رمز صحیح برگردانده شود.

---

## ۲. سیاست تخصیص نقش به کاربران (`Role Assignment Policy — ADR-0010`)

BeautyBook به جای فرم ثبت‌نام واحد با انتخابگر نقش، از **سه مسیر اعتماد مجزا** استفاده می‌کند:

1. **مسیر ۱ — ثبت‌نام مشتری (`/register` -> `POST /api/v1/auth/register/customer`):**
   - به‌صورت خودکار کاربر را با `status = 'active'` و نقش `['customer']` ایجاد و سشن صادر می‌کند.
2. **مسیر ۲ — درخواست سالن‌دار (`/register/owner` -> `POST /api/v1/auth/register/owner` — هدف `F-001`):**
   - یک حساب با `status = 'pending_approval'` و نقش پایه `['customer']` به همراه یک ردیف `pending` در `owner_applications` ایجاد می‌کند.
   - **هیچ سشنی ساخته نمی‌شود و نقش `salon_owner` داده نمی‌شود** تا زمانی که مدیر درخواست را تأیید کند.
   - در زمان تأیید مدیر، در یک تراکنش اتمی وضعیت حساب به `active` تغییر یافته و نقش `salon_owner` به `user_roles` افزوده می‌شود (`['salon_owner', 'customer']`).
3. **مسیر ۳ — ایجاد و اعطای نقش مدیر (Admin Provisioning):**
   - **هیچ مسیر عمومی HTTP برای ثبت‌نام مدیر وجود ندارد.**
   - **اولین مدیر:** فقط از طریق دستور CLI سمت سرور (`python -m app.cli create-admin`) یا تنظیمات ایمن Seed در استقرار.
   - **مدیران بعدی:** فقط توسط یک مدیر احراز هویت‌شده از طریق اندپوینت اختصاصی `POST /api/v1/admin/users/{id}/roles` (برای کاربران `active` با ثبت Audit Log).
4. **قواعد امنیتی تخصیص نقش:**
   - **نقش‌های جمع‌شونده (`Additive Roles`):** یک کاربر می‌تواند چند نقش را هم‌زمان داشته باشد (مثلاً `['admin', 'customer']` یا `['salon_owner', 'customer']`).
   - **جلوگیری از Mass Assignment:** تابع `rejectExtraFields` در `server.ts` ارسال هرگونه فیلد اضافی مانند `roles`, `status` یا `id` را در درخواست‌های ثبت‌نام و ورود با `422 VALIDATION_ERROR` رد می‌کند.
   - **محافظت از آخرین مدیر (`BR-AUTH-014`):** سلب نقش `admin` در فاز `F-014` طوری محدود می‌شود که هیچ‌گاه آخرین مدیر فعال سامانه حذف نشود.

---

## ۳. ماتریس دسترسی صفحات فرانت‌اند (`Router & UI Guards`)

منطق تصمیم‌گیری در `frontend/src/router/access.ts` (`resolveAccess`) و اجرای آن در `frontend/src/router/index.ts`:

> **نکته کلیدی:** گاردهای فرانت‌اند صرفاً برای تجربه کاربری (UX) هستند؛ **تصمیم امنیتی قطعی در بک‌اند** روی هر درخواست با خواندن سشن و نقش‌های کاربر اعمال می‌شود.

| مسیر UI | نام Route | وضعیت فعلی | بازدیدکننده مهمان | مشتری (`customer`) | سالن‌دار (`salon_owner`) | مدیر (`admin`) |
|---|---|---|---|---|---|---|
| `/` | - | فعال | ریدایرکت به `/login` | ریدایرکت به `/login` | ریدایرکت به `/login` | ریدایرکت به `/login` |
| `/login` | `login` | فعال | فرم ورود | هدایت خودکار به `/bookings` | هدایت خودکار به `/owner/bookings` | هدایت خودکار به `/admin` |
| `/register` | `register` | فعال | فرم ثبت‌نام مشتری | مجاز + لینک به `/bookings` | مجاز | مجاز |
| `/bookings` | `customer-bookings` | فعال | `/login?redirect=/bookings` | مجاز (نوبت‌های خود + رزرو) | مجاز (نوبت‌های شخصی) | مجاز (نوبت‌های شخصی) |
| `/account/profile` | `account-profile` | فعال | `/login?redirect=/account/profile` | مجاز (ویرایش پروفایل خود) | مجاز (ویرایش پروفایل خود) | مجاز (ویرایش پروفایل خود) |
| `/owner` | - | فعال | `/login?redirect=/owner` | `/forbidden` | ریدایرکت به `/owner/bookings` | `/forbidden` (مگر داشتن نقش `salon_owner`) |
| `/owner/bookings` | `owner-bookings` | فعال | `/login?redirect=/owner/bookings` | `/forbidden` | مجاز (فقط نوبت‌های سالن خود) | `/forbidden` (مگر داشتن نقش `salon_owner`) |
| `/owner/salon` | `owner-salon` | فعال | `/login?redirect=/owner/salon` | `/forbidden` | مجاز (پروفایل سالن خود) | `/forbidden` (مگر داشتن نقش `salon_owner`) |
| `/owner/services` | `owner-services` | فعال | `/login?redirect=/owner/services` | `/forbidden` | مجاز (خدمات سالن خود) | `/forbidden` (مگر داشتن نقش `salon_owner`) |
| `/owner/availability` | `owner-availability` | فعال | `/login?redirect=/owner/availability` | `/forbidden` | مجاز (ساعات کاری و مرخصی) | `/forbidden` (مگر داشتن نقش `salon_owner`) |
| `/forbidden` | `forbidden` | فعال | صفحه خطای `۴۰۳` | صفحه خطای `۴۰۳` | صفحه خطای `۴۰۳` | صفحه خطای `۴۰۳` |
| `/admin` | `admin-dashboard` | فعال | `/login?redirect=/admin` | `/forbidden` | `/forbidden` | مجاز (داشبورد آمار) |
| `/admin/users` | `admin-users` | فعال | `/login?redirect=/admin/users` | `/forbidden` | `/forbidden` | مجاز (فهرست + Drawer) |
| `/admin/salons` | `admin-salons` | Placeholder | `/login?redirect=/admin/salons` | `/forbidden` | `/forbidden` | مجاز (موقت) |
| `/admin/settings` | `admin-settings` | Placeholder | `/login?redirect=/admin/settings` | `/forbidden` | `/forbidden` | مجاز (موقت) |
| `/admin/profile` | `admin-profile` | فعال | `/login?redirect=/admin/profile` | `/forbidden` | `/forbidden` | مجاز (پروفایل مدیر) |
| `/:pathMatch(.*)*` | `not-found` | فعال | صفحه `۴۰۴` | صفحه `۴۰۴` | صفحه `۴۰۴` | صفحه `۴۰۴` |
| `/salons`, `/salons/:slug` | - | هدف (`F-004`, `F-008`) | مجاز (سالن منتشرشده) | مجاز | مجاز | مجاز |

---

## ۴. ماتریس دسترسی اندپوینت‌های API (`Backend RBAC Matrix`)

### ۴.۱ اندپوینت‌های پیاده‌سازی‌شده در `server.ts`

| متد | مسیر API | CSRF | مهمان | مشتری | سالن‌دار | مدیر | کنترل‌های امنیتی سرور |
|---|---|---|---|---|---|---|---|
| `GET` | `/health` | خیر | `200` | `200` | `200` | `200` | وضعیت سلامت سرویس |
| `GET` | `/ready` | خیر | `200` | `200` | `200` | `200` | آمادگی سرور و دیتابیس |
| `GET` | `/api/v1/auth/csrf` | خیر | `200` | `200` | `200` | `200` | صدور توکن CSRF در کوکی و بدنه JSON |
| `POST` | `/api/v1/auth/register/customer` | **بله** | `201` | `201` | `201` | `201` | Rate Limit (`429`)، رد فیلد اضافه (`422`)، ایمیل تکراری (`409`) |
| `POST` | `/api/v1/auth/login` | **بله** | `200` | `200` | `200` | `200` | Rate Limit (`429`)، بررسی `scrypt` + `dummyHash`، چرخش سشن |
| `POST` | `/api/v1/auth/logout` | **بله** | `204` | `204` | `204` | `204` | باطل‌سازی سشن در سرور، پاک‌سازی کوکی و چرخش CSRF |
| `GET` | `/api/v1/auth/me` | خیر | `401` | `200` | `200` | `200` | بازگرداندن پروفایل امن بدون `password_hash` |
| `PATCH` | `/api/v1/account/profile` | **بله** | `401` | `200` | `200` | `200` | ویرایش فقط نام، تلفن و تایم‌زون معتبر IANA برای خود کاربر |
| `GET` | `/api/v1/salons` | خیر | `200` | `200` | `200` | `200` | بازگرداندن سالن‌های `published` و خدمات `is_active = true` |
| `GET` | `/api/v1/salons/:slug/availability` | خیر | `200` | `200` | `200` | `200` | محاسبه اسلات آزاد در تایم‌زون سالن با لحاظ بافر و مرخصی |
| `GET` | `/api/v1/bookings` | خیر | `401` | فقط خود | فقط خود | فقط خود | فیلتر `scope` و ایزولاسیون `customer_user_id === currentUser.id` |
| `POST` | `/api/v1/bookings` | **بله** | `401` | `201/200` | `201/200` | `201/200` | الزام `Idempotency-Key`، اسنپ‌شات قیمت/زمان و رد هم‌پوشانی (`409`) |
| `POST` | `/api/v1/bookings/:id/cancel` | **بله** | `401` | فقط خود | فقط خود | فقط خود | ایزولاسیون مالک (`403`)، تغییر وضعیت به `cancelled_by_customer` + Audit Event |
| `POST` | `/api/v1/bookings/:id/reschedule` | **بله** | `401` | فقط خود | فقط خود | فقط خود | ایزولاسیون مالک (`403`)، بازمحاسبه بافر و جلوگیری از تداخل (`409`) |
| `GET` | `/api/v1/owner/dashboard` | خیر | `401` | `403` | فقط سالن خود | `403*` | `requireOwnerMiddleware` + `resolveOwnerSalon` از روی `currentUser.id` |
| `GET` | `/api/v1/owner/bookings` | خیر | `401` | `403` | فقط سالن خود | `403*` | فیلتر `scope`/`q`، ایزولاسیون `salon_id === ownerSalon.id` |
| `POST` | `/api/v1/owner/bookings/:id/status` | **بله** | `401` | `403` | فقط سالن خود | `403*` | انتقال مجاز از `confirmed` به `completed`/`no_show`/`cancelled_by_owner` |
| `GET`/`PUT` | `/api/v1/owner/salon` | `PUT` **بله** | `401` | `403` | فقط سالن خود | `403*` | ویرایش پروفایل سالن، تایم‌زون و وضعیت انتشار (`published`/`draft`) |
| `GET`/`POST`/`PATCH` | `/api/v1/owner/services*` | `POST`/`PATCH` **بله** | `401` | `403` | فقط سالن خود | `403*` | مبلغ صحیح (`price_minor >= 0`)، مدت مثبت، ایزولاسیون مالکیت سالن |
| `GET`/`PUT`/`POST`/`DELETE` | `/api/v1/owner/availability`, `/working-hours`, `/time-off*` | تغییردهنده **بله** | `401` | `403` | فقط سالن خود | `403*` | برنامه ۷ روزه و مرخصی‌ها در تایم‌زون سالن با ایزولاسیون کامل |
| `GET` | `/api/v1/admin/users` | خیر | `401` | `403` | `403` | `200` | `requireAdminMiddleware`: بررسی سشن + وجود نقش `admin` |
| `GET` | `/api/v1/admin/dashboard` | خیر | `401` | `403` | `403` | `200` | `requireAdminMiddleware`: آمار کاربران، خدمات فعال و ۶ ماه اخیر |

> \* مدیرانی که هم‌زمان نقش `salon_owner` ندارند در مسیرهای `/api/v1/owner/*` پاسخ `403 FORBIDDEN` دریافت می‌کنند (`ADR-0009`).

### ۴.۲ اندپوینت‌های هدف فازهای آتی (`F-002` تا `F-024`)

| عملیات / حوزه | اندپوینت نمونه | CSRF | مهمان | مشتری | سالن‌دار | مدیر | قاعده مالکیت و ممیزی (`ADR-0009`) |
|---|---|---|---|---|---|---|---|
| دسته‌بندی عمومی | `GET /api/v1/categories` | خیر | `200` | `200` | `200` | `200` | فقط رکوردهای `is_active = true` |
| مدیریت دسته‌بندی | `POST/PATCH/DELETE /api/v1/admin/categories*` | **بله** | `401` | `403` | `403` | `201/200/204` | فقط `admin` |
| ثبت درخواست سالن‌دار | `POST /api/v1/auth/register/owner` | **بله** | `202` | `409` | `409` | `409` | ایجاد حساب `pending_approval` بدون صدور سشن |
| تأیید/رد درخواست سالن | `POST /api/v1/admin/owner-applications/{id}/approve\|reject` | **بله** | `401` | `403` | `403` | `200` | ثبت اجباری `AuditLog` + دلیل رد؛ تراکنش اتمی |
| اعطا/تغییر نقش و وضعیت | `POST /api/v1/admin/users/{id}/roles` و تغییر وضعیت | **بله** | `401` | `403` | `403` | `200` | ثبت `AuditLog` + حفاظت از آخرین مدیر |
| تنظیمات و لاگ ممیزی | `GET/PUT /api/v1/admin/settings` و `GET /admin/audit-logs` | **بله** (`PUT`) | `401` | `403` | `403` | `200` | فقط `admin` همراه با ممیزی تغییرات |
