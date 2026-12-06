# Deployment - Vercel Services

**Status:** Configuration prepared. **Nothing has been deployed or verified on Vercel yet.**
**Date:** 2026-12-03
**Related:** [`vercel.json`](../vercel.json), [ADR-0011](adr/0011-vercel-deployment.md),
[`docs/ARCHITECTURE.md`](ARCHITECTURE.md), [`docs/features/F-001-authentication/SPEC.md`](features/F-001-authentication/SPEC.md)

---

## 1. What this deployment does

BeautyBook is deployed as **one Vercel project with two services**:

| Service | Root | Framework | Public paths |
|---|---|---|---|
| `frontend` | `frontend/` | Vite | `/` and all client-side routes |
| `backend` | `backend/` | FastAPI, entrypoint `app.main:app` | `/api/*`, `/health`, `/ready` |

The root `vercel.json` sends `/api/*` to FastAPI and every other path to the Vite SPA. Both services
share one origin.

**Why one origin matters:** the session cookie is `HttpOnly` and `SameSite=Lax`. If the frontend and
API were on different hostnames, the browser would treat the API call as cross-site and would not
send the session cookie. One origin also means no CORS policy and no `SameSite=None` workaround. Do
not split the services onto different hostnames without a new security review.

The Vite SPA needs a fallback so deep links such as `/login` return `index.html`; that rewrite is
declared inside the `frontend` service. The API paths are matched before the SPA catch-all at the
top level, so `/api/v1/...` never falls through to the SPA.

---

## 2. Prerequisites

- A Vercel account and the repository connected to Vercel (Git integration or the Vercel CLI).
- A managed PostgreSQL database. The current recommendation is **Neon** (serverless PostgreSQL with
  a pooled endpoint and a free plan). Any standard PostgreSQL 16 provider works; the application
  only needs a normal PostgreSQL connection string.
- A local Python environment for running Alembic migrations, or a CI job that can reach the
  database.
- The project owner's approval before any production publication.

### Database connection string

The application configuration requires the psycopg driver prefix:

```text
postgresql+psycopg://USER:PASSWORD@HOST/DATABASE?sslmode=require
```

For a serverless deployment, use the provider's **pooled** connection string. On Neon the pooled
host contains `-pooler`; the direct host does not. Copy the pooled URI, then change the scheme from
`postgresql://` to `postgresql+psycopg://`.

Notes:

