# طراحی پایگاه‌داده BeautyBook (`Database Design`)

- **پروژه:** BeautyBook — پلتفرم رزرو آنلاین سالن‌های زیبایی
- **منابع مرجع:** `server.ts`، `docs/ARCHITECTURE.md` (§۸ و §۱۲)، `docs/SRS.md` (§۷)، `docs/features/F-001-authentication/SPEC.md`، `docs/features/F-024-categories-admin/SPEC.md` و `docs/adr/0002`, `0003`, `0004`, `0008`, `0011`
- **تاریخ:** 2026-12-12

---

## ۱. نمای کلی معماری داده (وضعیت فعلی در برابر اسکیمای هدف)

1. **لایه اجرای فعلی (`server.ts` — Node.js / Express 5):**
   - داده‌های احراز هویت و کاربران به‌صورت موقت در حافظه (`in-memory`) نگهداری می‌شوند تا پیش‌نمایش و توسعه فرانت‌اند بدون وابستگی خارجی اجرا شود:
     - `users: StoredUser[]`: فهرست کاربران با فیلدهای `id`, `full_name`, `email`, `phone`, `password_hash`, `roles`, `status`, `created_at`.
     - `sessionsByTokenHash: Map<string, StoredSession>`: نگاشت هش `SHA-256` توکن نشست به نشست فعال/منقضی/باطل‌شده.
     - `authAttemptsByIp: Map<string, { count: number; resetAt: number }>`: شمارنده محدودسازی نرخ درخواست (Rate Limit) همراه با پاک‌سازی دوره‌ای هر ۵ دقیقه (`pruneExpiredState`).
2. **پایگاه‌داده رابطه‌ای هدف (`PostgreSQL 16+`):**
   - طبق `ADR-0002` و `AGENTS.md` §۱۲، **PostgreSQL** پایگاه‌داده مرجع برای محیط عملیاتی، تست‌های یکپارچگی و تضمین هم‌زمانی رزرو است.
   - تمام تغییرات اسکیما از طریق مایگریشن‌های **Alembic** مدیریت می‌شوند (`create_all()` در تولید ممنوع است).
   - SQLite فقط برای توسعه تک‌کاربره و تست‌های سریع واحد (`ADR-0011`) مجاز است و قید هم‌زمانی `EXCLUDE USING gist` را پشتیبانی نمی‌کند.

---

## ۲. نمودار موجودیت-رابطه (`ERD`) با Mermaid

