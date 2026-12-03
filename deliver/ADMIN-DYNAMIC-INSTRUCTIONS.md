# انتقال تغییرات «لیست کاربران ادمین + Bootstrap ادمین + پشتیبانی SQLite»

این پکیج شامل دو حالت است: یک بستهٔ کامل برای برنچ تازه، و یک بستهٔ کوچک برای وقتی که
نسخهٔ قبلی همین تغییرات را قبلاً روی سیستمت اعمال کرده‌ای.

| فایل | کاربرد |
|---|---|
| `beautybook-admin-dynamic.patch` | **همهٔ تغییرات** نسبت به `main` در کامیت `60abb80` — ۲۵ فایل جدید + ۲۲ فایل ویرایش‌شده (۴۷ فایل) |
| `beautybook-admin-dynamic-files.zip` | همان ۴۷ فایل به‌صورت کامل، برای کپی دستی |
| `beautybook-sqlite-support.patch` | فقط تغییرات این مرحله (SQLite) روی وضعیت پکیج قبلی — ۱۹ فایل |
| `beautybook-sqlite-support-files.zip` | همان ۱۹ فایل کامل، برای کپی دستی |

هر دو patch با `git apply --check` روی درخت مرجع تست شده‌اند: patch کامل روی `main` در
`60abb80`، و patch کوچک روی وضعیت بعد از اعمال پکیج قبلی.

---

## اگر پکیج قبلی را قبلاً اعمال کرده‌ای (رایج‌ترین حالت)

فقط patch کوچک را بزن:

```bash
git switch feature/admin-dynamic

git apply --check --verbose /path/to/beautybook-sqlite-support.patch
git apply /path/to/beautybook-sqlite-support.patch
git status
```

اگر فایل‌ها را دستی تغییر داده‌ای و patch تعارض داد، از ZIP همین مرحله استفاده کن:

```bash
unzip -o /path/to/beautybook-sqlite-support-files.zip -d .
```

فایل‌های این مرحله (۱۹ مورد):

**جدید**

- `backend/tests/integration/test_sqlite_support.py`
- `backend/tests/unit/test_duplicate_email_error.py`
- `docs/adr/0011-sqlite-support.md`
- `docs/features/F-020-sqlite-support/SPEC.md`
- `docs/features/F-020-sqlite-support/PLAN.md`

**ویرایش‌شده**

- `backend/app/core/config.py` — پذیرش URL های SQLite
- `backend/app/infrastructure/database.py` — موتور SQLite، pragma کلید خارجی، UTC، thread
- `backend/app/modules/identity/models.py` — نوع `UTCDateTime`
- `backend/app/modules/identity/service.py` — تشخیص ایمیل تکراری در SQLite
- `backend/migrations/env.py` — batch mode برای SQLite
- `backend/tests/conftest.py` — پاک‌سازی سازگار با SQLite
- `backend/tests/unit/test_config.py`
- `backend/README.md`, `.env.example`
- `AGENTS.md`, `Task-List.md`, `docs/ARCHITECTURE.md`
- `docs/adr/0002-database-strategy.md`, `docs/adr/README.md`

---

## اگر برنچ تازه داری: اعمال کل پکیج روی `main`

```bash
git switch -c feature/admin-dynamic main

git apply --check --verbose /path/to/beautybook-admin-dynamic.patch
git apply /path/to/beautybook-admin-dynamic.patch
git status
```

اگر تعارض داد، `git apply -3` را امتحان کن یا از ZIP کامل استفاده کن (فایل‌های ویرایش‌شده
کامل هستند؛ قبل از overwrite با `git diff` مقایسه کن تا کار خودت از دست نرود).

---

## راه‌اندازی SQLite (تغییر اصلی این مرحله)

پروژه حالا هر دو دیتابیس را می‌پذیرد. در `backend/` فایل `.env` را (از `.env.example`) بساز و
مقدار دیتابیس را SQLite بگذار:

