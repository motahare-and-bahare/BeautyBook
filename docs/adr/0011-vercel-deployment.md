# ADR-0011: Host the first preview on Vercel Services with managed PostgreSQL

- **Status:** Proposed
- **Date:** 2026-12-03
- **Decision owners:** BeautyBook project owner and engineering team

## Context

BeautyBook is a Vite/Vue single-page application with a FastAPI backend and PostgreSQL. The team
needs a repeatable hosted preview so the customer authentication flow and the future booking flow
can be shown to the project owner and tested from a real browser.

The authentication design uses an `HttpOnly`, `SameSite=Lax` session cookie plus a readable CSRF
cookie. Those protections assume the browser talks to one origin. Splitting the frontend and backend
onto different hostnames would make the requests cross-site, so `SameSite=Lax` cookies would not be
sent on fetch requests. Fixing that would require `SameSite=None`, HTTPS, and a fresh CSRF/CORS
review. The deployment choice therefore affects the security posture, not only operations.

Vercel Services (public beta) can build a Vite service and a FastAPI service in one project and
route both from one domain. Vercel Functions are stateless and PostgreSQL is not included, so a
managed PostgreSQL provider and an out-of-band migration step are still required.

ADR-0001 rejected "serverless functions per endpoint" for the booking architecture. Vercel Services
runs the whole FastAPI application as one function, not one function per endpoint, so it does not
change the modular-monolith boundaries. It does introduce serverless operational limits that must
be recorded honestly.

## Decision

Prepare, but do not publish, a single Vercel project:

- **Frontend service:** `frontend/`, framework `vite`, served at `/`.
- **Backend service:** `backend/`, framework `fastapi`, entrypoint `app.main:app`, served at
  `/api`, `/health`, and `/ready`.
- **One public origin:** top-level rewrites in `vercel.json` send `/api/*` to FastAPI and everything
  else to the Vite SPA. The frontend keeps its relative `VITE_API_BASE_URL=/api/v1`, so no CORS
  configuration is added.
- **Database:** a managed PostgreSQL instance reached through the `DATABASE_URL` environment
  variable. The connection string must use the psycopg driver
  (`postgresql+psycopg://...`) and TLS (`sslmode=require`). A pooled endpoint is required because
  serverless instances can create many short-lived connections.
- **Migrations:** Alembic runs from an operator or CI machine against the target database. Vercel
  builds do not run migrations.
- **Secrets:** production values live only in Vercel Project Settings or an untracked local `.env`;
  no credential is committed.
- **Publication:** the configuration is for preview/staging and demonstrations. Public production
  exposure remains blocked by the deferred F-001 security controls and by F-018.

The concrete configuration is in the repository root `vercel.json`; the runbook is
`docs/DEPLOYMENT.md`.

## Alternatives considered

1. **Two Vercel projects (frontend and backend on different hostnames).** Rejected for the first
   preview: the session cookie is `SameSite=Lax`, so cross-site fetches would lose the session.
   Making it work requires `SameSite=None`, a CORS policy with credentials, and a new CSRF review.
2. **Vercel for the frontend and a long-running PaaS for the backend.** Viable and closer to a
   traditional server, but it adds a second platform, a second set of preview URLs, and a
   cross-origin cookie problem unless a custom shared domain is configured. Deferred as a fallback.
3. **A container image on Vercel.** More control over the runtime, but unnecessary for a small
   FastAPI app and adds image build and cold-start overhead.
4. **A virtual machine or Kubernetes.** Rejected for this stage: too much operational work for a
   learning team and no measured scaling need. This remains the likely production path if the
   serverless limits become material.
5. **SQLite on Vercel.** Rejected: SQLite is not the application database and a serverless
   filesystem is ephemeral. PostgreSQL remains mandatory.

## Consequences

Positive:

- One URL for the SPA and the API, so the existing cookie, CSRF, and relative-URL design works
  without CORS.
- Frontend and backend deploy and roll back together, which avoids version skew during a demo.
- Preview deployments are easy to share and each preview has its own environment variables.
- The Vite and FastAPI services keep their own dependencies and build steps.

Negative and risks:

- Vercel Services is in public beta; its configuration and limits can change.
- Vercel Functions are stateless and time-limited. A long-running outbox worker for F-013 cannot
  live in the web function; it needs Vercel Cron/Queues or an external worker.
- Serverless database connections must be pooled. The current SQLAlchemy engine uses the default
  pool; a managed pooler (for example Neon's pooled endpoint) is required for the preview.
- The function filesystem is ephemeral. Salon image uploads (F-006) must use object storage, not
  local disk.
- Alembic migrations are a separate operational step and a code rollback does not roll back a
  schema change. Deployments must use an expand/contract migration plan.
- Cold starts add latency, and Argon2id hashing plus a cold database connection can approach the
  function timeout under load.
- The Vercel preview is not a production launch. Rate limiting, email verification, persistent
  audit storage, and the F-018 production-readiness work are still missing.

## Follow-up

1. Provision a managed PostgreSQL database and store its pooled URL in Vercel Project Settings.
2. Run `alembic upgrade head` against that database before the first application deploy.
3. Deploy a preview, verify `/health`, `/ready`, `/login`, `/register`, CSRF, and the session cookie.
4. Keep production publication blocked until the F-001 deferred controls and F-018 are complete.
5. Revisit this ADR when the first background worker, image upload, or booking-concurrency test is
   implemented; those may justify a long-running backend or a split deployment.

## References

- `docs/ARCHITECTURE.md`, Sections 3, 9, 11, and 18.
- `docs/adr/0001-modular-monolith.md` - serverless-per-endpoint was rejected; this ADR keeps one
  application and one function.
- `docs/adr/0005-authentication-session-strategy.md` - cookie and CSRF design.
- `docs/features/F-001-authentication/SPEC.md`, Section 9.7 - deferred security controls.
- `docs/DEPLOYMENT.md` - Vercel runbook and environment variables.
- Vercel Services documentation: <https://vercel.com/docs/services>
- Vercel FastAPI documentation: <https://vercel.com/docs/frameworks/backend/fastapi>