```mermaid
erDiagram
    users ||--o{ user_roles : "holds (1:N)"
    users ||--o{ sessions : "owns (1:N)"
    users ||--o| owner_applications : "submits (1:0..1)"
    users ||--o| salons : "owns in MVP (1:0..1)"
    users ||--o{ bookings : "books as customer (1:N)"
    users ||--o{ audit_logs : "acts as admin (1:N)"

    salons ||--o{ salon_photos : "has gallery (1:N)"
    salons ||--o{ services : "offers (1:N)"
    salons ||--o{ working_hours : "defines schedule (1:N)"
    salons ||--o{ time_off : "blocks dates (1:N)"
    salons ||--o{ bookings : "hosts (1:N)"

    categories ||--o{ services : "categorizes (1:N)"
    services ||--o{ bookings : "reserved for (1:N)"
    bookings ||--o{ booking_events : "records history (1:N)"

    users {
        uuid id PK
        varchar(100) full_name
        varchar(254) email UK
        varchar(30) phone
        varchar(255) password_hash
        varchar(20) status
        varchar(64) timezone
        varchar(16) locale
        timestamptz created_at
        timestamptz updated_at
    }

    user_roles {
        uuid user_id PK,FK
        varchar(20) role PK
    }

    sessions {
        uuid id PK
        uuid user_id FK
        char(64) token_hash UK
        timestamptz expires_at
        timestamptz revoked_at
        timestamptz created_at
    }

    owner_applications {
        uuid id PK
        uuid user_id UK,FK
        varchar(120) salon_name
        varchar(100) city
        varchar(30) phone
        varchar(64) timezone
        char(3) currency
        text description
        varchar(20) status
        varchar(500) rejection_reason
        uuid reviewed_by FK
        timestamptz submitted_at
        timestamptz reviewed_at
    }

    categories {
        uuid id PK
        varchar(80) name
        varchar(80) name_key UK
        varchar(80) slug UK
        varchar(500) description
        boolean is_active
        int sort_order
    }

    salons {
        uuid id PK
        uuid owner_user_id UK,FK
        varchar(120) name
        varchar(120) slug UK
        text description
        varchar(100) city
        varchar(200) address_line1
        varchar(30) phone
        varchar(254) public_email
        varchar(64) timezone
        char(3) currency
        varchar(20) status
        timestamptz created_at
        timestamptz updated_at
    }

    salon_photos {
        uuid id PK
        uuid salon_id FK
        varchar(128) storage_key UK
        varchar(64) content_type
        int width
        int height
        int byte_size
        varchar(200) alt_text
        int sort_order
        boolean is_cover
        timestamptz deleted_at
        timestamptz created_at
    }

    services {
        uuid id PK
        uuid salon_id FK
        uuid category_id FK
        varchar(120) name
        text description
        int duration_minutes
        bigint price_minor_units
        int pre_buffer_minutes
        int post_buffer_minutes
        boolean is_active
        timestamptz archived_at
    }

    working_hours {
        uuid id PK
        uuid salon_id FK
        smallint weekday
        time open_time
        time close_time
    }

    time_off {
        uuid id PK
        uuid salon_id FK
        timestamptz start_at
        timestamptz end_at
        varchar(300) reason
        uuid created_by FK
    }

    bookings {
        uuid id PK
        uuid salon_id FK
        uuid service_id FK
        uuid customer_user_id FK
        timestamptz start_at
        timestamptz end_at
        timestamptz blocked_from
        timestamptz blocked_until
        varchar(30) status
        varchar(128) idempotency_key
        varchar(120) service_name_snapshot
        int duration_snapshot
        bigint price_minor_units_snapshot
        char(3) currency_snapshot
        varchar(64) salon_timezone_snapshot
        varchar(64) cancellation_policy_snapshot
        timestamptz created_at
    }

    booking_events {
        uuid id PK
        uuid booking_id FK
        varchar(40) event_type
        uuid actor_user_id FK
        jsonb metadata
        timestamptz created_at
    }

    audit_logs {
        uuid id PK
        uuid actor_user_id FK
        varchar(64) action
        varchar(40) target_type
        uuid target_id
        varchar(500) reason
        jsonb metadata
        varchar(64) request_id
        timestamptz created_at
    }
```

---

## ۳. تعریف کامل جداول، ستون‌ها و قیدها (`Tables & Columns`)

### ۳.۱ جداول هویت، نقش‌ها و نشست (`identity`)

#### جدول `users` (پیاده‌سازی‌شده در `server.ts` به شکل `StoredUser` + اسکیمای `F-001`)
| ستون | نوع داده | Null | پیش‌فرض / قیدها | توضیح |
|---|---|---|---|---|
| `id` | `UUID` | خیر | `PRIMARY KEY` | شناسه یکتای کاربر |
| `full_name` | `VARCHAR(100)` | خیر | طول `2..100`، بدون کاراکتر کنترلی | نام کامل نمایشی |
| `email` | `VARCHAR(254)` | خیر | `UNIQUE`، نرمال‌شده (`trim().toLowerCase()`) | ایمیل یکتا در تمام مسیرهای ثبت‌نام |
| `phone` | `VARCHAR(30)` | بله | `NULL` | شماره تماس (نمایش در Drawer ادمین) |
| `password_hash` | `VARCHAR(255)` | خیر | هرگز در API برگردانده نمی‌شود | هش **Argon2id** (در سرور فعلی `scrypt`) |
| `status` | `VARCHAR(20)` | خیر | `'active'`, `CHECK IN ('pending_approval','active','rejected','suspended')` | وضعیت فعال/مسدود بودن حساب |
| `created_at` | `TIMESTAMPTZ` | خیر | `now()` (UTC) | زمان ایجاد حساب |
| `updated_at` | `TIMESTAMPTZ` | خیر | `now()` (UTC) | زمان آخرین بروزرسانی |

#### جدول `user_roles`
| ستون | نوع داده | Null | قیدها | توضیح |
|---|---|---|---|---|
| `user_id` | `UUID` | خیر | `PRIMARY KEY`, `FK -> users(id) ON DELETE CASCADE` | شناسه کاربر |
| `role` | `VARCHAR(20)` | خیر | `PRIMARY KEY`, `CHECK IN ('customer','salon_owner','admin')` | مدل چندنقشی جمع‌شونده (`ADR-0009`) |