```dotenv
APP_ENV=development
DATABASE_URL=sqlite+pysqlite:///./beautybook.db
```

در ویندوز مسیر مطلق را این‌طور بنویس:

```dotenv
DATABASE_URL=sqlite+pysqlite:///C:/path/to/beautybook.db
```

نکته: مسیرهای نسبی نسبت به پوشه‌ای حل می‌شوند که دستور را از آن اجرا می‌کنی؛ پس دستورها را از
`backend/` اجرا کن.

مهاجرت‌ها را بزن (همان Alembic، بدون تغییر فایل migration):

```bash
cd backend
.venv/bin/python -m alembic upgrade head
```

ویندوز:

```powershell
cd backend
.\.venv\Scripts\python.exe -m alembic upgrade head
```

چه چیزهایی برای SQLite تنظیم شده است:

- `PRAGMA foreign_keys=ON` روی هر اتصال، تا کلیدهای خارجی و cascade های migration واقعاً اعمال
  شوند (SQLite پیش‌فرض آن‌ها را نادیده می‌گیرد).
- `check_same_thread=False` چون FastAPI endpoint های sync را در thread جدا اجرا می‌کند.
- `UTCDateTime`: مقدارها UTC ذخیره می‌شوند و timestamp های naive که SQLite برمی‌گرداند
  timezone-aware خوانده می‌شوند؛ انقضای نشست و صفحه‌بندی cursor درست کار می‌کند.
- قالب زمان SQLite ثانیه‌ای است (مثل `CURRENT_TIMESTAMP` خود migration) تا مقایسهٔ cursor با
  مقدارهای server default برابر درست باشد.
- Alembic برای SQLite در حالت batch اجرا می‌شود تا تغییر ستون در آینده ممکن باشد.
- خطای ایمیل تکراری SQLite (`UNIQUE constraint failed: users.email`) هم به `409` تبدیل می‌شود.

محدودیت صادقانه: SQLite برای تراکنش‌های هم‌زمان رزرو و exclusion constraint پستگرس جایگزین
نیست (ADR-0011). PostgreSQL همچنان دیتابیس production و تست‌های concurrency است.

---

## ساخت ادمین با اطلاعات خودت

دستور `create-admin` حالا روی SQLite هم کار می‌کند. رمز را **از ترمینال** می‌پرسد و هیچ رمزی
در کد یا `argv` نیست:

```bash
cd backend
.venv/bin/python -m app.cli create-admin \
  --email motahareborna@gmail.com \
  --full-name Motahare
```

ویندوز:

```powershell
cd backend
.\.venv\Scripts\python.exe -m app.cli create-admin `
  --email motahareborna@gmail.com `
  --full-name Motahare
```

اجرای غیرتعاملی (رمز از stdin؛ رمز واقعی را در فایل یا تاریخچهٔ شل ذخیره نکن):

```bash
printf '%s\n' 'YOUR-STRONG-PASSWORD' | .venv/bin/python -m app.cli create-admin \
  --email motahareborna@gmail.com --full-name Motahare
```

نتیجه: حساب `active` با نقش‌های `admin` و `customer`. سیاست رمز ۱۲ تا ۱۲۸ کاراکتر اعمال
می‌شود. اگر این ایمیل از قبل وجود داشته باشد، دستور خطا می‌دهد و چیزی را overwrite نمی‌کند.

### اگر ادمین از قبل وجود دارد

دو راه:

۱. همان دستور `create-admin` را با ایمیل جدید اجرا کن (فقط وقتی آن ایمیل آزاد است).

۲. اطلاعات حساب موجود را با اسکریپت اپراتوری عوض کن:

```bash
cd backend
.venv/bin/python scripts/set_admin_credentials.py \
  --database beautybook.db \
  --email motahareborna@gmail.com \
  --full-name Motahare
```

ویندوز:

