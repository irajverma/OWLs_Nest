# Deployment Guide — OWL's Nest (M4 Stage B)

This runbook documents production deployment preparation for **OWL's Nest** (FastAPI + PostgreSQL 16/Supabase + Next.js 16 on Vercel).

> [!IMPORTANT]
> Rollout flags **`OFF_V36_ENABLED=false`**, **`SCORING_COMPUTE_ENABLED=false`**, **`SCORING_PUBLIC_EXPOSURE_ENABLED=false`**, and `STAGE5_SCIENTIFIC_APPROVAL_GRANTED=False` MUST remain disabled until M3 Stage 5 scientific validation is explicitly completed and approved.

---

## 1. Prerequisites & Configuration Templates

- Backend configuration reference: [`backend/.env.example`](../backend/.env.example)
- Frontend configuration reference: [`frontend/.env.example`](../frontend/.env.example)
- Backend container image: [`backend/Dockerfile`](../backend/Dockerfile) + [`backend/.dockerignore`](../backend/.dockerignore)

Never commit `.env`, `.env.local`, database credentials, or provider tokens.

---

## 2. PostgreSQL (Supabase) & SSL Configuration

1. Provision a PostgreSQL 16 database (e.g., Supabase, direct/session connection on port `5432`).
   - Avoid using transaction-mode poolers (`6543`) without disabling `asyncpg` prepared statement caching; standard port `5432` direct/session connections work cleanly with `pool_pre_ping=True`.
2. Configure `DATABASE_URL` with the `postgresql+asyncpg` scheme and **`?ssl=require`** (or `?ssl=verify-full`):
   ```text
   DATABASE_URL=postgresql+asyncpg://<user>:<password>@<host>:5432/<db>?ssl=require
   ```
   - **Important:** `asyncpg` rejects libpq's `?sslmode=require` parameter. `Settings` validates `DATABASE_URL` at startup and fails fast if `sslmode=` is supplied or if `APP_ENV=production` does not use `postgresql+asyncpg://`.
3. Take a database snapshot/backup before applying schema migrations.

---

## 3. Alembic Database Migrations

Run migrations against the target PostgreSQL database **before** routing production traffic:

```bash
cd backend
alembic upgrade head
alembic current
alembic check
```

Expected state:
- `alembic current` reports **`0004 (head)`** (`0001_m1_product_foundation` -> `0002_product_nutrition_precision` -> `0003_proposal_b_source_snapshots_and_observations` -> `0004_scoring_results`).
- `alembic check` reports `No new upgrade operations detected.`

Do not run `app.cli.scoring_backfill --execute` prior to M3 Stage 5 scientific approval (`--dry-run` is read-only and safe for diagnostics).

---

## 4. Backend Deployment (Docker / Uvicorn)

[`backend/Dockerfile`](../backend/Dockerfile) builds a production-only Python 3.12 image running as non-root `appuser` with an HTTP `/health` `HEALTHCHECK`:

```bash
docker build -t owls-nest-backend:latest ./backend
```

Required production environment variables:
- `APP_ENV=production`
- `DEBUG=false`
- `DATABASE_URL=postgresql+asyncpg://<user>:<password>@<host>:5432/<db>?ssl=require`
- `CORS_ORIGINS_RAW=https://<your-frontend-domain>` (startup rejects empty, wildcard `*`, `null`, or non-`https://` origins in production)
- `HTTP_RATE_LIMIT_ENABLED=true`
- `HTTP_RATE_LIMIT_PER_MINUTE=60`
- `HTTP_RATE_LIMIT_MAX_CLIENTS=10000`
- `TRUSTED_PROXY_CIDRS_RAW=<comma-separated-proxy-cidrs>` (configure the exact CIDR(s) of your reverse proxy/load balancer so `X-Forwarded-For` is honored safely; leave empty if no trusted proxy sits in front)
- `OFF_V36_ENABLED=false`
- `SCORING_COMPUTE_ENABLED=false`
- `SCORING_PUBLIC_EXPOSURE_ENABLED=false`

> [!NOTE]
> `PerIpSlidingWindowLimiter` maintains per-worker memory (`Single-process scope`). Deploy either with 1 Uvicorn worker behind edge/CDN rate limiting or configure global rate limits at your reverse proxy/API gateway when scaling across multiple workers.

---

## 5. Frontend Deployment (Vercel / Next.js)

1. Connect `frontend/` as the project root in Vercel (Node.js `24`).
2. Configure environment variables **before** running `next build`:
   - `NEXT_PUBLIC_API_URL=https://<your-backend-domain>` (public browser requests)
   - `INTERNAL_API_URL=https://<your-backend-domain>` *(optional; used strictly by Next.js Server Components/metadata routes and never bundled into client JavaScript)*
3. Build and start commands:
   ```bash
   npm ci
   npm run build
   npm run start
   ```

---

## 6. Post-Deployment Smoke-Test Checklist

Verify immediately after deploy:
1. **Liveness:** `GET https://<backend>/health` returns HTTP `200` with `{"status":"ok","service":"owls-nest-backend","version":"0.1.0"}`.
2. **Readiness:** `GET https://<backend>/health/ready` returns HTTP `200` with `{"status":"ready","service":"owls-nest-backend","version":"0.1.0","database":"reachable"}` (returns HTTP `503` when PostgreSQL is unreachable or times out).
3. **Database & Lookup:** `GET https://<backend>/api/v1/products/8901058003017` returns HTTP `200`, valid normalized product payload, and `"scoring": null` while rollout flags are `False`.
4. **CORS Enforcement:** Requests from `https://<frontend>` succeed; disallowed/non-HTTPS origins do not receive `Access-Control-Allow-Origin`.
5. **Error & Rate-Limit Boundaries:** Invalid barcode (`123`) returns `422 INVALID_BARCODE`; exceeding ingress burst returns `429 HTTP_RATE_LIMITED` with `Retry-After`.
6. **Frontend Routes & Hardware Camera QA:** Confirm `/`, `/about/scoring`, `/compare`, `/product/8901058003017`, and `/scan` load without console errors, with physical HTTPS camera scanning verified on mobile/desktop hardware.

---

## 7. Rollback Procedure

1. **Frontend:** Re-promote the previous immutable deployment in Vercel.
2. **Backend:** Roll back the container/service deployment to the last known-good image tag while keeping `OFF_V36_ENABLED`, `SCORING_COMPUTE_ENABLED`, and `SCORING_PUBLIC_EXPOSURE_ENABLED` set to `false`.
3. **Database:**
   - Migrations `0001`–`0004` are additive. Only run `alembic downgrade <target>` if a schema rollback is strictly required **and** you have verified data compatibility (note `0003` downgrade fails closed if `product_nutrition_observations` rows exist). Prefer restoring from the pre-migration PostgreSQL snapshot on severe schema failures.