#### جدول `sessions`
| ستون | نوع داده | Null | قیدها | توضیح |
|---|---|---|---|---|
| `id` | `UUID` | خیر | `PRIMARY KEY` | شناسه نشست |
| `user_id` | `UUID` | خیر | `FK -> users(id) ON DELETE CASCADE` | مالک نشست |
| `token_hash` | `CHAR(64)` | خیر | `UNIQUE` (SHA-256 Hex) | توکن خام فقط در کوکی `HttpOnly` می‌ماند |
| `expires_at` | `TIMESTAMPTZ` | خیر | - | انقضای مطلق (پیش‌فرض ۷ روز) |
| `revoked_at` | `TIMESTAMPTZ` | بله | `NULL` | مقداردهی هنگام خروج یا چرخش نشست در ورود |
| `created_at` | `TIMESTAMPTZ` | خیر | `now()` | زمان صدور نشست |

#### جدول `owner_applications` (`F-001`)
| ستون | نوع داده | Null | قیدها | توضیح |
|---|---|---|---|---|
| `id` | `UUID` | خیر | `PRIMARY KEY` | شناسه درخواست سالن‌داری |
| `user_id` | `UUID` | خیر | `UNIQUE`, `FK -> users(id) ON DELETE CASCADE` | حداکثر یک درخواست به ازای هر کاربر در MVP |
| `salon_name` | `VARCHAR(120)` | خیر | `2..120` کاراکتر | نام پیشنهادی سالن |
| `city`, `phone`, `timezone`, `currency` | `VARCHAR` / `CHAR(3)` | خیر | تایم‌زون معتبر IANA و ارز سه‌حرفی ISO 4217 | مشخصات پایه سالن در زمان درخواست |
| `description` | `TEXT` | بله | حداکثر `1000` کاراکتر | معرفی کوتاه |
| `status` | `VARCHAR(20)` | خیر | `'pending'`, `CHECK IN ('pending','approved','rejected')` | وضعیت بررسی مدیر |
| `rejection_reason` | `VARCHAR(500)` | بله | `CHECK (status <> 'rejected' OR rejection_reason IS NOT NULL)` | دلیل اجباری رد درخواست |
| `reviewed_by`, `reviewed_at` | `UUID` / `TIMESTAMPTZ` | بله | `FK -> users(id) ON DELETE SET NULL`; غیرخالی پس از بررسی | شناسه مدیر بررسی‌کننده و زمان تصمیم |

*جداول تکمیلی ماژول هویت (`F-003`):* `email_verification_tokens` و `password_reset_tokens` با ستون‌های `id`, `user_id`, `token_hash (UNIQUE)`, `expires_at`, `used_at`, `created_at`.

---

### ۳.۲ جداول دسته‌بندی و مدیریت پلتفرم (`administration`)

#### جدول `categories` (`F-024`)
| ستون | نوع داده | Null | قیدها | توضیح |
|---|---|---|---|---|
| `id` | `UUID` | خیر | `PRIMARY KEY` | شناسه دسته |
| `name` | `VARCHAR(80)` | خیر | تریم‌شده، بدون کاراکتر کنترلی | نام نمایشی (مثلاً «کوتاهی مو») |
| `name_key` | `VARCHAR(80)` | خیر | `UNIQUE` (`casefold(name)`) | کلید داخلی یکتاسازی بدون حساسیت به حروف |
| `slug` | `VARCHAR(80)` | خیر | `UNIQUE`, `^[a-z0-9]+(-[a-z0-9]+)*$` | شناسه ASCII مناسب URL |
| `description` | `VARCHAR(500)` | بله | - | توضیح اختیاری |
| `is_active` | `BOOLEAN` | خیر | `DEFAULT true` | فقط دسته‌های فعال در API عمومی دیده می‌شوند |
| `sort_order` | `INTEGER` | خیر | `DEFAULT 0` | ترتیب نمایش |

#### جداول `audit_logs` و `platform_settings` (`F-014`)
- `audit_logs`: `(id PK, actor_user_id FK, action, target_type, target_id, reason, metadata JSONB, request_id, created_at)` — نگهداری دائمی اقدامات مدیران بدون ثبت رمز یا توکن.
- `platform_settings`: `(key PK, value JSONB, updated_by FK, updated_at)`.

---

### ۳.۳ جداول سالن، خدمات و گالری (`salons`, `services`, `portfolio`)