```powershell
cd backend
.\.venv\Scripts\python.exe scripts\set_admin_credentials.py `
  --database beautybook.db `
  --email motahareborna@gmail.com `
  --full-name Motahare
```

رمز را دو بار مخفی می‌پرسد؛ برای stdin:

```bash
printf '%s\n' 'YOUR-STRONG-PASSWORD' | .venv/bin/python scripts/set_admin_credentials.py \
  --database beautybook.db --email motahareborna@gmail.com --full-name Motahare
```

گزینه‌ها:

- `--database` مسیر فایل SQLite؛ بدون آن `DATABASE_URL` (اگر sqlite باشد) یا نام‌های
  `beautybook.db` / `beautybook.sqlite3` / `beautybook.sqlite` / `app.db` / `dev.db` بررسی می‌شود.
  مسیر غلط فایل خالی نمی‌سازد.
- `--current-email` وقتی بیش از یک ادمین هست.
- `--keep-sessions` اگر نمی‌خواهی نشست‌های فعال آن حساب باطل شوند (پیش‌فرض: باطل شوند، چون رمز
  عوض شده).

اسکریپت ایمیل و نام را با قواعد همان domain اعتبارسنجی می‌کند، هش Argon2id تازه می‌سازد، رمز را
قبل از commit با هش verify می‌کند و نقش‌ها را دست نمی‌زند.

---

## بعد از اعمال: تست و بررسی

بک‌اند روی SQLite (بدون نیاز به PostgreSQL):

```bash
cd backend
DATABASE_URL="sqlite+pysqlite:///./beautybook.db" \
.venv/bin/python -m pytest tests/unit tests/integration/test_sqlite_support.py
```

تست‌های integration و concurrency بقیه روی PostgreSQL اجرا می‌شوند:

```bash
cd backend
DATABASE_URL="postgresql+psycopg://postgres:postgres@localhost:5432/beautybook" \
TEST_DATABASE_URL="postgresql+psycopg://postgres:postgres@localhost:5432/beautybook_test" \
.venv/bin/python -m pytest

.venv/bin/ruff check .
.venv/bin/ruff format --check .
.venv/bin/mypy
```

نتیجهٔ اجرای واقعی در این workspace: ۲۳ تست focused روی SQLite و unit پاس؛ کل suite روی
PostgreSQL با **۳۲۲ تست** پاس؛ `ruff`، `ruff format --check` و `mypy` تمیز. یک smoke واقعی هم
روی فایل SQLite انجام شد: `alembic upgrade head`، سپس `create-admin`، و ردیف ساخته‌شده با
نقش‌های `admin` و `customer`.

فرانت‌اند (بدون تغییر در این مرحله):

```bash
cd frontend
npm ci
npm run test:unit
npm run typecheck
```

---

## قرارداد endpoint (بدون تغییر)

`GET /api/v1/admin/users`

- فقط نقش `admin`؛ بدون احراز هویت `401`، غیرادمین `403`.
- پارامترها: `limit` (۱ تا ۱۰۰، پیش‌فرض ۲۰) و `cursor` (اختیاری).
- صفحه‌بندی keyset/cursor (base64 از `created_at|id`).
- پاسخ: `items` (id، email، full_name، status، roles، created_at) و `next_cursor`.
- خطاها: `422 VALIDATION_ERROR` / `422 INVALID_CURSOR`.

---

## محدودیت‌های شناخته‌شده

- SQLite برای production و رزرو هم‌زمان توصیه نمی‌شود؛ PostgreSQL همچنان مرجع است (ADR-0011).
- این increment فقط **خواندن** لیست است: جست‌وجو/فیلتر، تغییر نقش از UI و audit-log خواندن PII
  هنوز در F-014 باز است.
- رمز حساب تو در هیچ فایلی در این پکیج نیست؛ فقط از ترمینال یا stdin خوانده می‌شود.