- URL-encode special characters in the password (`@`, `:`, `/`, `#`, and so on).
- Keep `sslmode=require` (or the provider's stricter TLS setting).
- Do not use `TEST_DATABASE_URL` on Vercel. Integration tests are not run there.
- Do not commit the real URL. It belongs in Vercel Project Settings or an untracked local `.env`.

---

## 3. Environment variables

Set these in **Vercel → Project → Settings → Environment Variables** for both **Preview** and
**Production** (or only Preview while this is a staging demo):

| Variable | Required | Value / notes |
|---|---|---|
| `APP_ENV` | Yes | `production`. This makes session and CSRF cookies `Secure` by default. |
| `DATABASE_URL` | Yes | Pooled PostgreSQL URL with the `postgresql+psycopg://` scheme and TLS. |
| `SESSION_TTL_DAYS` | No | Defaults to `7`. |
| `SESSION_COOKIE_SECURE` | No | Defaults to `true` when `APP_ENV=production`. Set explicitly only to override. |
| `SESSION_COOKIE_NAME` | No | Defaults to `beautybook_session`. |
| `CSRF_COOKIE_NAME` | No | Defaults to `beautybook_csrf`. |
| `CSRF_HEADER_NAME` | No | Defaults to `X-CSRF-Token`. |
| `ARGON2_TIME_COST` | No | Defaults to the production minimum. Leave unset unless tuning deliberately. |
| `ARGON2_MEMORY_COST` | No | Defaults to the production minimum. |
| `ARGON2_PARALLELISM` | No | Defaults to the production minimum. |
| `VITE_API_BASE_URL` | No | Defaults to `/api/v1`. Keep the relative path so the same origin is used. |
| `TEST_DATABASE_URL` | **No** | Never set it on Vercel. |
| `POSTGRES_PASSWORD` | **No** | Only for local Docker Compose; never needed on Vercel. |

`VITE_*` values are embedded into the frontend at build time. Changing `VITE_API_BASE_URL` requires
a new deployment; it is not read at runtime.

`APP_ENV` only accepts `development`, `test`, or `production` in the current configuration. Do not
invent a `preview` value.

---

## 4. First deployment

### 4.1 Import the project

1. In Vercel, choose **Add New → Project** and import the repository.
2. Set **Root Directory** to the repository root (the directory containing `vercel.json`).
3. Leave the framework preset on automatic/Other. The `services` object in `vercel.json` declares
   `vite` for the frontend and `fastapi` for the backend.
4. Do not set a top-level build command or output directory. In services mode those settings belong
   to each service and are already implied by the framework presets.
5. Add the environment variables from Section 3 before the first build that needs the database.

Vercel uses Python 3.12 by default, which satisfies the backend's `requires-python = ">=3.12"`.
The frontend needs Node.js 20 or newer; Vercel's current default satisfies that. If a build uses an
older runtime, set the Node.js version in the project settings rather than changing the app.

### 4.2 Prepare the database

Run the migration from a trusted machine with the production `DATABASE_URL` set. Do this **before**
deploying application code that expects the schema.

PowerShell:

```powershell
cd backend
$env:DATABASE_URL = "postgresql+psycopg://USER:PASSWORD@HOST/DATABASE?sslmode=require"
.\.venv\Scripts\python.exe -m alembic upgrade head
```

Bash (Git Bash, macOS, or Linux):

```bash
cd backend
DATABASE_URL='postgresql+psycopg://USER:PASSWORD@HOST/DATABASE?sslmode=require' \
  .venv/Scripts/python.exe -m alembic upgrade head
```

On macOS/Linux use `.venv/bin/python` instead of `.venv/Scripts/python.exe`.

The migration reads `DATABASE_URL` through the application settings. `alembic.ini` intentionally
leaves `sqlalchemy.url` empty. Do not edit it with a real password.

Verify the schema:

```bash
DATABASE_URL='...' .venv/Scripts/python.exe -m alembic current
```

### 4.3 Deploy a preview

With Git integration, push the branch and Vercel creates a preview deployment. With the CLI:

```bash
npx vercel link
npx vercel            # preview deployment
npx vercel --prod     # production deployment; do not run until Section 7 is satisfied
```

The CLI may ask for the project and scope. Reuse the same linked project; do not create a second
project for the same repository.

### 4.4 Local production-like run (optional)

Vercel CLI can run both services locally:

```bash
npx vercel dev --local
```

`--local` avoids a cloud login. The existing two-terminal workflow from the root `README.md`
(`uvicorn` plus `npm run dev`) remains the normal development loop and is faster for day-to-day work.
`vercel dev` is useful when checking the service routing and the SPA fallback. For a local HTTP
run, keep `APP_ENV=development` and `SESSION_COOKIE_SECURE=false` in `.env`; `Secure` cookies are not
sent over plain HTTP. Do not copy the production `APP_ENV` into a local HTTP environment.

---

## 5. Verification after deployment

Replace `<origin>` with the preview or production URL.

### 5.1 Platform and API

```bash
curl -i <origin>/health
curl -i <origin>/ready
curl -i <origin>/api/v1/auth/me
curl -i <origin>/api/v1/auth/csrf
```

Expected:

- `/health` returns `200` with `{"status":"ok"}`.
- `/ready` returns `200` with `{"status":"ready","database":"ok"}`. A `503 DATABASE_UNAVAILABLE`
  means the function cannot reach PostgreSQL; check the pooled URL, TLS, and database status.
- `/api/v1/auth/me` without a session returns `401` with the standard error envelope.
- `/api/v1/auth/csrf` returns `200`, a `csrf_token` body, and a readable `beautybook_csrf` cookie.
- A path such as `/api/v1/does-not-exist` returns FastAPI's JSON `404`, not the SPA's `index.html`.
  This proves the API rewrite is working.

### 5.2 Frontend

1. Open `<origin>/login` directly (not by clicking from the home page). It must return the SPA and
   render the Persian login screen. This proves the SPA fallback works.
2. Open `<origin>/register` and create a customer account.
3. In the browser developer tools, inspect the cookies:
   - `beautybook_session`: `HttpOnly`, `Secure`, `SameSite=Lax`, `Path=/`.
   - `beautybook_csrf`: readable by JavaScript, `Secure`, `SameSite=Lax`, `Path=/`.
4. Refresh the page. The session should still be accepted by `GET /api/v1/auth/me` when called from
   the same origin.
5. Submit the registration form twice quickly. The UI must disable the button while the request is
   in flight; the backend must not create two accounts.
6. Confirm there are no CORS errors in the browser console. There should be no cross-origin request
   at all: the frontend calls `/api/v1` on the same origin.

### 5.3 Database

- Confirm the `users`, `user_roles`, `sessions`, and `owner_applications` tables exist at the
  expected Alembic revision.
- Confirm a registered customer row has `status = active` and a `customer` role.
- Confirm the password column contains an Argon2id hash, never plaintext.

Do not paste production data into chat or commit it.

---

## 6. Operational notes and limitations

### 6.1 Serverless behavior

- Vercel Functions are stateless and time-limited. The FastAPI app is one function, not one
  function per endpoint. Each request opens its own database session and closes it.
- The current SQLAlchemy engine uses the default pool. Use the provider's pooled endpoint so many
  short-lived function instances do not exhaust PostgreSQL connections. If connection pressure
  remains, a follow-up change can switch the Vercel environment to `NullPool` or a dedicated pooler.
- Cold starts add latency. Argon2id hashing is intentionally expensive; the function's
  `maxDuration` is set to 30 seconds in `vercel.json` to leave room for a cold start plus hashing.
- There is no long-running process. The future outbox worker for F-013 needs Vercel Cron/Queues or
  an external worker; it cannot be a background thread in the web function.
- The filesystem is ephemeral. F-006 image uploads must use object storage (Vercel Blob, S3, or the
  provider chosen in ADR-0006), not local disk.

### 6.2 Migrations

- Vercel builds do not run Alembic. Run migrations from an operator machine or a CI job that has the
  production `DATABASE_URL`.
- A code rollback does not roll back a schema change. Use expand/contract migrations: deploy
  backward-compatible schema first, then code, then remove old columns in a later release.
- The initial deployment uses the existing `0001` migration. Test upgrade and downgrade on a
  disposable PostgreSQL database before applying it to a shared environment.

### 6.3 Security and publication gate

**Do not treat a working Vercel preview as a production launch.** The F-001 SPEC records controls
that are still missing:

- authentication and registration rate limiting,
- email verification and password reset,
- persistent audit storage,
- role revocation and last-administrator protection,
- the production secret-management and backup procedures in F-018.

The owner-application, admin review, and `create-admin` CLI described in F-001 are also not
implemented in the current tree. A preview can be used for demos and development, but public
production exposure is blocked until those controls and F-018 are complete.

### 6.4 API documentation

FastAPI's `/docs` and `/redoc` pages are not routed to the backend by the current `vercel.json`;
those paths fall through to the SPA. If API docs are needed on a preview, add explicit rewrites for
`/docs`, `/redoc`, and `/openapi.json` to the `backend` service. Do not expose them publicly without
a decision.

### 6.5 Services beta

Vercel Services is in public beta. The `services` and `rewrites` syntax can change. Keep the
configuration in `vercel.json` under review and re-check the Vercel documentation before changing
the service layout. The frontend and backend deploy and roll back together, which is intentional.

---

## 7. Rollback

1. In Vercel, open **Deployments**, select the last known-good deployment, and promote or roll it
   back. The CLI equivalent is `npx vercel rollback`.
2. If the bad deployment included a migration, do not assume the rollback reverts the schema.
   Inspect the migration, apply a forward fix or the documented downgrade on a copy first, and
   remember that data written by the new code may not be readable by the old code.
3. If the database is unreachable, the application returns `503` from `/ready`; fix the connection
   string or database before retrying the deployment.
4. If cookies stop working after a domain change, check the origin, `Secure`, and `SameSite`
   attributes before changing the authentication code.

---

## 8. Deployment checklist

- [ ] Managed PostgreSQL exists and is reachable over TLS.
- [ ] A pooled `DATABASE_URL` with `postgresql+psycopg://` is stored in Vercel, not in Git.
- [ ] `APP_ENV=production` is set for the environments used.
- [ ] `alembic upgrade head` has been run against the target database.
- [ ] A preview deployment completes and `/health` and `/ready` return `200`.
- [ ] `/login` and `/register` deep links render the SPA.
- [ ] `/api/v1/auth/me` returns `401` without a session and the standard error envelope.
- [ ] `GET /api/v1/auth/csrf` sets the readable CSRF cookie.
- [ ] Registration sets an `HttpOnly`, `Secure`, `SameSite=Lax` session cookie.
- [ ] Unknown `/api/...` paths return FastAPI JSON `404`, not the SPA.
- [ ] No secret, `.env` file, test database URL, or local `node_modules` was uploaded.
- [ ] The owner has approved any move from preview to public production.
- [ ] Production publication is still blocked until the F-001 controls and F-018 are complete.