#### جدول `salons` (`F-004`)
| ستون | نوع داده | Null | قیدها | توضیح |
|---|---|---|---|---|
| `id` | `UUID` | خیر | `PRIMARY KEY` | شناسه سالن |
| `owner_user_id` | `UUID` | خیر | `UNIQUE`, `FK -> users(id)` | یک سالن به ازای هر مالک در MVP |
| `name`, `slug` | `VARCHAR(120)` | خیر | `UNIQUE (LOWER(slug))` | نام و آدرس یکتای عمومی |
| `timezone` | `VARCHAR(64)` | خیر | شناسه معتبر IANA (`ADR-0004`) | مبنای تفسیر ساعت کاری محلی |
| `currency` | `CHAR(3)` | خیر | ISO 4217 uppercase (`ADR-0008`) | ارز واحد کل خدمات سالن در MVP |
| `status` | `VARCHAR(20)` | خیر | `CHECK IN ('draft','pending_review','published','suspended')` | فقط سالن `published` عمومی است |

#### جدول `services` (`F-005`)
| ستون | نوع داده | Null | قیدها | توضیح |
|---|---|---|---|---|
| `id` | `UUID` | خیر | `PRIMARY KEY` | شناسه خدمت |
| `salon_id`, `category_id` | `UUID` | خیر / بله | `FK -> salons(id)`, `FK -> categories(id)` | تعلق به یک سالن |
| `duration_minutes` | `INTEGER` | خیر | `CHECK (duration_minutes > 0)` | مدت زمان ارائه خدمت |
| `price_minor_units` | `BIGINT` | خیر | `CHECK (price_minor_units >= 0)` | قیمت بر حسب کوچک‌ترین واحد صحیح بدون `float` (`ADR-0008`) |
| `pre_buffer_minutes`, `post_buffer_minutes` | `INTEGER` | خیر | `DEFAULT 0`, `>= 0` | زمان آماده‌سازی قبل و بعد از نوبت |
| `is_active`, `archived_at` | `BOOLEAN` / `TIMESTAMPTZ` | خیر / بله | حذف نرم برای حفظ سوابق رزرو |

#### جدول `salon_photos` (`F-006`)
- ذخیره متادیتا (`storage_key UNIQUE`, `content_type`, `width`, `height`, `byte_size`, `alt_text`, `sort_order`, `is_cover`, `deleted_at`)؛ فایل واقعی با کلید تصادفی در Object Storage (`ADR-0006`) ذخیره می‌شود.
- **قید تک کاور فعال:**
  ```sql
  CREATE UNIQUE INDEX uq_salon_photos_single_cover
    ON salon_photos (salon_id)
    WHERE is_cover = true AND deleted_at IS NULL;
  ```

---

### ۳.۴ جداول تقویم و هسته رزرو (`availability`, `bookings`, `notifications`)

#### جداول `working_hours` و `time_off` (`F-007`)
- `working_hours`: `(id PK, salon_id FK, weekday SMALLINT CHECK 0..6, open_time TIME, close_time TIME)` با `CHECK (open_time < close_time)` در زمان محلی سالن.
- `time_off`: `(id PK, salon_id FK, start_at TIMESTAMPTZ, end_at TIMESTAMPTZ, reason, created_by FK)` با `CHECK (start_at < end_at)`.

#### جدول `bookings` (`F-009` و `ADR-0003`)
| ستون | نوع داده | Null | قیدها | توضیح |
|---|---|---|---|---|
| `id` | `UUID` | خیر | `PRIMARY KEY` | شناسه رزرو |
| `salon_id`, `service_id`, `customer_user_id` | `UUID` | خیر | `FK` به جداول مربوطه (بدون `ON DELETE CASCADE`) | ارجاع به سالن، خدمت و مشتری |
| `start_at`, `end_at` | `TIMESTAMPTZ` | خیر | `start_at < end_at` | زمان واقعی خدمت در UTC |
| `blocked_from`, `blocked_until` | `TIMESTAMPTZ` | خیر | `blocked_from <= start_at` و `blocked_until >= end_at` | بازه اشغال‌شده شامل بافرها در UTC |
| `status` | `VARCHAR(30)` | خیر | `pending_confirmation`, `confirmed`, `cancelled_by_customer`, `cancelled_by_salon`, `completed`, `no_show`, `expired` | وضعیت‌های مسدودکننده فقط دو مورد اول هستند |
| `idempotency_key` | `VARCHAR(128)` | خیر | `UNIQUE (customer_user_id, idempotency_key)` | جلوگیری از ثبت تکراری در Retry شبکه |
| `*_snapshot` | انواع مطابق | خیر | `service_name`, `duration`, `price_minor_units`, `currency`, `salon_timezone`, `cancellation_policy` | اسنپ‌شات تغییرناپذیر شرایط در لحظه ثبت رزرو |

**قید جلوگیری از رزرو هم‌پوشان در سطح دیتابیس (`ADR-0003`):**
```sql
CREATE EXTENSION IF NOT EXISTS btree_gist;

ALTER TABLE bookings
  ADD CONSTRAINT bookings_no_overlap
  EXCLUDE USING gist (
    salon_id WITH =,
    tstzrange(blocked_from, blocked_until, '[)') WITH &&
  )
  WHERE (status IN ('pending_confirmation', 'confirmed'));
```
- استفاده از بازه نیمه‌باز `[)` باعث می‌شود نوبت `10:00-10:30` با `10:30-11:00` تداخل نداشته باشد، اما هرگونه هم‌پوشانی بافر-شامل توسط PostgreSQL با خطای `409 SLOT_UNAVAILABLE` رد شود.

#### جدول `booking_events` و `outbox_messages`
- `booking_events`: جدول فقط-افزودنی (`append-only`) برای ثبت تاریخچه تغییر وضعیت نوبت‌ها.
- `outbox_messages`: `(id PK, message_type, payload JSONB, status, attempts, available_at, processed_at, last_error, created_at)` برای ارسال مطمئن ایمیل خارج از تراکنش رزرو.

---

## ۴. روابط کلیدی (`Relationships Summary`)

| رابطه | نوع | توضیح |
|---|---|---|
| `users` <-> `user_roles` | `1 : N` | هر کاربر می‌تواند هم‌زمان چند نقش (`customer`, `salon_owner`, `admin`) داشته باشد. |
| `users` <-> `owner_applications` | `1 : 0..1` | در MVP هر کاربر حداکثر یک درخواست سالن‌داری ثبت می‌کند. |
| `users` <-> `salons` | `1 : 0..1` | در MVP هر مالک دقیقاً یک سالن دارد (`UNIQUE owner_user_id`). |
| `salons` <-> `services` / `salon_photos` / `working_hours` / `time_off` | `1 : N` | تمام منابع عملیاتی زیرمجموعه مستقیم یک `salon_id` هستند. |
| `salons` & `users` <-> `bookings` | `1 : N` | هر رزرو به یک سالن، یک خدمت و یک مشتری متصل است (با نگهداری Snapshot). |
| `bookings` <-> `booking_events` | `1 : N` | ثبت زنجیره رویدادهای عمر یک رزرو. |

---

## ۵. استراتژی ایندکس‌ها (`Indexing Strategy`)

| جدول | ایندکس | نوع / هدف |
|---|---|---|
| `users` | `UNIQUE (email)` | جلوگیری از حساب تکراری و ورود سریع |
| `users` | `INDEX (created_at DESC, id DESC)` | صفحه‌بندی Keyset بدون جاافتادن ردیف در `/api/v1/admin/users` |
| `users` | `INDEX (status, created_at DESC)` | آمار سریع کاربران فعال/در انتظار در داشبورد مدیر |
| `sessions` | `UNIQUE (token_hash)`، `INDEX (user_id)`، `INDEX (expires_at)` | احراز هویت در هر درخواست و پاک‌سازی نشست‌های منقضی |
| `owner_applications` | `INDEX (status, submitted_at)` | مرتب‌سازی صف بررسی درخواست‌ها (قدیمی‌ترین در انتظار ابتدا) |
| `salons` | `UNIQUE (LOWER(slug))`، `INDEX (city, status)` | جستجوی عمومی سالن‌های منتشرشده |
| `services` | `INDEX (salon_id, is_active) WHERE archived_at IS NULL` | نمایش سریع خدمات فعال یک سالن |
| `bookings` | `EXCLUDE USING gist (salon_id WITH =, tstzrange(blocked_from, blocked_until, '[)') WITH &&)` | تضمین یکتایی بازه‌های اشغال‌شده در هم‌زمانی بالا |
| `bookings` | `INDEX (salon_id, blocked_from, blocked_until)` و `INDEX (customer_user_id, start_at DESC)` | گزارش تقویم سالن‌دار و فهرست نوبت‌های مشتری |
| `bookings` | `UNIQUE (customer_user_id, idempotency_key)` | پشتیبانی از Retry امن کلاینت |
