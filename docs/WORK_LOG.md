# WORK_LOG.md — OWL's Nest

> Chronological record of actual implementation work.
> Append entries to this file. Never edit past entries.
> Never invent test results, commits, or deployment confirmations.

Format per entry:
```
## [DATE] — [Session summary]
### Work done
### Files created / modified
### Commands run
### Test results
### Git commits
### Issues and notes
```

---

## 2026-11-26 — Architecture Planning and Documentation System

### Work done

**Session 1 — Architecture Planning**
- Inspected existing repository: single initial commit, `README.md` only. Clean slate confirmed.
- Evaluated all nine proposed technologies against developer background and product requirements.
- Produced full architecture and technology recommendation document.
- Designed system architecture with component and sequence diagrams.
- Designed frontend and backend folder structures.
- Designed PostgreSQL schema (six tables).
- Documented barcode-to-product lookup workflow.
- Documented Open Food Facts integration strategy.
- Identified external dependencies, API limitations, and security concerns.
- Produced 14-week development roadmap for a solo developer.
- Identified learning requirements per milestone.

**Session 2 — Documentation System**
- Created permanent project documentation structure in the repository.
- Created `AI_CONTEXT.md` as the AI session entry point.
- Created `docs/` directory with seven documentation files.
- Rewrote `README.md` with documentation index and project overview.

### Files created / modified

| File | Action |
|---|---|
| `README.md` | Modified — replaced placeholder with full project README |
| `AI_CONTEXT.md` | Created — master context file for AI session handoff |
| `docs/PROJECT_BRIEF.md` | Created |
| `docs/ARCHITECTURE.md` | Created — from architecture planning artifact |
| `docs/ROADMAP.md` | Created |
| `docs/PROJECT_STATUS.md` | Created |
| `docs/DECISIONS.md` | Created — 15 decision records (D-001 to D-015) |
| `docs/WORK_LOG.md` | Created — this file |
| `docs/PROMPT_LOG.md` | Created |

### Application code created
None. This session was documentation-only.

### Packages installed
None.

### Migrations run
None.

### Git commits
None in this session. Files are untracked / unstaged. Developer should review and commit.

Suggested commit message:
```
docs: establish project documentation and AI memory system

- Add AI_CONTEXT.md as session entry point
- Add docs/: PROJECT_BRIEF, ARCHITECTURE, ROADMAP, PROJECT_STATUS,
  DECISIONS, WORK_LOG, PROMPT_LOG
- Rewrite README.md with project overview and doc index
```

### Issues and notes

- Architecture has been proposed but **not yet approved** by the developer. No implementation should begin until approval is explicit.
- Scoring algorithm formula (D-015) is TBD. This blocks Milestone 3 entirely.
- Six open questions identified in `AI_CONTEXT.md` section 9. All should be resolved before or during M0.
- Supabase project has not been created. Connection string is not yet available.
- Vercel and Render projects have not been connected.

---

## 2026-11-26 — Architecture Revisions (Pre-implementation)

### Work done

Developer reviewed the proposed architecture and requested seven specific revisions. All revisions applied to documentation only. No application code, packages, or Git commits created.

### Revisions applied

| # | Revision | Documents updated |
|---|---|---|
| 1 | Scoring immutability: added `input_hash` (SHA-256) to `scoring_results`; unique constraint changed from `(product_id, engine_version)` to `(product_id, engine_version, input_hash)` | ARCHITECTURE.md, DECISIONS.md D-014, AI_CONTEXT.md |
| 2 | Caching strategy: replaced stale-while-revalidate-with-background-job with synchronous-refresh-with-fallback; stale data returned with `freshness_warning: true` flag when OFF unavailable | ARCHITECTURE.md, DECISIONS.md D-011 |
| 3 | Offline support: removed claim that DB caching provides offline capability; added explicit note that offline requires PWA and is deferred to M5 | ARCHITECTURE.md, DECISIONS.md D-018 (new) |
| 4 | Database migrations: M0 initialises Alembic only; first migration (products, nutrition_facts, ingredients, data_provenance_log) created in M1; allergens in a second M1 migration; scoring_results in M3 | ARCHITECTURE.md, DECISIONS.md D-017 (new), ROADMAP.md |
| 5 | Hosting: removed Render-specific paid plan commitment from M0; hosting provider and tier selection deferred to deployment time with pricing comparison | DECISIONS.md D-010 (revised), ROADMAP.md M0 and M4 |
| 6 | Allergen safety: `unknown` status added as fourth allergen status; strict rule that missing allergen data = unknown, never free_from; source field enforced | ARCHITECTURE.md, DECISIONS.md D-016 (new), AI_CONTEXT.md |
| 7 | Milestone 0 scope: narrowed to project setup, local DB connectivity, env config, linting, basic tests, health endpoint, and frontend-backend communication confirmation | ROADMAP.md M0 |

### Files modified

| File | Change |
|---|---|
| `docs/ARCHITECTURE.md` | 6 edits: caching, allergen status, schema constraints, migration phasing, cache TTL note, allergen security row |
| `docs/DECISIONS.md` | 3 entries updated (D-010, D-011, D-014); 3 new entries appended (D-016, D-017, D-018) |
| `docs/ROADMAP.md` | M0 completion criteria, migration task, infrastructure tasks, M4 hosting task |
| `AI_CONTEXT.md` | Rules 3 and 4 updated (scoring + allergen safety) |
| `docs/WORK_LOG.md` | This entry |

### Application code created
None.

### Git commits
None. All files remain unstaged.

### Status after this session
Architecture revisions complete. Awaiting developer approval before any implementation begins.

---

## 2026-11-26 — Final Pre-implementation Adjustments

### Work done

Two developer-requested adjustments applied to documentation before Milestone 0 approval. No application code, packages, or Git commits created.

### Adjustments applied

| # | Adjustment | Documents updated |
|---|---|---|
| 1 | M0 frontend-backend communication changed from public Vercel→Render to local Next.js dev server→local FastAPI. Vercel deployment deferred until a deployment milestone is defined. | ROADMAP.md M0, AI_CONTEXT.md |
| 2 | Database environment split: local dev uses Docker Compose Postgres; production uses Supabase, provisioned only at deployment time. Supabase no longer required during M0/M1. M4 infrastructure tasks updated. | ROADMAP.md M0 and M4, ARCHITECTURE.md stack table and diagram, AI_CONTEXT.md, DECISIONS.md D-019 (new) |

### Files modified

| File | Change |
|---|---|
| `docs/ROADMAP.md` | M0 completion criteria, M0 infrastructure tasks, M4 infrastructure tasks |
| `docs/ARCHITECTURE.md` | Stack table (DB rows, deploy rows), architecture diagram DB label |
| `AI_CONTEXT.md` | Stack table (DB rows, deploy rows) |
| `docs/DECISIONS.md` | D-019 appended |
| `docs/WORK_LOG.md` | This entry |

### Application code created
None.

### Git commits
None. All files remain unstaged.

### Status after this session
All documentation revisions complete. Architecture approved. Milestone 0 implementation ready to begin on developer's explicit instruction.

---

## 2026-11-26 — Milestone 0: Foundation Implementation

### Work done

Implemented Milestone 0 following the approved checklist:
1. **Backend scaffolded:**
   - FastAPI application configured with `/health` endpoint (`app/main.py`).
   - Pydantic Settings configured with `.env` file support (`app/config.py`).
   - Async SQLAlchemy 2.0 engine and session factory (`app/db/session.py`, `app/dependencies.py`).
   - Declarative base (`app/db/base.py`).
   - API v1 router structure (`app/api/v1/router.py`).
   - Alembic initialized with async template (`alembic/env.py` linked to `Base.metadata` and `settings.database_url`). No migrations created per M0 boundaries.
   - Test suite with 12 tests covering health endpoint, OpenAPI docs, configuration, engine setup, and DB connectivity check.
   - Standalone DB check script (`scripts/check_db.py`).
   - Ruff linting and formatting configured and passing.
2. **Frontend scaffolded:**
   - Next.js 15 App Router scaffolded with TypeScript strict mode and Tailwind CSS v4.
   - shadcn/ui initialized (`components.json`, `components/ui/button.tsx`, `lib/utils.ts`).
   - Typed API client placeholder (`lib/api.ts`) calling `GET /health`.
   - Home page (`app/page.tsx`) rendering system status and connecting to local FastAPI `/health`.
   - Environment variables configured (`.env.example`, `.env.local`).
   - ESLint and TypeScript compilation verified with zero errors.
3. **Infrastructure:**
   - `docker-compose.yml` for local PostgreSQL 16 + FastAPI service.
   - Dockerfile for backend service.
   - GitHub Actions CI workflow (`.github/workflows/ci.yml`) for lint and test on both backend and frontend.
4. **Verification:**
   - FastAPI `/health` returned `200 OK` (`{"status": "ok", "service": "owls-nest-backend", "version": "0.1.0"}`).
   - Frontend API client verified by executing TypeScript client against running FastAPI server (returned matching 200 payload).
   - Backend tests: 11 passed, 1 skipped cleanly (PostgreSQL service not running on host).
   - Frontend tests: linting and type-check passed with 0 errors.

### Files created / modified

| Path | Action |
|---|---|
| `backend/pyproject.toml` | Created — dependencies and tool configurations |
| `backend/app/main.py` | Created — FastAPI app and `/health` route |
| `backend/app/config.py` | Created — Pydantic Settings |
| `backend/app/dependencies.py` | Created — DB session dependency |
| `backend/app/db/session.py` | Created — SQLAlchemy async engine |
| `backend/app/db/base.py` | Created — DeclarativeBase |
| `backend/app/api/v1/router.py` | Created — API v1 router |
| `backend/alembic.ini`, `backend/alembic/*` | Created — Alembic async configuration |
| `backend/tests/*` | Created — 12 unit and integration tests |
| `backend/scripts/check_db.py` | Created — DB verification script |
| `backend/.env.example`, `backend/.env` | Created |
| `backend/Dockerfile`, `backend/.gitignore` | Created |
| `frontend/package.json` | Created — Next.js 15 scripts and dependencies |
| `frontend/app/page.tsx` | Created — Home landing with health status |
| `frontend/app/layout.tsx`, `globals.css` | Created |
| `frontend/lib/api.ts` | Created — Typed health fetch wrapper |
| `frontend/lib/utils.ts`, `components/ui/button.tsx` | Created — shadcn/ui |
| `frontend/.env.example`, `frontend/.env.local` | Created |
| `docker-compose.yml` | Created — Local Postgres and FastAPI |
| `.github/workflows/ci.yml` | Created — CI pipeline |
| `.gitignore` | Created — Root gitignore |
| `docs/ROADMAP.md` | Updated — M0 tasks marked complete |
| `docs/PROJECT_STATUS.md` | Updated — M0 status updated |
| `AI_CONTEXT.md` | Updated — Current state updated |

### Git commits
None (per instruction 8: do not commit or push).

---

## 2026-11-26 — Approved Version Alignment & Manifest Deliberate Constraints

### Work done
1. Developer approved retaining Next.js 16.4.6 + React 19.3.0 and SQLAlchemy 2.1.9.
2. In `backend/pyproject.toml`, changed SQLAlchemy dependency constraint from uncontrolled range `>=2.0.36` to deliberately bounded constraint `"sqlalchemy[asyncio]>=2.1.0,<2.2.0"`.
3. Verified and confirmed Git ignore status: `backend/.env`, `frontend/.env.local`, and root `.env` are strictly ignored by `.gitignore` rules and not tracked.
4. Updated `docs/ARCHITECTURE.md`, `docs/DECISIONS.md` (D-002, D-006), `AI_CONTEXT.md`, and `docs/ROADMAP.md` to formally document and explain these approved versions.
5. Preserved existing code and verification tests (12 backend tests, frontend type-check, and Next.js build pass).
6. Remained within M0 boundaries (no new features, no migrations, no git commits or pushes).

---

## 2026-12-03 — Debug: Frontend Disconnected Status on HTTP 200 `/health`

### Root cause identified
Two separate issues combined to produce `Backend Status: Disconnected` with blank `Service` / `Version` and `Status: healthy`:
1. **Frontend validation and state bug (`frontend/lib/api.ts`, `frontend/app/page.tsx`):**
   - `frontend/lib/api.ts` assumed `HealthResponse` always contained `service: string` and `version: string` and returned `res.json()` without runtime validation.
   - `frontend/app/page.tsx` only matched `health?.status === "ok"` for `"Connected (200 OK)"`. Any other HTTP 200 status (e.g. `"healthy"`) fell through to the `else` branch labeled `"Disconnected"` while still rendering `{health && ...}`, showing blank `Service:` / `Version:` rows alongside `Status: healthy`.
2. **Host port 8000 collision (environment):**
   - `backend/app/main.py` itself returns `{"status": "ok", "service": "owls-nest-backend", "version": "0.1.0"}` and was not broken.
   - However, an unrelated Docker container (`shri-backend-1`, OpenAPI title `"Purplle Store Intelligence API"`) was bound to `0.0.0.0:8000` and `[::]:8000`, intercepting `http://localhost:8000/health` and `http://127.0.0.1:8000/health` ahead of OWL's Nest `uvicorn` (PID 26064) and returning `{"status":"healthy","timestamp":...,"last_event_timestamps":{"STORE_BLR_002":...},"warnings":[]}`.

### Work done
1. Updated `frontend/lib/api.ts`:
   - Added `parseHealthResponse()` to validate HTTP 200 JSON payloads at runtime and preserve only fields actually returned (`status`, optional `service`, `version`, `timestamp`, `warnings`, `raw`) without inventing metadata.
   - Added `getHealthConnectionState()` to separate `"loading"`, `"connected"` (`"ok"` or `"healthy"`), `"degraded"` (non-healthy HTTP 200), and `"disconnected"` (network/HTTP/parse errors), and to surface an explicit warning when `service` metadata is missing or does not match `"owls-nest-backend"`.
   - Updated `checkBackendHealth()` to handle HTTP errors, JSON parse failures, and schema validation cleanly, with optional `fetchImpl` injection for deterministic unit testing.
2. Updated `frontend/app/page.tsx`:
   - Used `getHealthConnectionState()` for badge styling and labels.
   - Conditionally rendered `Service`, `Version`, `Timestamp`, and `Warnings` only when present (eliminating blank rows), plus a warning notice on service mismatch and an expandable raw JSON response view.
3. Added unit tests in `frontend/tests/api.test.ts` and test runner `frontend/scripts/run-tests.mjs` (wired to `npm test` in `frontend/package.json`) using built-in `node:test` and `tsc` with zero new dependencies.
4. Left `backend/app/main.py` unchanged.

### Files created / modified
- `frontend/lib/api.ts` (modified)
- `frontend/app/page.tsx` (modified)
- `frontend/package.json` (modified — updated `"test"` script)
- `frontend/tests/api.test.ts` (created — 7 unit tests)
- `frontend/scripts/run-tests.mjs` (created — compiles and runs `node:test`)
- `AI_CONTEXT.md`, `docs/PROJECT_STATUS.md`, `docs/WORK_LOG.md` (updated)

### Test results
- `npm run lint`: passed (0 errors, 0 warnings)
- `npm run type-check`: passed (`tsc --noEmit` exited 0)
- `npm test`: 7 passed, 0 failed (`parseHealthResponse`, `getHealthConnectionState`, `checkBackendHealth`)
- `npm run build`: passed (`next build` compiled and prerendered `/` cleanly)
- Backend code was not modified; backend tests were not re-run.

### Remaining issues
- `shri-backend-1` Docker container is still bound to port `8000` (`0.0.0.0:8000` / `[::]:8000`), intercepting `http://localhost:8000` traffic on the host. Stop/move that container (or run OWL's Nest `uvicorn` on another port during local testing) to verify the browser against OWL's Nest's own FastAPI `/health`.
- Live PostgreSQL connectivity test against `owls_nest_db` (`tests/test_db.py`) remains to be re-run before final M0 sign-off.

---

## 2026-12-03 — Align M0 Health Endpoint Contract & Restore Strict Validation

### Root cause
- The authoritative M0 `/health` contract defined by `backend/app/main.py` and `backend/tests/test_health.py` is `{"status": "ok", "service": "owls-nest-backend", "version": "0.1.0"}`.
- The `status: "healthy"`, `timestamp`, `last_event_timestamps` (`STORE_BLR_002`), and `warnings` payload observed on `http://localhost:8000/health` does **not** come from OWL's Nest; it comes from an unrelated Docker container (`shri-backend-1`, `"Purplle Store Intelligence API"`) bound to `0.0.0.0:8000` and `[::]:8000`, which intercepts `localhost:8000` ahead of OWL's Nest's `uvicorn`.
- In the prior debug pass, `frontend/lib/api.ts` made `service` and `version` optional and accepted `status: "healthy"` as `"Connected (200 OK)"` with a warning, which weakened contract validation.

### Work done
1. **Backend (`backend/app/main.py`, `backend/tests/test_health.py`):**
   - Added explicit Pydantic `HealthResponse` schema (`status: Literal["ok"]`, `service: Literal["owls-nest-backend"]`, `version: str`) and `response_model=HealthResponse` on `GET /health`.
   - Updated `test_health_response_exact_schema` and `test_openapi_schema` to assert exact key/value equality and OpenAPI `HealthResponse` required fields.
   - Did not add `timestamp`, `last_event_timestamps`, or `warnings` because those belong to the unrelated `shri-backend-1` container on port `8000`, not OWL's Nest.
2. **Frontend (`frontend/lib/api.ts`, `frontend/app/page.tsx`, `frontend/tests/api.test.ts`):**
   - Tightened `parseHealthResponse()` to enforce the authoritative contract (`status === "ok"`, `service === "owls-nest-backend"`, non-empty `version` string), rejecting foreign payloads (such as `shri-backend-1`'s `status: "healthy"` response) with an explicit error listing received keys.
   - Simplified `getHealthConnectionState()` and `Home` in `frontend/app/page.tsx` to display `Service`, `Version`, and `Status` cleanly when valid, and `Disconnected` with the validation error when mismatched.
   - Updated `frontend/tests/api.test.ts` (7 unit tests covering valid contract, foreign payload rejection, wrong service/status, malformed JSON/shapes, HTTP errors, and network failures).

### Files changed
- `backend/app/main.py`
- `backend/tests/test_health.py`
- `frontend/lib/api.ts`
- `frontend/app/page.tsx`
- `frontend/tests/api.test.ts`
- `AI_CONTEXT.md`, `docs/PROJECT_STATUS.md`, `docs/WORK_LOG.md`, `docs/PROMPT_LOG.md`

### Test results
- `ruff check .`: All checks passed
- `ruff format --check .`: 17 files already formatted
- `pytest -v`: **12 passed** in 5.41s (including live `tests/test_db.py::test_database_connection` against `owls_nest_db` PostgreSQL 16)
- `npm run lint`: passed (0 errors)
- `npm run type-check`: passed (`tsc --noEmit`)
- `npm test`: **7 passed**, 0 failed
- `npm run build`: passed (`next build`)

### Remaining issues
- `shri-backend-1` Docker container is still bound to port `8000` (`0.0.0.0:8000`, `[::]:8000`). Until stopped (`docker stop shri-backend-1`) or moved to another port, requests to `http://localhost:8000/health` hit `shri-backend-1` and the frontend will rightly report `Disconnected` with a service-mismatch error.

---

## 2026-12-03 (late) — Milestone 0 Local Commit (`0196d36`)

### Work done
- Verified all M0 checks cleanly (`ruff check .`, `ruff format --check .`, `pytest -v` 12/12 passed incl. live PostgreSQL 16, `npm run lint`, `npm run type-check`, `npm test` 7/7 passed, `npm run build`, live `/health` `{"status":"ok","service":"owls-nest-backend","version":"0.1.0"}`, and browser `Connected (200 OK)`).
- Confirmed `.env`, `.env.local`, `.venv`, `node_modules`, and `.next` ignored by Git.
- Created local commit `0196d36` (`chore: complete milestone 0 foundation`, 59 files). Not pushed to GitHub.

---

## 2026-12-05 — M1 Architecture Research, Final Review & Documentation Alignment

### Work done
- Researched official Open Food Facts API v3 (v3.6 / schema 1004), deprecated API v2, rate limits (`15 req/min` read, `10 req/min` search), redirects (`openbeautyfacts`, `openpetfoodfacts`, `openproductsfacts`), and ODbL/DbCL/CC-BY-SA terms of use.
- Completed iterative M1 backend architecture design and senior technical review (0 blockers; 5 `IMPORTANT` safeguards identified).
- Recorded developer-approved decisions `D-M1-01` through `D-M1-05` in `docs/DECISIONS.md` (preserving existing decisions `D-001`–`D-019` history).
- Aligned `docs/ARCHITECTURE.md`, `docs/ROADMAP.md`, `AI_CONTEXT.md`, `docs/PROJECT_STATUS.md`, `docs/WORK_LOG.md`, and `docs/PROMPT_LOG.md` to reflect M0 completion (`0196d36`), M1-Backend approval, and M1 scope boundaries.
- **No application code, ORM models, migrations, dependencies, configuration, or tests were modified.** M1 implementation has not started.

### Files modified (documentation only)
- `docs/DECISIONS.md` (`D-008`, `D-011`, `D-017` cross-referenced; `D-M1-01`–`D-M1-05` appended)
- `docs/ARCHITECTURE.md`
- `docs/ROADMAP.md`
- `AI_CONTEXT.md`
- `docs/PROJECT_STATUS.md`
- `docs/WORK_LOG.md`
- `docs/PROMPT_LOG.md`

### Git commits
None in this step (uncommitted documentation alignment only, awaiting review).

---

## 2026-12-09 — Milestone 1C Stage 3: Product Normalization Composition & Independent Review (`PASS`)

### Work done
- Completed M1-C Stage 3 (`backend/app/services/normalisation.py`, `NormalizedProduct` in `backend/app/services/normalization_types.py`, and `backend/tests/test_normalisation.py`) composing Stage 1 (`normalize_nutrition`) and Stage 2 (`normalize_ingredients`, `normalize_allergens`) under `D-M1-02`, `D-M1-03`, and `D-M1-06`.
- Implemented corrective fixes following the first independent Stage 3 review:
  1. Revalidated `ValidatedBarcode.submitted` via `validate_barcode()` and verified equality across `submitted`, `barcode_format`, `validated_barcode.gtin14`, and canonical `gtin14` while preserving valid UPC-A / zero-prefixed EAN-13 equivalence.
  2. Enforced `list` / `tuple` container checks and element-wise `Mapping` checks on `OFFFetchedProduct.source_warnings`, alongside strict canonical JSON validation and fresh mutable copy accessors (`source_warnings_list()`, `raw_payload_dict()`, `field_states_dict()`).
- Completed second independent read-only review with verdict **PASS** (0 Critical, High, Medium, or Low findings).
- Verified `M1-D` and `M1-E` remain unstarted; application code and tests were not touched during this documentation update.

### Files modified / pending
- Authorized pending Stage 3 code/test files (unchanged from reviewed state):
  - `backend/app/services/normalization_types.py` (modified)
  - `backend/app/services/normalisation.py` (created, untracked)
  - `backend/tests/test_normalisation.py` (created, untracked)
- Tracking documentation updated in this step:
  - `docs/PROJECT_STATUS.md`, `AI_CONTEXT.md`, `docs/ROADMAP.md`, `docs/WORK_LOG.md`, `openspec/changes/m1-backend-product-lookup/tasks.md`

### Verification results
- `uv run pytest -v`: **179 passed, 0 skipped, 0 failed** in `21.41s` (`96%` overall coverage), including all **13 PostgreSQL-backed tests** (`test_database_connection`, `test_live_postgres_schema_matches_models`, and 11 live DB tests in `test_models.py`).
- `uv run ruff check app tests alembic`: passed (`All checks passed!`).
- `uv run ruff format --check app tests alembic`: passed (`45 files already formatted`).
- `openspec validate --all`: passed (`2 passed, 0 failed`).
- `git diff --check`: passed (`exit code 0`).

### Git commits
- No commit or push has occurred; `HEAD` remains at `056ed62` (`feat: complete milestone 1C ingredient and allergen normalization`).

---

## 2026-12-10 — Milestone 1D: Cache-First Product Lookup & Concurrency Orchestration (`f586456`)

### Completed
- Prior local commit recorded: `2a1a264` (`feat: complete milestone 1C product normalization`).
- Implemented M1-D Stage 1 and Stage 2 in `backend/app/config.py`, `backend/app/services/product_lookup.py`, `backend/tests/test_config.py`, `backend/tests/test_product_lookup_unit.py`, and `backend/tests/test_product_lookup_db.py`:
  - `KeyedLockRegistry` with waiter-aware idle-only LRU eviction and single-flight per-GTIN locking.
  - Cache-first lookup orchestration (`ProductLookupService`) with short-lived async SQLAlchemy sessions and HTTP I/O kept outside database transactions.
  - Option B stale refresh concurrency (short lock around claim acquisition, release before OFF I/O; cache misses retain the per-GTIN lock across fetch and persistence).
  - PostgreSQL atomic `UPDATE ... RETURNING` refresh claim with `45`-second lease recovery, `refresh_claim_id` UUID fencing on every durable refresh write, `30`-day TTL freshness check, and `15`-minute cooldown on upstream transient failures and post-cooldown invalidated retries.
  - Option B2 local rate-limit exhaustion persistence (`last_refresh_status = 'failed_rate_limit'`, `refresh_claim_id = NULL`, `last_refresh_attempt_at = NULL`, detailed `DataProvenanceLog` entry).
  - Definitive `404`/`non_food` invalidation (`invalidated_not_found`, `invalidated_non_food`) with `ProductNotFoundError` / `ProductNonFoodError`, plus `ProductUpstreamUnavailableError` when a previously invalidated product hits a transient upstream failure (preserving invalidated state and never serving old product data).
  - Transactional child-row replacement for nutrition, ingredients, and allergens with deterministic `AllergenConflict` reconstruction.

### Verification
- Independent read-only review verdict: **PASS — READY TO COMMIT** (`0` Critical/High/Medium/Low findings).
- Live PostgreSQL suite (`uv run pytest -v tests/test_db.py tests/test_migrations.py tests/test_models.py tests/test_product_lookup_db.py`): **25 passed, 0 failed, 0 skipped** (`postgres:16-alpine`, Alembic `0001 (head)`).
- Full backend test suite (`uv run pytest -v`): **194 passed, 0 failed, 0 skipped**; **97%** total coverage (`app/services/product_lookup.py` **99%**, `app/config.py` **100%**).
- `uv run ruff check app tests alembic`, `uv run ruff format --check app tests alembic`, `openspec validate --all`, and `git diff --check`: all passed.

### Git & Milestone Boundaries
- Local commit created: `f586456` (`feat: implement milestone 1D product lookup service`), containing strictly the 5 approved M1-D implementation/test files (not pushed).
- `M1-E` (FastAPI dependency/lifespan wiring in `app/dependencies.py`/`app/main.py`, public Pydantic schemas, and `GET /api/v1/products/{barcode}`) has **not** started.

---

## 2026-12-11 — Milestone 1E: FastAPI API Integration, Public Schemas & Lifespan Verification (Pending Commit)

### Completed
- Recorded M1-D documentation commit `d14b3f9` (`docs: record milestone 1D completion and verification`).
- Implemented M1-E Stages 1–3 and synchronized `D-M1-01` (`3s` connect / `8s` read / `10s` deadline) + `D-M1-07` in `docs/DECISIONS.md`:
  - `backend/app/schemas/{__init__,errors,product}.py`: strict Pydantic v2 response contracts (`ConfigDict(extra="forbid")`), `Decimal` JSON strings (preserving `"0.0000"`, excluding negative zero), `value: null` + `reported_value` conflict disclosure, basis-qualified `missing_fields` (`100g:fiber`, `serving:protein`), `__all__` unknown allergens & `AllergenConflict`, and strict omission of raw OFF payloads, raw OFF `source_warnings` dicts, internal DB UUIDs, and `refresh_claim_id`.
  - `backend/app/main.py` & `backend/app/dependencies.py`: app-scoped FastAPI `lifespan` initializing one shared `SlidingWindowRateLimiter`, `OFFClient`, `KeyedLockRegistry`, and `ProductLookupService` with fault-tolerant cleanup (`await off_client.aclose()` + `await engine.dispose()`), plus explicit `RuntimeError` when lifespan has not initialized `app.state`.
  - `backend/app/api/v1/{products,router}.py`: `GET /api/v1/products/{barcode}` only (no search endpoint in M1), sanitized error responses (`422 INVALID_BARCODE`, `404 PRODUCT_NOT_FOUND` / `NON_FOOD_PRODUCT`, `503 LOCAL_RATE_LIMITED` / `UPSTREAM_RATE_LIMITED` with preserved `Retry-After` only when present, `503 UPSTREAM_TIMEOUT` / `UPSTREAM_UNAVAILABLE`, `502 UPSTREAM_MALFORMED_RESPONSE`, `500 INTERNAL_ERROR`), keeping `/health` untouched.
  - Added `backend/tests/test_product_schemas.py` (9 tests), `backend/tests/test_products_api.py` (14 tests), and `backend/tests/test_products_integration_db.py` (3 live PostgreSQL 16 + lifespan tests).

### Verification
- Independent implementation review verdict: **PASS** (zero public leaks, verified zero-vs-unknown, allergen guards, Decimal serialization, lifecycle disposal, and M1-D immutability).
- Full backend test suite (`uv run pytest -v`): **220 passed, 0 failed, 0 skipped** in `29.10s` (including all **28** live PostgreSQL 16 tests against `owls_nest_db`); **97%** total coverage (**100%** on `app/schemas/*`, `app/api/v1/products.py`, `app/api/v1/router.py`, and `app/main.py`).
- `uv run ruff check app tests alembic`, `uv run ruff format --check app tests alembic`, OpenAPI schema inspection, `openspec validate --all`, and `git diff --check`: all passed.

### Git & Milestone Boundaries
- No commit or push has occurred; `HEAD` remains at `d14b3f9`.
- `M1-Frontend` has **not** started.

---

## 2026-12-11 — Milestone 1-Frontend Stages 1–4: Barcode Lookup, SSR Product Detail & Hardening (Pending Commit)

### Completed
- Recorded M1-E local commit baseline: `cfa70e6` (`feat(backend): complete M1-E product lookup API`).
- Implemented M1-Frontend Stages 1–4 cleanly on top of M0 without adding npm dependencies or modifying backend files:
  - **Stage 1 (`lib/types.ts`, `lib/barcode.ts`, `lib/formatters.ts`, `lib/api.ts`, tests):** Strict TypeScript contracts mirroring M1-E Pydantic schemas, strict `{8,12,13,14}` GS1 Mod-10 validator, pure formatters preserving `"0.0000"` vs `null`, `fetchProductByBarcode` with `INTERNAL_API_URL` server-only isolation and M1-E error mapping (`422`/`404`/`502`/`503`/`500` + `Retry-After`).
  - **Stage 2 (`app/layout.tsx`, `app/page.tsx`, `app/globals.css`, `components/layout/`, `components/lookup/`, `components/ui/`):** Responsive light-theme app shell (`Header`, `Footer`), primary manual barcode lookup form (`BarcodeEntryForm`) with duplicate-submit lock and `<Activity>` Back-navigation cleanup, and secondary `/health` indicator (`HealthStatusIndicator`).
  - **Stage 3 (`lib/product-view.ts`, `app/product/[barcode]/page.tsx`, `components/product/`):** Next.js 16 SSR + `<Suspense>` (`Partial Prerender`) product detail page covering identity + standard `<img>` (`referrerPolicy="no-referrer"`), 3-basis nutrition tables (`100g`/`100ml`/`serving`), nested/raw/unparseable ingredients, conservative allergen disclosures/conflicts/`__all__` unknown fallback, OFF listing completeness & provenance metadata, and actionable `ProductErrorView` states.
  - **Stage 4 (`lib/urls.ts`, `app/not-found.tsx`, `app/product/[barcode]/error.tsx`, Stage 3 cleanups, `tests/urls.test.ts`):** Extracted client-safe `isSafeHttpUrl` into `lib/urls.ts` so `ProductImage.tsx` avoids importing server API modules, added branded `app/not-found.tsx` and sanitized `ProductRouteError` boundary (`error.tsx`), added deterministic image key reset in `ProductIdentityCard.tsx` and non-whitespace `raw_text` check in `IngredientsSection.tsx`.

### Verification
- `npm test` (`frontend/scripts/run-tests.mjs`): **32 passed, 0 failed, 0 skipped** (`api`, `barcode`, `formatters`, `urls`, `product-view`).
- `npm run lint` (`eslint`): **passed** (`0` errors, `0` warnings).
- `npm run type-check` (`tsc --noEmit`): **passed**.
- `npm run build` (`next build` with `cacheComponents: true` & `partialPrefetching: true`): **passed** (`/` static `○`, `/_not-found` static `○`, `/product/[barcode]` partial prerender `◐`).
- Client bundle scan (`.next/static/**/*.js`): **0 matches** for `INTERNAL_API_URL`.
- Boundary render verification (`react-dom/server`): confirmed `NotFound` and `ProductRouteError` render cleanly with zero internal error/digest/env leakage.
- Isolated full-stack E2E check (`Next.js` ↔ real `M1-E FastAPI` ↔ disposable `PostgreSQL 16` DB with `httpx.MockTransport` for OFF v3): verified `/`, `/health`, `/product/3017620422003` (`cache_miss_fetched` then `fresh_hit` from Postgres), `422 INVALID_BARCODE`, `404 PRODUCT_NOT_FOUND`, and `/unknown-route-stage4` (`404` branded page); disposable test DB dropped afterward.
- `git diff --check`: **passed**.
- **Limitation:** Live Chrome browser automation (`chrome_devtools`) was blocked because Chrome remote debugging (`DevToolsActivePort`) was unavailable in this environment; interactive desktop (`1280px`) and mobile (`375px`) browser inspection remains a manual verification checklist.

### Git & Milestone Boundaries
- No staging, commit, or push occurred; `HEAD` remains at `cfa70e6` (ahead `13` of `origin/main`).
- Milestone 2 (`/scan`, camera barcode scanning) and Milestone 3 (scoring engine) remain unstarted.

---

## 2026-12-12 — Milestone 2 (Stages 1–3): Camera Barcode Scanning & /scan Integration (Pending Commit)

### Completed
- Recorded M1-Frontend local commit baseline: `0b37086` (`feat(frontend): complete M1-Frontend barcode lookup and product UI`).
- Implemented M2 Camera Barcode Scanning across three reviewed stages without backend changes, scan history, uploads, or M3 scoring:
  - **Stage 1 (`package.json`, `package-lock.json`, `lib/scanner.ts`, `tests/scanner.test.ts`, `scripts/run-tests.mjs`, `.github/workflows/ci.yml`):** Installed `@zxing/browser@0.2.1` (peer `@zxing/library@0.23.0`), updated CI `frontend-lint-test` Node.js from `20` to `24` LTS, implemented pure environment/capability probing (`insecure_context`, `camera_api_unavailable`, `native_detector_unavailable`, `native_formats_unsupported`, `native_init_failed`), `DOMException` classification, `configureZxingReader` restricted to `[EAN_8, UPC_A, EAN_13]`, and `normalizeScannedBarcode(rawValue, detectedFormat)` requiring explicit format metadata and excluding `UPC-E` before `safeValidateBarcode()`.
  - **Stage 2 (`lib/scanner-controller.ts`, `components/scanner/{useBarcodeDetector,BarcodeScanner}.tsx`, `tests/scanner-controller.test.ts`):** Implemented session-scoped `SessionResources` lifecycle controller (`video.play()` failure → `stream_error`, single-stream ZXing fallback, `sessionId` race protection across `getUserMedia`/`OverconstrainedError`/enumeration/probe/`loadZxing`/`decodeFromStream`/late callbacks, duplicate-navigation lock, `visibilitychange`/`pagehide`/unmount cleanup) and accessible `BarcodeScanner` UI with explicit `"Start camera"` control and `BarcodeEntryForm` fallback.
  - **Stage 3 (`app/scan/page.tsx`, `components/layout/Header.tsx`, `app/page.tsx`):** Added `/scan` App Router page, `"Scan"` header link, and `"Scan with camera"` home CTA, and promoted `D-007` to `Approved`.

### Verification
- `npm ci` (`frontend/`): passed (`537` packages, zero `EBADENGINE` warnings).
- `npm test` (`frontend/scripts/run-tests.mjs`): **53 passed, 0 failed, 0 skipped** (`21` new M2 tests across `scanner.test.ts` and `scanner-controller.test.ts`).
- `npm run type-check` (`tsc --noEmit`): **passed**.
- `npm run lint` (`eslint`): **passed** (`0` errors, `0` warnings).
- `npm run build` (`next build`): **passed** (`/` static `○`, `/scan` static `○`, `/_not-found` static `○`, `/product/[barcode]` partial prerender `◐`).
- `/scan` SSR & chunk-isolation verification (`verify_scan_route.mjs` against `next start`): **passed** — confirmed `/` includes `href="/scan"` and `"Scan with camera"` with zero ZXing or `INTERNAL_API_URL` leakage, and `/scan` renders `"Start camera"`, on-device notice, and `BarcodeEntryForm`.
- `git diff --check`: **passed**.
- **Limitation:** Real-device hardware camera scanning, permission-denied browser prompts, and mobile Safari/Android video playback remain outstanding for manual device verification.

### Git & Milestone Boundaries
- No staging, commit, or push occurred; `HEAD` remains at `0b37086` (`14` ahead of `origin/main`).
- Milestone 3 (scoring engine) remains unstarted and blocked on scoring formula approval.

---

## 2026-12-12 — Milestone 3 Stage 1 (Documentation Only): Provisional Scoring Methodology v1.0.0 Draft

### Completed
- Recorded M2 local commit baseline: `8ca805a` (`feat(scanner): complete M2 camera barcode scanning`, 19 files).
- Completed planning review (`v1`–`v16`) and drafted **M3 Stage 1 (Documentation Only)** with zero application code, schema, migration, or dependency changes:
  - **Created & revised [`docs/SCORING_METHODOLOGY_V1.md`](SCORING_METHODOLOGY_V1.md):** Recorded the provisional & unvalidated OWL's Nest `v1.0.0` methodology specification (`Nmax = 40`, `Pmax = 10`, `net = N - P in [-10, 40]`, span `50`, deliberate deviation from UK FSA/Ofcom via strict `N >= 11` protein cap, exact 3-step `Decimal` rounding, `A`–`E` presentation bands with ascending `{grade_min}–{grade_max}` intervals, omitted confidence scoring with factual disclosures only, mandatory public UI non-claim safeguards, explicitly planned `/about/scoring` and future `engine_version = "v1.0.0"` wording, complete `general_solid_foods_100g` and hybrid `non_dairy_beverages_100ml` tables [beverage eligibility explicitly **unvalidated** pending accepted category provenance + `"100ml"` fixtures], verified M1-C `NormalizedNutritionItem`/`ProductNutrition` `notes` mapping, `sugar_basis` Step 3 & non-contradiction invariants, absent nutrient-row rules, pre-unit/comparability `known` `sugars` `Decimal` validation at Section 3.3 Step 1 / Gate 4b, Gate 1(v) split into raw `nutriments` `Mapping` `(v-a)` vs. normalized duplicate-slot `(v-b)` preserving evaluated Gate 1(iii)–(iv) `categories_tags_state`, strict exact lowercase `source_key` matching failing closed on unknown/whitespace-padded/case-variant keys + deterministic absent/empty-recognized `{"user": {"tags": []}}`/unknown/populated `tags_sources.categories` rules, Gate 3 zero-rows-on-basis vs. Gate 4e individual missing required nutrients disambiguation, 9-step ordered derived-upstream validation sequence, ordered Gate 1–5 precedence with structural Gate 1(i)–(v) before `EXCLUSION_TAGS`, authorizing synthetic normalized/`raw_payload` fixtures for Stage 2 engine tests while live OFF integration remains blocked, separating Stage 2 vs. Stage 3+ dependencies in Section 9, bounded `MAX_RAW_SCHEMA_SANITIZE_DEPTH = 4` + recursive `_canonicalize_for_hash` explicitly excluding `data_quality_warnings`, pinned Section 6.2 `taxonomy_hash`/`tag_source_rule_hash` SHA-256 digests, **planned Stage 2** test matrix [`Section 8.2`, not yet implemented/executed], ICMR-NIN `25–30 g/day` practical sugar intake restriction + separate `< 5%` daily-energy added-sugar contextual citation, and expanded worked examples 1–8).
  - **Drafted [`docs/DECISIONS.md`](DECISIONS.md) (`D-015`):** Recorded the provisional `v1.0.0` methodology specification, Stage 1 review revisions, and unresolved dependencies.

---

## 2026-12-13 — Milestone 3 Stage 1 (Documentation Only): Live OFF v3.6 Fixture Check

### Completed
- **Live OFF v3.6 fixture check (`2026-12-13`):** Verified `/api/v3.6/product/{barcode}.json` fixtures confirming `product_type == "food"` on solids (`8076800195057`, `3228857000852`) and non-dairy beverages (`5449000000996`, `3057640257773`, `9002490100070`, `3124480191182`) while keeping `non_dairy_beverages_100ml` eligibility unvalidated (`0` of `4` qualified), and recorded the live OFF v3.6 findings (`2026-12-13`) in [`docs/SCORING_METHODOLOGY_V1.md`](SCORING_METHODOLOGY_V1.md) and [`docs/DECISIONS.md`](DECISIONS.md) (`D-015`).

---

## 2026-12-14 — Milestone 3 Stage 1 Acceptance, Option B Addendum & Mandatory Adapter-Contract Clarification (Documentation Only)

### Completed
- **Recorded initial Stage 1 documentation baseline acceptance (`2026-12-14`):** Marked initial M3 Stage 1 methodology documentation accepted in `D-015`, [`docs/SCORING_METHODOLOGY_V1.md`](SCORING_METHODOLOGY_V1.md), and [`docs/ROADMAP.md`](ROADMAP.md) while keeping Stage 2+ unauthorized.
- **Applied & accepted Option B Stage 1 Documentation Addendum + Mandatory Adapter-Contract Clarification (`2026-12-14`, docs only):** Added `raw_product_type` as the `19`th canonical top-level key via shared `_encode_raw_product_field(raw_payload, field_name)` + bounded `_sanitize_non_json_schema_value()`, enforced exact built-in `type(v) is str and v == "food"` (Gate 1(i)) and `type(v) is int and v == 1004` (Gate 1(ii)) while distinguishing custom `str`/`int` subclasses (`__str_subclass__`/`__int_subclass__`) and `Enum` (`StrEnum`/`IntEnum`) both top-level and nested, defined scalar-preserving invalid numeric-value hash semantics (`_encode_nutrient_slot_value` preserving distinct invalid scalars via `__invalid_scalar__:*` while keeping documented type-only equivalence `__invalid_type__:<module>.<qualname>` solely for non-scalar objects), pinned the mandatory keyword-only `build_scoring_input(normalized_product, *, raw_payload: Mapping[str, Any], ...)` adapter contract (no default and zero silent fallback; Gate 1(i), Gate 1(ii), and hashing derive raw fields exclusively from supplied `raw_payload`, never reconstructing from `NormalizedProduct.product_type`, `NormalizedProduct.source_schema_version`, `raw_payload_dict()`, or `OFFProductRaw.model_dump()`; preserves raw vs. normalized distinction; Stage 2 uses explicit raw-payload fixtures + adversarial raw-type tests with zero M1/cache-hit/DB modifications, while Stage 3 requires explicit `OFFFetchedProduct.raw_payload`/`ProductSourceRecord.raw_payload` propagation, PostgreSQL `JSONB` round-trip verification for raw `schema_version`, and live-fetch vs. cache-hit parity), recorded the two nested-subclass encoder clarifications (`__float_subclass__` wrapper key and nested `list`/`dict`/`Mapping` subclass checks) as mandatory Stage 2 implementation/test details without changing any accepted vectors, specified the Stage 2 acyclic `Level 0–5` module DAG (`types.py` → `hashing.py` → `taxonomy.py` → `{adapter.py, v1.py}` → `registry.py` [`get_scoring_engine` common dispatch for `evaluate_score`, `compute_input_hash`, `serialize_scoring_input`] → `__init__.py`), specified `adapter.py` verbatim `source_api_version` (`"v3"` vs. `"v3.6"`) & provenance preservation without coercion/repair, preserved all `16` Section 8.1 SHA-256 vectors (`Cases 1–4`, `5A–5D`, `6A–6E`, `7A–7B`; `Case 5A != Case 7A`) and both rule hashes unchanged (`taxonomy_hash`, `tag_source_rule_hash`), and added dedicated `backend/tests/test_scoring_adapter.py` + `uv run pytest -v --cov=app/services/scoring --cov-branch --cov-report=term-missing tests/test_scoring_adapter.py tests/test_scoring_hashing.py tests/test_scoring_taxonomy.py tests/test_scoring_v1.py` (`>= 95%` statements, `>= 92%` branches, `100%` on `hashing.py` & `registry.py`) to the **planned Stage 2** test specification (`Section 8.2`, not yet implemented).
- **Synchronized tracking docs:** Updated `AI_CONTEXT.md`, `docs/PROJECT_STATUS.md`, `docs/ROADMAP.md` (explicit Stage 1–5 deliverables, dependencies, exclusions, Stage 1 initial baseline `[x]` & Option B addendum + adapter-contract clarification `[x]` & Gate 1(v) 21-key addendum `[x]` accepted `2026-12-14`, while keeping explicit Stage 2 authorization `[ ]`, deferred Stage 2 / Stage 3+ decisions `[ ]`, and Stages 2–5 `[ ]` unchecked), `docs/WORK_LOG.md`, and `docs/PROMPT_LOG.md`.
- **Applied & accepted Gate 1(v) Canonical Hash-Completeness Addendum (`2026-12-14`, docs only):** Expanded `ScoringInput` / Section 6.2 from `19` to `21` canonical keys by adding `raw_nutriments_state` (`"not_evaluated"` \| `"missing"` \| `"null"` \| `"present_mapping"` \| `"invalid_type:..."`) and `duplicate_nutrition_rows` (`tuple[ScoringDuplicateRowSnapshot, ...]` carrying both duplicate-row evidence and unsupported-slot evidence under strict Gate 1 precedence: only after Gates 1(i)–(iv) pass AND `raw_nutriments_state == "present_mapping"`), enforced strict `type(v) is str | None` duplicate-slot grouping via `_slot_group_key(..., row_index=idx)` with `("unsupported", row_index)` positional sentinel (zero `__eq__`/`__hash__`/`repr()` or runtime-type grouping), enforced type-safe `resolve_derivation_rule_version` (`Literal["m1c-v1"] | None`), recalculated all `16` existing Section 8.1 SHA-256 vectors + added `Case 6F`, `Case 6G`, `Case 6H`, `Case 6H_alt`, `Case 6I`, `Case 6I_mult3`, and `Case 6J` (`23/23` unique hashes, preserving `taxonomy_hash` and `tag_source_rule_hash`), and documented the Stage 2 obligation to reproduce all `23` accepted vectors through the actual adapter, canonicalizer, and registry implementation.

### Verification
- Performed read-only boundary audit tracing `raw_product_type` & `raw_schema_version` through `schemas.py`, `mapper.py`, `normalisation.py`, `normalization_types.py`, `product_lookup.py`, and ORM models (`2026-12-14`), completed independent review & acceptance bookkeeping (`2026-12-14`), independently recomputed & verified both unchanged rule hashes (`taxonomy_hash`, `tag_source_rule_hash`) and all `16` Option B vectors, and executed document-level SHA-256 verification across all `23` pre-constructed `21`-key Section 8.1 payloads in `docs/SCORING_METHODOLOGY_V1.md` confirming both **exact match against each case's documented expected digest (`23/23` matched)** and **pairwise uniqueness (`23/23` unique, `Case 5A != Case 7A`)** — strictly document-level verification of pre-constructed payloads, distinct from end-to-end reproduction through the actual `adapter.build_scoring_input()` and `_canonicalize_for_hash()`, which remains a mandatory Stage 2 test requirement), verified `openspec validate --all`, and ran `git diff --check`.
- Confirmed zero backend/frontend source code, test implementation, migration, dependency, or config modifications.

### Git & Milestone Boundaries
- **Status:** **M3 Stage 1 initial baseline accepted `2026-12-14`; Option B Stage 1 documentation addendum + mandatory adapter-contract clarification accepted `2026-12-14` (methodology remains provisional, unvalidated, and non-official/non-clinical)**; **Stage 2+ implementation Not Started — Not Authorized** (requires separate explicit approval).
- No staging, commit, or push occurred; `HEAD` remains at `8ca805a` (`15` ahead of `origin/main`).

---

## 2026-12-14 – 2026-12-16 — CI Fix (`462ed9f`), M3 Stage 2 (`f9657a6`), Phase 3A Evidence Collection, Proposal A (`56a9cff`) & Stage 3A.1 Provenance/v3.6 Decision (`D-020`)

### Work done
- **CI Reliability & Stage 1 Publish (`8f57027`, `462ed9f`):** Committed & pushed M3 Stage 1 docs (`8f57027`); fixed GitHub Actions Run #1 (`49263758438`) failures in `462ed9f` by adding CI PostgreSQL migration execution, `next typegen && tsc --noEmit`, `next build`, and `@fission-ai/openspec@2.3.0` (CI Run #2 `49267014376` passed).
- **M3 Stage 2 (`f9657a6`):** Implemented and pushed pure scoring engine package (`backend/app/services/scoring/{types,hashing,taxonomy,adapter,v1,registry,__init__}.py`) and 4 Stage 2 test suites (`test_scoring_{adapter,hashing,taxonomy,v1}.py`), reproducing all `23` accepted reference vectors (CI Run #3 `49382986798` passed). Left unwired from M1 lookup/DB/API.
- **M3 Phase 3A OFF v3.6 Collection (`2026-12-15`, untracked `backend/tests/fixtures/off_v3_6/`):** Collected `20` sanitized OFF v3.6 fixtures (`13` complete, `7` partial; `phase3a-manifest-v2`, `collection_log.json` SHA-256 `326c1e7c04f9c979e1b5fd14c8940040bf1b5c863cc4347d25b09b4e77ad04e7`, `COLLECTION_REPORT.md`), formally accepted. Empirical findings: `0/20` qualify through Stage 1/2 category allowlists (`"packaging"`, `"manufacturer"`, `"rules"` only), `19/20` have `nutriments: {}` (`1/20` missing `nutriments`), nutrient data sits under `nutrition.aggregated_set.nutrients` with split `source_per` bases and `source: "estimate"`, and trace vitamins (`3.57e-09 g`) collapse under `NUMERIC(12, 4)`.
- **Proposal A (`56a9cff`):** Implemented, audited, committed, and pushed end-to-end decimal precision preservation (`_normalize_nutrition_decimal` via `Decimal.as_tuple()` up to `24` significant fractional digits and `< 10^8`, unconstrained `Numeric()` + `ck_product_nutrition_value_magnitude` via Alembic `0002_product_nutrition_precision.py`, bounded fixed-point serializer in `schemas/product.py`, preserving legacy OFF v3 semantics & `m1c-v1` `0.0001` derivations). Persistent local DB `owls_nest` remained intentionally untouched at `0001`.
- **Overall Project Audit & Stage 3A.1 Decision Baseline (`D-020`, Docs Only — Accepted `2026-12-16`):**
  - Verified GitHub Actions Run #4 (`49609587711`) for `56a9cff` completed with `WORKFLOW_RUN_CONCLUSION_SUCCESS` (`45s`) across `Backend — Lint & Test`, `Frontend — Lint & Test`, and `OpenSpec — Validate`.
  - Audited `openfoodfacts/openfoodfacts-server` `docs/api/ref-api-and-product-schema-change-log.md`: confirmed `tags_sources` (`packaging`, `rules`) in `Schema 1004 / API v3.6` without an authoritative verification contract equating `"manufacturer"` to `"packager"`.
  - Finalized and accepted `D-020` alongside synchronized `docs/PROJECT_STATUS.md`, `docs/ROADMAP.md`, `docs/DECISIONS.md` (`D-015` status alignment + `D-020`), keeping implemented Stage 2 `v1.0.0` (`f9657a6`, unwired) frozen and reproducible; isolating **Proposal B** (which may preserve `"manufacturer"`, mixed `tags_sources`, and all unknown provenance keys without silently discarding them or modifying frozen `v1.0.0` scoring rules or taxonomy) from **Stage 3B** (requiring a separately approved `v1.1.0` methodology addendum and Stage 3B authorization); enforcing deterministic fail-closed scoring eligibility whenever unknown provenance source keys participate in category provenance data alongside independent exclusion evaluation for all category tags; clarifying Proposal B's streaming/token-level bounded JSON parser (`MAX_BYTES` pre-parse; `MAX_DEPTH`, `MAX_CONTAINER_ELEMENTS`, `MAX_TOTAL_NODES` during parsing before tree allocation; bounded numeric tokens; exact `Decimal`, explicitly disallowing `json.loads(parse_float=Decimal)` + post-parse checks as pre-allocation enforcement); and confirming planned default-disabled config flags (`scoring_compute_enabled` in Stage 3B; `scoring_public_exposure_enabled` in Stage 4) do not yet exist in `backend/app/config.py`.

### Files modified (Stage 3A.1 — Docs Only)
- `docs/DECISIONS.md` (`D-015` note/status alignment + new `D-020`)
- `docs/PROJECT_STATUS.md`
- `docs/ROADMAP.md`
- `docs/WORK_LOG.md`

### Verification
- Proposal A (`56a9cff`, pre-push verification on exact committed code): Ruff (`check` + `format --check`) passed; isolated ephemeral `0002` PostgreSQL `pytest -v` (`334 passed, 0 failed, 0 skipped`, `97%` coverage); standard dev DB (`owls_nest` on `0001`) `332 passed, 2 skipped`; frontend `eslint`, `next typegen && tsc --noEmit`, `55/55` `node:test`, `next build` passed.
- GitHub Actions Run #4 (`49609587711`) on `56a9cff`: `SUCCESS` across all 3 jobs (`backend-lint-test`, `frontend-lint-test`, `openspec-validate`).
- Independent review formally **accepted M3 Stage 3A.1 / `D-020` (`2026-12-16`, docs only)**; `SCORING_METHODOLOGY_V1.md` and historical `WORK_LOG.md` entries preserved untouched.
- All `23` Phase 3A artifacts untouched (`collection_log.json` SHA-256 `326c1e7c04f9c979e1b5fd14c8940040bf1b5c863cc4347d25b09b4e77ad04e7`).
- Proposal B (`Stage 3B-Pre`) and Stage 3B (`v1.1.0`) remain **Not Started — Not Authorized**.

---

## 2026-12-17 – 2026-12-21 — Stage A Commits (`e16afac`, `2e5700f`), Stage B/B2 DB Upgrade (`0002`), & Proposal B Phase 1A Acceptance

### Work done
- **Stage A — Commit Hygiene (`e16afac`, `2e5700f`):** Committed accepted Stage 3A.1 docs (`e16afac`: `docs(m3): accept Stage 3A.1 D-020 provenance baseline`) and all `23` Phase 3A artifacts with scoped `.gitattributes` binary preservation (`2e5700f`: `test(fixtures): add accepted Phase 3A OFF v3.6 evidence corpus`), leaving `20/20` fixture SHA-256 hashes and `collection_log.json` intact.
- **Stage B & B2 — Local PostgreSQL Verification & Migration `0002`:** Verified `owls_nest_db` (`postgres:16-alpine`) at revision `0001`, applied `alembic upgrade 0002` (`0002_product_nutrition_precision`), and verified unconstrained `product_nutrition.value_numeric` + `ck_product_nutrition_value_magnitude`.
- **Proposal B Design Closure & Phase 1A Execution (`2026-12-17` – `2026-12-21`):** Accepted Proposal B Revision 11 + Five Final Clarifications design baseline, then implemented and finalized **Phase 1A** (bounded JSON parser, canonical serializer, exact-Decimal hashers):
  - Created pure-Python iterative RFC 8259 parser (`bounded_json.py`) enforcing `MAX_BYTES` (`2 MiB`) pre-decode and `MAX_DEPTH` (`32`), `MAX_CONTAINER_ELEMENTS` (`10_000`), `MAX_TOTAL_NODES` (`100_000`), `MAX_KEY_CHARS` (`4_096`), `MAX_STRING_CHARS` (`262_144`), `MAX_TOTAL_STRING_CHARS` (`2 MiB`), `MAX_NUMBER_CHARS` (`128`), and `MAX_ABS_EXPONENT` (`1_000`) incrementally before tree completion.
  - Implemented exact `Decimal` mode (`parse_float="decimal"`, `reject_duplicate_keys=True`), legacy v3 mode (`parse_float="float"`, `reject_duplicate_keys=False`, failing closed on float overflow/`NaN`/`Infinity`), context-independent `canonicalize_source_snapshot`, `dumps_exact_json`, `compute_source_snapshot_hash`, and `compute_observation_set_hash`.
  - Completed M-01 + I-01 correction aligning parse-time `abs(tup.exponent)` and nonzero `abs(dec.adjusted())` checks (`<= limits.max_abs_exponent`) with `_exact_int_or_decimal_token` / `_canonicalize_int_or_decimal`, and capped `BoundedJsonLimits` at canonical upper bounds (`max_depth <= 32`, `max_number_chars <= 128`, `max_abs_exponent <= 1000`) while preserving stricter custom limits.

### Untracked Phase 1A files (accepted & closed)
- `backend/app/integrations/open_food_facts/bounded_json.py`
- `backend/tests/test_bounded_json.py`
- `backend/benchmarks/test_bounded_json_bench.py`

### Verification & baseline integrity
- `ruff check .` → `All checks passed!`; `ruff format --check .` → `73 files already formatted`.
- `pytest tests/test_bounded_json.py tests/test_off_mapper.py -v` → **62 passed, 0 failed** (`96%` coverage on `bounded_json.py`).
- `pytest -o addopts="" benchmarks/test_bounded_json_bench.py -v` → **4 passed** (`dense_decimal_dict`: `0.5544s` / `8.23 MiB`; `wide_and_deep_containers`: `0.1228s` / `1.75 MiB`; `supplementary_unicode_strings`: `0.0079s` / `8.68 MiB`; `max_numeric_tokens`: `0.1564s` / `2.82 MiB` — all `< 1.0s`, `< 16.0 MiB`).
- M-01 & custom-limit probes passed (`0.0000000001e-995` and `100000e998` rejected during parsing with `OFFMalformedResponseError`; `max_depth=33`, `max_number_chars=129`, `max_abs_exponent=1001` rejected at construction; stricter custom limits verified parser-to-serializer parity).
- Phase 3A integrity: `20/20` fixture hashes matched `manifest.json`; `collection_log.json` SHA-256 unchanged (`326c1e7c04f9c979e1b5fd14c8940040bf1b5c863cc4347d25b09b4e77ad04e7`).
- `alembic current`: `0002 (head)`; Git `HEAD`: `2e5700f4b0f1fbe63ca4a6fea6b282cf0040cde2` (`main...origin/main [ahead 2]`, `0` staged changes).

### Authorization boundaries
- **Phase 1A is formally ACCEPTED and closed (`2026-12-21`).** Do not modify Phase 1A implementation files.
- **Proposal B Phases 1B–1C** (OFF v3.6 client/mapper integration, `nutrition.aggregated_set.nutrients` normalizer, provenance metadata preservation, schema `0003`) and **Stage 3B (`v1.1.0`)** remain **Not Started — Not Authorized**.
- Stage 2 scoring, Phase 3A fixtures, database schema (`0002`), and application configuration remain unchanged; no staging, committing, pushing, or deployment authorized.

---

## 2026-12-21 – 2026-12-22 — Proposal B Phases 1B & 1C Acceptance, Migration `0003`, & Commit Preparation

### Work done
- **Phase 1B (ACCEPTED `2026-12-21`):** Implemented dual `/api/v3.6/` 32-field client/mapper/schemas (`config.py` with `off_v36_enabled=False`, `client.py`, `mapper.py`, `schemas.py`), `nutrition_v36.py`, and `normalisation.py` / `normalization_types.py` updates (exact `Decimal` v3.6 ingestion, per-nutrient `source_per`, `estimate`/modifier exclusion, distinct `"manufacturer"` & unknown `tags_sources` preservation without modifying frozen `v1.0.0` scoring rules or taxonomy). Verified `141` focused tests and `374 passed, 25 skipped` full backend suite.
- **Phase 1C (ACCEPTED `2026-12-22`):** Implemented PostgreSQL snapshot/observation persistence and Proposal B Revision 19 concurrency fencing:
  - Added [`backend/app/models/nutrition_observation.py`](../backend/app/models/nutrition_observation.py) (`ProductNutritionObservation`: 24 columns, `uq_obs_source_set_obs_ordinal`, `ix_obs_source_record_id`, 22 `ck_obs_*` constraints matching `_OBSERVATION_HASH_FIELDS`), updated [`backend/app/models/source_record.py`](../backend/app/models/source_record.py) and [`backend/app/models/__init__.py`](../backend/app/models/__init__.py) (`ck_source_record_claim_state_consistency`, snapshot/generation/version/lease/cooldown columns).
  - Added [`backend/alembic/versions/0003_proposal_b_source_snapshots_and_observations.py`](../backend/alembic/versions/0003_proposal_b_source_snapshots_and_observations.py) (`down_revision="0002"`) with upgrade prechecks, Option B2 cooldown backfill exempting `local_rate_limit` (`last_refresh_attempt_at IS NULL`), and fail-closed `downgrade()` refusing rollback when `v3.6` rows or observations exist. Applied `alembic upgrade head` on local PostgreSQL 16 (`0002 -> 0003`).
  - Updated [`backend/app/services/product_lookup.py`](../backend/app/services/product_lookup.py) with `AttemptIdentity` / `FetchedSnapshotResult` separation, production DB `clock_timestamp()` evaluation alongside `now_fn` test clock injection, strict global lock order (`products FOR NO KEY UPDATE` -> `product_source_records FOR UPDATE` -> children -> `data_provenance_log`), `_persist_cache_miss_or_p2_conflict` (`P2a`/`P2b` pre-rollback DTO materialization + `tx.rollback()`/`P2c`/`P2d`/`P2-Malformed`), `_attempt_refresh_claim` Path A/B, `_persist_fenced_refresh_success` (`A1`/`A2a`/`A2b`/`A-Renewal` + `Branch C`), `_persist_fenced_refresh_failure` (`Branch D` preserving `last_refresh_attempt_at` + separate `cooldown_until`), standalone `verify_committed_observations_readonly` (`REPEATABLE READ READ ONLY` with `40001` retry), `renormalize_source_record_offline` (`P4` `raw_payload::text` Decimal decode, `source_revision` preservation, active `-1ms` claim rotation), and legacy OFF `v3` child-replacement parity (`same_snapshot = False` when `source_snapshot_hash is None`).
- **Independent Audit (`2026-12-22`):** Read-only audit returned **ACCEPT** (zero implementation defects found) and documented six non-blocking live PostgreSQL concurrency/fault-injection hardening test gaps for follow-up.

### Files created / modified (all uncommitted; `0` staged)
- **Phase 1A (3 untracked):** `backend/app/integrations/open_food_facts/bounded_json.py`, `backend/tests/test_bounded_json.py`, `backend/benchmarks/test_bounded_json_bench.py`.
- **Phase 1B (1 untracked, 10 modified):** `backend/app/services/nutrition_v36.py` (new), `backend/app/config.py`, `backend/app/integrations/open_food_facts/{client,mapper,schemas}.py`, `backend/app/services/{normalisation,normalization_types}.py`, `backend/tests/{test_config,test_normalisation,test_nutrition_v36,test_off_client,test_off_mapper}.py` (`test_nutrition_v36.py` new).
- **Phase 1C (3 created, 7 modified):** `backend/alembic/versions/0003_proposal_b_source_snapshots_and_observations.py` (new), `backend/app/models/nutrition_observation.py` (new), `backend/tests/test_proposal_b_db.py` (new), `backend/app/models/{__init__,source_record}.py`, `backend/app/services/product_lookup.py`, `backend/tests/{test_migrations,test_models,test_product_lookup_db,test_product_lookup_unit}.py`.
- **Documentation Closure (3 modified):** `docs/PROJECT_STATUS.md`, `docs/ROADMAP.md`, `docs/WORK_LOG.md`.

### Verification (PostgreSQL 16 live at `0003 (head)`)
- `.venv\Scripts\ruff.exe format --check app tests` → **`71 files already formatted`**.
- `.venv\Scripts\ruff.exe` check `app tests` → **`All checks passed!`**.
- `.venv\Scripts\alembic.exe current` → **`0003 (head)`**; `.venv\Scripts\alembic.exe check` → **`No new upgrade operations detected.`**.
- Focused suite (`test_migrations.py`, `test_models.py`, `test_product_lookup_unit.py`, `test_product_lookup_db.py`, `test_proposal_b_db.py`, `test_products_integration_db.py`): **`49 passed in 23.46s`**.
- Full backend suite (`pytest tests/ -q --no-cov`): **`411 passed in 26.53s`** (`0` failed, `0` skipped).
- Phase 3A hashes: `20/20` fixtures verified against `manifest.json`; `collection_log.json` SHA-256 unchanged (`326c1e7c04f9c979e1b5fd14c8940040bf1b5c863cc4347d25b09b4e77ad04e7`).
- Frozen baselines verified untouched (`git diff HEAD` empty): `backend/app/services/scoring/`, `0001`, `0002`, `models/nutrition.py`, `nutrition_processor.py`, `schemas/product.py`; `settings.off_v36_enabled == False`.

### Follow-Up Verification Items (Not Yet Tested on Live PG)
1. Cross-process / split-`KeyedLockRegistry` concurrent `lookup()` cold-cache `P2b`/`P2d` race.
2. Lease expiry occurring *during* a `product_source_records FOR UPDATE` row-lock wait in live PostgreSQL.
3. End-to-end live PG `v3.6` `lookup()` refresh exercising `A-Renewal` Step 8 failure rollback on corrupted observation rows.
4. Barrier-interleaved `P3` active worker vs `P4` `-1ms` claim rotation race on live PG.
5. Live PG fault injection triggering Step 7 `ObservationIntegrityError` rollback in `P2a`/`P2c`/`P3`/`P4`.
6. Live PG `40001` serialization retry in `verify_committed_observations_readonly`.

### Proposed Commit Plan (Pending Explicit Developer Authorization)
1. **Commit 1A — Bounded JSON Parser (`feat(off): add bounded iterative JSON parser and canonical snapshot hashing`):**
   - `backend/app/integrations/open_food_facts/bounded_json.py`, `backend/tests/test_bounded_json.py`, `backend/benchmarks/test_bounded_json_bench.py`.
2. **Commit 1B — OFF v3.6 Ingestion & Provenance (`feat(off): add OFF v3.6 client contract and nutrition/provenance normalization`):**
   - `backend/app/config.py`, `backend/app/integrations/open_food_facts/{client,mapper,schemas}.py`, `backend/app/services/{nutrition_v36,normalisation,normalization_types}.py`, `backend/tests/{test_config,test_nutrition_v36,test_normalisation,test_off_client,test_off_mapper}.py`.
3. **Commit 1C — Persistence, Migration `0003` & Fencing (`feat(lookup): add migration 0003, observation audit integrity, and Rev19 fencing`):**
   - `backend/alembic/versions/0003_proposal_b_source_snapshots_and_observations.py`, `backend/app/models/{__init__,nutrition_observation,source_record}.py`, `backend/app/services/product_lookup.py`, `backend/tests/{test_migrations,test_models,test_product_lookup_db,test_product_lookup_unit,test_proposal_b_db}.py`.
4. **Commit 1D — Proposal B Documentation Closure (`docs(proposal-b): record Phases 1A-1C acceptance and follow-up test items`):**
   - `docs/PROJECT_STATUS.md`, `docs/ROADMAP.md`, `docs/WORK_LOG.md`.

### Git & Milestone Boundaries
- No staging, committing, pushing, or deployment executed; `HEAD` remains at `2e5700f4b0f1fbe63ca4a6fea6b282cf0040cde2` (`0` staged changes).
- Stage 3B (`v1.1.0`) remains unauthorized.

---

## 2026-12-22 — Phase 1C Local Commits (`81a3333`–`d6569e8`), Six Follow-Up PostgreSQL Hardening Tests & Independent Audit

### Work done
- **Local Commits 1A–1D Executed:** Created four sequential local commits (`81a3333` Phase 1A, `ff2691c` Phase 1B, `f391ef9` Phase 1C, `d6569e8` Proposal B doc closure; `main...origin/main [ahead 6]`, unpushed).
- **Added 6 Live PostgreSQL Concurrency & Fault-Injection Tests in `backend/tests/test_proposal_b_db.py` (`+621 lines`, test-only scope):**
  1. `test_live_db_split_registry_multiprocess_cold_cache_p2b_and_p2d`: Two independent `ProductLookupService` instances (`KeyedLockRegistry` x2) racing cold-cache `lookup()` into PG (`8076800195057` -> `P2a`+`P2b`, `3228857000852` -> `P2a`+`P2d` fresh protection; `write_version=1`, `prov_cnt=1`). *Limitation: runs two services in one asyncio event loop rather than separate OS processes.*
  2. `test_live_db_lease_expires_while_blocked_on_source_record_for_update`: Concurrent PG blocker holds `product_source_records FOR UPDATE` while worker waits inside PG lock (verified via `pg_blocking_pids()` + `wait_event_type == 'Lock'`) past 2s `clock_timestamp()` lease; worker fences (`Branch C`). *Timing note: relies on real 2s wall-clock lease wait.*
  3. `test_live_db_v36_lookup_a_renewal_rollback_on_corrupted_observations`: Mutates committed `ProductNutritionObservation` row in PG, invokes live `v3.6` `lookup()`, asserts `A-Renewal` Step 8 raises `ObservationIntegrityError` and rolls back (`write_version=2`, `source_revision=1`, `prov_cnt=1`).
  4. `test_live_db_p3_worker_interleaved_with_p4_claim_rotation`: Pauses live `P3` `norm-m1-v1` worker in HTTP (`write_version=2`, `claim_a`), commits `P4` `-1ms` claim rotation (`gen 1 -> 2`, `write_version=3`, `rotated_claim_id != claim_a`, `source_revision=1`), resumes worker and verifies `Branch C` fencing.
  5. `test_live_db_step7_post_flush_hash_corruption_rollback_across_p2a_p2c_p3_p4`: Verifies full PG transaction rollback across `P2a`, `P2c`, `P3`, and `P4` when Step 7 raises `ObservationIntegrityError`. *Limitation: Step 7 failure fault-injected via monkeypatch on `_verify_three_way_observation_hash` rather than spontaneous PG corruption.*
  6. `test_live_db_branch_b_readonly_postgres_40001_retry_and_concurrent_mvcc`: Verifies `verify_committed_observations_readonly` (`REPEATABLE READ READ ONLY`) retry on PG-raised `ERRCODE '40001'` (`begin_count == 2`) plus concurrent `P2c` MVCC snapshot safety. *Limitation: `40001` is deliberately raised inside PostgreSQL on attempt 1 to test retry behavior cleanly since PG MVCC `REPEATABLE READ READ ONLY` does not spontaneously emit `40001` under normal concurrent writes.*
- **Independent Read-Only Audit:** Verified all 6 tests (**PASS**, `0` test defects, zero production code/migration changes, commits `1A`–`1D` intact).

### Files modified (uncommitted; `0` staged)
- `backend/tests/test_proposal_b_db.py` (`+621 lines`)
- `docs/PROJECT_STATUS.md`, `docs/ROADMAP.md`, `docs/WORK_LOG.md`

### Verification
- `.venv\Scripts\ruff.exe format --check app tests` → **`71 files already formatted`**.
- `.venv\Scripts\ruff.exe` check `app tests` → **`All checks passed!`**.
- `.venv\Scripts\alembic.exe current` / `check` → **`0003 (head)`**, **`No new upgrade operations detected.`**.
- `pytest tests/test_proposal_b_db.py -v --no-cov` → **`11 passed in 25.71s`**.
- Full backend suite (`pytest tests/ -q --no-cov`) → **`417 passed in 41.65s`** (`0` failed, `0` skipped).
- Phase 3A hashes: `20/20` intact; `collection_log.json` SHA-256 unchanged (`326c1e7c04f9c979e1b5fd14c8940040bf1b5c863cc4347d25b09b4e77ad04e7`).

### Proposed Commit Plan (Pending Explicit Developer Authorization)
- **Commit 1E (`test(proposal-b): add Phase 1C PostgreSQL concurrency and fault-injection tests`):**
  - `backend/tests/test_proposal_b_db.py`
  - `docs/PROJECT_STATUS.md`
  - `docs/ROADMAP.md`
  - `docs/WORK_LOG.md`

### Git & Milestone Boundaries
- No staging, committing, amending, rebasing, pushing, or Stage 3B work performed; `HEAD` at `d6569e8`.

---

## 2026-12-22 — Push Verification (`d46dfed`), Stage 3B (`v1.1.0`) Methodology Addendum & Architecture Baseline Approval (Documentation Only)

### Work done
- **Synced & CI-Verified Proposal B Baseline (`d46dfed`):** Committed `1E` (`d46dfed`) and pushed Commits `0A`–`1E` to `origin/main` (`main` == `origin/main` == `d46dfed3c8b363a24ad97cfef0208866a8b96e8f`); GitHub Actions Run `50901870983` passed across Backend, Frontend, and OpenSpec jobs.
- **Completed Consolidated Stage 3B (`v1.1.0`) Addendum & Evidence Audit (Read-Only):**
  - Resolved the earlier exit-code-1 inline verification failure (`SyntaxError` caused solely by PowerShell quote stripping under `-c`) and verified all `20` committed Phase 3A fixtures cleanly via `parse_bounded_json_text(..., parse_float="decimal", reject_duplicate_keys=True)` + `normalize_v36_nutrition()` (exit code `0`: `14` `ambiguous_category`, `5` `out_of_profile_coverage`, `1` `unsupported_nutrition_preparation`, `0` `unknown_category_provenance_source`, `0` `scoreable`).
  - Reconciled three methodology refinements into the approved Stage 3B baseline:
    1. Restored approved nutrition eligibility for both `packaging` (`value_origin="declared"`) and `manufacturer` (`value_origin="inferred"`) `as_sold` observations in Gate 4 while keeping `D-020` category allowlist strict (`{"user", "packager", "category_properties"}`).
    2. Restored strict Gate 1 → Gate 2 (universal `EXCLUSION_TAGS` only) → Gate 3 (provenance, unknown-source rejection, allowlist, profile/basis resolution & basis nutrition presence) → Gate 4 → Gate 5 ordering.
    3. Explicitly separated upstream container errors (`Gate 1` `missing_or_invalid_v36_nutrition`) from persistence/integrity failures (`ObservationIntegrityError` raised before scoring persistence), unified `ScoringInputV1_1` <-> `scoring_results.input_snapshot` <-> `input_hash` + mandatory JSONB canonical re-serialization rule, designated **`products.current_scoring_result_id`** as sole current-score pointer in `0004_scoring_results`, kept `scoring_compute_enabled = False` default, and required dedicated Gate 4–5 synthetic/reference tests alongside the 20 Phase 3A Gate 1–3 fixtures.
- **Formally Recorded Approved `v1.1.0` Documentation Baseline:** Created `docs/SCORING_METHODOLOGY_V1_1.md`, added `D-021` to `docs/DECISIONS.md`, and updated `docs/PROJECT_STATUS.md`, `docs/ROADMAP.md`, and `docs/WORK_LOG.md`.

### Files created / modified (uncommitted; `0` staged)
- `docs/SCORING_METHODOLOGY_V1_1.md` (Created — approved Stage 3B `v1.1.0` methodology addendum)
- `docs/DECISIONS.md` (Modified — added `D-021`)
- `docs/PROJECT_STATUS.md`, `docs/ROADMAP.md`, `docs/WORK_LOG.md` (Modified — updated to post-`d46dfed` & approved `v1.1.0` addendum baseline)

### Verification
- `openspec validate --all` validated.
- Documentation consistency & `git diff --check` verified.
- Zero Stage 3B code, migrations, config changes, database writes, or commits executed.

---

## 2026-12-22 — Stage 3B (`v1.1.0`) Backend Implementation, Independent Audit (`ACCEPT`) & Documentation Closure

### Work done
- **Committed & Pushed Stage 3B Docs Baseline (`39f8141`):** Locally committed and pushed the Stage 3B `v1.1.0` methodology addendum (`docs/SCORING_METHODOLOGY_V1_1.md`, `D-021`, updated docs) to `origin/main` (`39f8141`).
- **Implemented Stage 3B (`v1.1.0`) Backend Scope (`39f8141` + uncommitted):**
  - Preserved frozen `v1.0.0` completely untouched (`v1.py`, `taxonomy.py`, `adapter.py`, `hashing.py`, `registry.py`, `__init__.py`, `docs/SCORING_METHODOLOGY_V1.md`, and all `23` reference vectors).
  - Implemented separate `v1.1.0` engine & dispatcher (`types.py`, `taxonomy_v1_1.py`, `adapter_v1_1.py`, `v1_1.py`, `dispatcher.py`) enforcing strict `v3 -> v1.0.0` / `v3.6 -> v1.1.0` routing, `D-020`/`D-021` category provenance rules, approved `packaging` (`declared`) and `manufacturer` (`inferred`) Gate 4 nutrition eligibility, exact Gate 1–5 precedence, pre-gate `ScoringObservationIntegrityError` enforcement, canonical `ScoringInputV1_1` serialization, and JSONB canonical re-serialization verification (`verify_input_snapshot_hash`).
  - Added `ScoringResultRecord`, `Product.current_scoring_result_id` (`ON DELETE SET NULL`), Alembic `0004_scoring_results` (applied cleanly to `owls_nest_db`), `Settings.scoring_compute_enabled = False`, and explicit-query `ProductLookupService` hydration/persistence/lock-order integration (`P2a`/`P2b`/`P2c`/`P3`/`P4`/`Branch D`).
  - Added Stage 3B unit, Gate 4–5 synthetic/reference, 20-fixture Gate 1–3, migration `0004`, JSONB re-serialization, and live PostgreSQL integration tests (`test_scoring_v1_1.py`, `test_scoring_stage3b_db.py`, `test_migrations.py`, `test_models.py`, `test_config.py`). Stage 4 public scoring/API/UI remains deferred.
- **Stabilization & Independent Audit (`ACCEPT`):** Restored early registry/init edits cleanly into `dispatcher.py`, fixed `ValidatedBarcode.barcode_format` hydration and explicit DB queries to avoid async `MissingGreenlet` lazy loads, brought up Docker PostgreSQL 16 (`owls_nest_db`), and completed an independent read-only audit (`ACCEPT`, zero defects identified). Recorded residual test limitations: `P2c` CAS overwrite, `Branch C` fenced claim loss, and `Branch D` `invalidated_non_food` under `scoring_compute_enabled=True` were not separately isolated in `test_scoring_stage3b_db.py` (relying on shared audited paths).

### Files created / modified (uncommitted; `0` staged)
- **Modified tracked (`11`):** `backend/app/config.py`, `backend/app/models/{__init__,product}.py`, `backend/app/services/product_lookup.py`, `backend/app/services/scoring/types.py`, `backend/tests/{test_config,test_migrations,test_models}.py`, plus doc closure (`docs/{PROJECT_STATUS,ROADMAP,WORK_LOG}.md`).
- **Created untracked (`8`):** `backend/alembic/versions/0004_scoring_results.py`, `backend/app/models/scoring_result.py`, `backend/app/services/scoring/{adapter_v1_1,dispatcher,taxonomy_v1_1,v1_1}.py`, `backend/tests/{test_scoring_stage3b_db,test_scoring_v1_1}.py`.

### Verification
- Full backend regression suite (live PostgreSQL 16 at `0004 (head)`): **`432 passed, 0 failed, 0 skipped`** (incl. `84/84` frozen `v1.0.0`, all `23` reference vectors, all Proposal B tests, and Stage 3B suites).
- Ruff lint (`ruff check app tests`) & formatting (`ruff format --check app tests`, `78` files): **passed**.
- `alembic current` (`0004 (head)`) & `alembic check` (`No new upgrade operations detected.`): **passed**.
- `openspec validate --all`: **2 passed, 0 failed**.

### Git & Milestone Boundaries
- No staging, committing, pushing, or Stage 4 work executed; `HEAD` remains at `39f8141`.


---

## 2026-12-22 — Stage 4 Product Integration, Residual Stage 3B DB Hardening Tests & OpenSpec Closure

### Work done
- **Synced Baseline Verified (`b0680c9`):** Verified `main` == `origin/main` at `b0680c9`, Docker PostgreSQL 16 running at Alembic `0004 (head)`, and baseline tests passing prior to Stage 4 implementation.
- **Implemented Backend Stage 4 Public Scoring Projection & Fail-Closed Gating (`D-022`):**
  - Added `Settings.scoring_public_exposure_enabled = False` and `Settings.effective_scoring_public_exposure` (`backend/app/config.py`), keeping all three rollout flags (`off_v36_enabled`, `scoring_compute_enabled`, `scoring_public_exposure_enabled`) disabled by default.
  - Updated `ProductLookupService` (`backend/app/services/product_lookup.py`) to add `ProductLookupScoring`, suppress exposure with `scoring=None` (and log warning) whenever `scoring_compute_enabled=False` (fail closed), eagerly project `current_scoring_result` when both flags are enabled, and preserve zero-write guarantees on `P2b` cache hits for legacy `current_scoring_result_id IS NULL` records.
  - Added `ProductScoringResponse` and additive nullable `ProductResponse.scoring` (`backend/app/schemas/product.py`, `backend/app/schemas/__init__.py`) enforcing scoreable/interval/withheld invariants, exact fixed-point `Decimal` strings (`0–100`), mandatory `DEFAULT_SCORING_DISCLAIMER`, and complete isolation from internal hashes, `input_snapshot`, and UUIDs.
- **Added Stage 4 + Residual Stage 3B Tests:**
  - Extended `test_config.py`, `test_product_schemas.py`, `test_products_api.py`, and `test_scoring_stage3b_db.py` (verifying fail-closed exposure, zero-write legacy `P2b` replay, point/interval/withheld API projections, plus the three remaining Stage 3B DB scenarios: `P2c` CAS overwrite, `Branch C` fenced claim loss, and `Branch D` `invalidated_non_food`).
- **Implemented Frontend Scoring UI, `/about/scoring`, and Two-Product `/compare` Route:**
  - Updated `frontend/lib/{types,api,formatters}.ts` with strict `ProductScoringResponse` runtime validation, clean basis-qualified `missing_inputs` labels, explanations for all `24` `v1.0.0`/`v1.1.0` withholding codes, and non-misleading `"Score not available yet"` messaging for `scoring === null`.
  - Created `frontend/components/product/NutritionScoreSection.tsx`, `frontend/app/about/scoring/page.tsx`, `frontend/lib/compare.ts`, `frontend/components/compare/{CompareClientForm,ProductComparisonView}.tsx`, and `frontend/app/compare/page.tsx` (`<Suspense>` dynamic boundary). Updated `Header.tsx`, `Footer.tsx`, `app/page.tsx`, `app/product/[barcode]/page.tsx`, `ProductIdentityCard.tsx`, and `ProductDetailSkeleton.tsx`.
  - Added OpenSpec `openspec/specs/public-product-scoring/spec.md` and recorded `D-022` in `docs/DECISIONS.md`.

### Files created / modified (uncommitted; `0` staged)
- **Modified backend (`8`):** `backend/app/config.py`, `backend/app/schemas/{__init__,product}.py`, `backend/app/services/product_lookup.py`, `backend/tests/{test_config,test_product_schemas,test_products_api,test_scoring_stage3b_db}.py`.
- **Modified frontend (`13`):** `frontend/app/page.tsx`, `frontend/app/product/[barcode]/page.tsx`, `frontend/components/layout/{Footer,Header}.tsx`, `frontend/components/product/{ProductDetailSkeleton,ProductIdentityCard}.tsx`, `frontend/lib/{api,formatters,types}.ts`, `frontend/scripts/run-tests.mjs`, `frontend/tests/{api,formatters,product-view}.test.ts`.
- **Created untracked (`8`):** `frontend/app/about/scoring/page.tsx`, `frontend/app/compare/page.tsx`, `frontend/components/compare/{CompareClientForm,ProductComparisonView}.tsx`, `frontend/components/product/NutritionScoreSection.tsx`, `frontend/lib/compare.ts`, `frontend/tests/compare.test.ts`, `openspec/specs/public-product-scoring/spec.md`.
- **Modified docs (`4`):** `docs/{DECISIONS,PROJECT_STATUS,ROADMAP,WORK_LOG}.md`.

### Verification
- Backend Ruff (`ruff check app tests` & `ruff format --check app tests`, `78` files): **passed**.
- Alembic `current` (`0004 (head)`) & `alembic check` (`No new upgrade operations detected.`): **passed**.
- Complete backend `pytest` suite (`PG 16` at `0004`): **`439 passed, 0 failed, 0 skipped`** (`94%` coverage).
- Frontend ESLint, `next typegen && tsc --noEmit`, `npm test` (**59 passed, 0 failed**), `next build` (`6` routes: `/` `○`, `/about/scoring` `○`, `/scan` `○`, `/compare` `◐`, `/product/[barcode]` `◐`), and client `.next/static` `INTERNAL_API_URL` scan (`0` matches): **passed**.
- Ephemeral live Next.js `next start` + FastAPI SSR verification (`/`, `/about/scoring`, `/product/3017620422003`, `/product/012345678905`, `/compare?a=3017620422003&b=012345678905`, `/compare?a=3017620422003&b=96385074`): **`6/6` HTTP `200 OK`** with expected HTML content verified; ephemeral daemons terminated after checks.
- Chrome interactive visual check via `chrome_devtools` MCP was **blocked** (`DevToolsActivePort` ENOENT — Chrome remote debugging inactive locally) and remains pending.
- `openspec validate --all`: **3 passed, 0 failed**.
- **Post-Audit Fix Verification (`2026-12-22`):** Resolved independent Stage 4 audit Findings #1–#5 (`ProductScoringResponse` & `parseProductScoring` single-band interval `grade_min == grade_max` allowance, ascending `{grade_min}–{grade_max}` interval label order, accurate Gate 5 `score_max − score_min > 10.00` point-span wording on `/about/scoring` and in `formatters.ts`, exact decimal string bounds in `asNullableScoreDecimalString`, and disabled `"Fill sample barcodes"` when `isPending`) with dedicated regression coverage; re-verified full backend (`439 passed, 0 failed, 0 skipped`, `PG 16` at `0004 (head)`, Ruff check/format `78` files & `alembic check` clean) and full frontend (`eslint`, `tsc --noEmit`, `59/59` `npm test`, `next build`, `.next/static` `INTERNAL_API_URL` scan `0` matches).

### Git & Milestone Boundaries
- Committed and pushed subsequently as `a4919a7` (`main` == `origin/main` at `a4919a7`).


---

## 2026-12-22 — M4 Stage A: Pre-Deployment Hardening, Stage 5-Gated Scoring Backfill & Shareable Metadata (`D-023`)

### Work done
- **Verified Synced Baseline (`a4919a7`):** Confirmed `main` == `origin/main` at `a4919a7`, Docker PostgreSQL 16 (`owls_nest_db`) running cleanly at Alembic `0004 (head)` with zero migrations added, and all three rollout flags (`off_v36_enabled`, `scoring_compute_enabled`, `scoring_public_exposure_enabled`) disabled by default.
- **Implemented Backend Operational Hardening & Structured Telemetry (`D-023`):**
  - Added `http_rate_limit_enabled=True`, `http_rate_limit_per_minute=60`, `http_rate_limit_max_clients=10_000`, `trusted_proxy_cidrs_raw=""`, and `_validate_runtime_security_settings` in `backend/app/config.py` (enforcing explicit non-wildcard, non-`null`, `https://` `cors_origins` in `"production"` and validating proxy CIDRs).
  - Created dependency-free `backend/app/services/http_rate_limit.py` (`PerIpSlidingWindowLimiter` with bounded LRU eviction, `resolve_client_ip` combining all `X-Forwarded-For` header lines via `getlist` and picking rightmost untrusted hop only when direct peer matches `trusted_proxy_networks`, and explicit single-process vs multi-worker edge-proxy limitation documentation) and `backend/app/services/observability.py` (`emit_operational_event` sanitizing control-character/overlong barcodes).
  - Wired app-scoped `http_rate_limiter` + `HttpRateLimitExceededError` (`HTTP 429` `HTTP_RATE_LIMITED` + `Retry-After`) onto `/api/v1/*` in `backend/app/main.py` while keeping `GET /health` exempt, updated `429` OpenAPI docs in `backend/app/api/v1/products.py`, and emitted structured operational telemetry across `ProductLookupService` (`fresh_hit`, `cache_miss_fetched`, `refreshed`, `cooldown_skipped`, `fenced_out`, `failed`, `miss_failed`, `scoring_exposure_suppressed_fail_closed`).
- **Implemented Offline Scoring Backfill Service & CLI (Code-Only; Gated & Not Executed):**
  - Added `ProductLookupService.backfill_product_scoring_in_tx`, `backend/app/services/scoring_backfill.py` (`ScoringBackfillService`), and `backend/app/cli/scoring_backfill.py` (`python -m app.cli.scoring_backfill`).
  - Default mode is read-only `--dry-run` (`evaluate_persisted_product`); live `--execute` writes remain fail-closed behind `STAGE5_SCIENTIFIC_APPROVAL_GRANTED = False` until M3 Stage 5 scientific approval unlocks it AND also require explicit `--confirm-stage5-approved` operator acknowledgement (`--confirm-stage5-approved` alone does NOT authorize writes), follow Rev19 lock order (`products FOR NO KEY UPDATE -> product_source_records FOR UPDATE`), paginate via `Product.id` keyset, skip already-scored records idempotently, and isolate per-product `ObservationIntegrityError` failures cleanly.
- **Implemented Frontend Metadata, Safe JSON-LD, Single-Fetch Deduplication & Error Boundary:**
  - Created `frontend/lib/metadata.ts` (`buildProductPageMetadata`, `buildComparePageMetadata`, `buildProductJsonLd`, `serializeJsonLdSafe`), added `frontend/app/global-error.tsx`, wrapped `/product/[barcode]` lookup in React `cache()` (`frontend/app/product/[barcode]/page.tsx`) with `<script type="application/ld+json">` injection and `isSafeHttpUrl` filtering, and wired dynamic metadata on `/compare` (`frontend/app/compare/page.tsx`).
- **Added Tests, OpenSpec & Docs:**
  - Added/expanded `backend/tests/{test_config,test_http_rate_limit,test_scoring_backfill_db}.py` and `frontend/tests/metadata.test.ts` (`scripts/run-tests.mjs`), created `openspec/specs/operational-hardening-and-backfill/spec.md`, and updated `docs/{DECISIONS,PROJECT_STATUS,ROADMAP,WORK_LOG}.md`.

### Files created / modified (uncommitted; `0` staged)
- **Modified tracked (`12`):** `backend/app/{api/v1/products,config,main}.py`, `backend/app/services/product_lookup.py`, `backend/tests/test_config.py`, `frontend/app/{compare/page.tsx,product/[barcode]/page.tsx}`, `frontend/scripts/run-tests.mjs`, `docs/{DECISIONS,PROJECT_STATUS,ROADMAP,WORK_LOG}.md`.
- **Created untracked (`11`):** `backend/app/cli/{__init__,scoring_backfill}.py`, `backend/app/services/{http_rate_limit,observability,scoring_backfill}.py`, `backend/tests/{test_http_rate_limit,test_scoring_backfill_db}.py`, `frontend/app/global-error.tsx`, `frontend/lib/metadata.ts`, `frontend/tests/metadata.test.ts`, `openspec/specs/operational-hardening-and-backfill/spec.md`.

### Verification
- Backend (`PG 16` at `0004 (head)`): Ruff (`check` & `format --check`, `85` files) **passed**; `alembic current` (`0004 (head)`) & `alembic check` **clean**; full `pytest tests/ -q` **`450 passed, 0 failed, 0 skipped`** (`94%` coverage, incl. duplicate-`X-Forwarded-For` & hard Stage 5 fail-closed gate tests).
- Frontend: `npm run lint` (`eslint`) **passed**; `npm run type-check` (`next typegen && tsc --noEmit`) **passed**; `npm test` **`63 passed, 0 failed`**; `npm run build` (`6` routes: `/` `○`, `/about/scoring` `○`, `/scan` `○`, `/compare` `◐`, `/product/[barcode]` `◐`) **passed**; client `.next/static` `INTERNAL_API_URL` scan (`0` matches).
- `openspec validate --all`: **4 passed, 0 failed**.
- Frozen baseline check: zero diffs under `backend/app/services/scoring/`, `backend/alembic/`, `backend/app/models/`, `backend/app/integrations/`, or `docs/SCORING_METHODOLOGY_V1*.md`.

### Git & Milestone Boundaries
- No staging, committing, pushing, deployment, database migrations, live backfill execution, or feature-flag activation executed; `HEAD` remains cleanly at `a4919a7`. Interactive Chrome/mobile and physical camera QA remain pending.


---

## 2026-12-27 — Allergen & Ingredient Data-Quality Fixes (`6899ba6`), Three-Product Renormalization & M4 Stage B Documentation / Deployment-Readiness Audit

### Work done
- **Committed M4 Stage A (`43b9aba`):** Locally committed the audited M4 Stage A hardening, gated backfill, and metadata changes (`23` files, unpushed).
- **Physical-Scan Product Data-Quality Investigation & Fixes (`6899ba6`):**
  - Recovered local Docker PostgreSQL (`owls_nest_db`) and conducted a read-only data-quality audit across three physically scanned products (`89080795` *Maggi Masala Magic*, `8901414000056` *Aloo Bhujia*, `8901058003017` *Pazzta Masala Penne*).
  - **Allergen Handling:** Added `"traces"` and `"traces_from_ingredients"` to OFF v3 `OFF_PRODUCT_FIELDS` & `OFFProductRaw` (`backend/app/integrations/open_food_facts/schemas.py`, leaving 32-field `OFF_V36_PRODUCT_FIELDS` untouched); added `traces` / `traces_from_ingredients` parsing, conservative English precautionary-clause extraction from `ingredients_text` (`may_contain` + `inferred` while preserving `off_tag` precedence and skipping negations), and `missing_trace_allergen_information` warning (`backend/app/services/allergen_processor.py`); updated `AllergensSection.tsx`, `ProductComparisonView.tsx`, and `formatters.ts` so missing trace coverage displays explicit warnings alongside confirmed allergens (`Inferred`/`Declared` badges shown; never claims allergen-free).
  - **Ingredient Parsing & Percentage Presentation:** Preserved OFF `quantity` additive codes (`"635"`, `"508"`, `"150 d"`, `"330"`) and `is_in_taxonomy` flags across `normalization_types.py`, `ingredient_processor.py`, `product_lookup.py`, `schemas/product.py`, `frontend/lib/{types,api,formatters}.ts`, and `IngredientsSection.tsx`; suppressed unallocated `percent_estimate=0` to `None` (no `est. 0.0000%`); added sibling explicit sum `>100.5%` (`ingredient_percent_sum_exceeds_100`) and node/combined contradiction (`conflicting_ingredient_percentages`) diagnostics, `Unrecognized` & `Code / Qty:` UI badges, and `"Structured tree (unverified quality)"` warning banner withholding conflicting top-level synthetic estimates.
  - **Regression Verification & Pre-Commit Audit:** Verified full backend suite (`459 passed, 0 failed, 0 skipped`, `PG 16` at `0004`, `94%` coverage), Ruff (`check` & `format --check`, `93` files), `alembic check`, frontend `npm test` (`66 passed, 0 failed`), `eslint`, `type-check`, `next build`, and `openspec validate --all` (`4/4` passed); passed pre-commit read-only audit (0 blockers) and committed locally as `6899ba6` (`19` files, unpushed).
- **Approved 3-Product P4 Offline Renormalization & Live Runtime Verification:**
  - Ran `ProductLookupService.renormalize_source_record_offline` strictly for the three existing `source_record_id` rows (`08901058003017`, `00000089080795`, `08901414000056`; `scoring_compute_enabled=False`, `off_v36_enabled=False`, `write_version 1 -> 2`, raw payloads and `retrieved_at`/`expires_at`/`data_provenance_log` preserved, `scoring_count = 0`).
  - Verified live `GET /api/v1/products/{barcode}` (`200 OK`) and headless Playwright Chromium (`1280x800`) pages: Pazzta now surfaces `Mustard` and `Soybeans` (`May contain traces`, `Inferred`), additive `Code / Qty:` (`635`, `508`, `150 d`, `330`), `Unrecognized` node badges, withheld conflicting estimates, and preserved per-`100g` / per-`serving` salt/sodium; Maggi Masala Magic eliminates `est. 0.0000%` while preserving `salt`/`sodium` conflicts; Aloo Bhujia preserves `__all__ unknown` allergens, `energy_kcal`/`kJ` conflict, and `Unrecognized` node badges.
- **M4 Stage B History & Read-Only Deployment-Readiness Audit (`2026-12-27`):**
  - Audited `43b9aba` and `6899ba6` (`origin/main..HEAD`, `2` local commits ahead of `origin/main`, not pushed), updated documentation, and audited Docker/CI/env/Alembic/security/frontend deployment configuration. Confirmed all rollout flags remain `False`, CI has not yet run on `43b9aba`..`6899ba6`, physical `/scan` camera QA and M3 Stage 5 scientific validation remain incomplete, and production hosting/Supabase remain unprovisioned.

### Files modified in M4 Stage B doc closure (`0` staged; `0` code/test edits)
- `docs/PROJECT_STATUS.md`
- `docs/ROADMAP.md`
- `docs/WORK_LOG.md`

### Verification
- Pre-commit read-only audit on `6899ba6`: Ruff (`check` & `format` `93` files), offline `pytest` (`401 passed, 1 deselected`), `openspec validate --all` (`4/4 passed`), frontend `npm test` (`66/66 passed`), `eslint`, and `tsc --noEmit` all passed (full DB+offline baseline `459 passed` and `next build` passed on identical tree prior to `6899ba6`).
- Post-renormalization Alembic check: `0004 (head)`, `No new upgrade operations detected.`

### Git & Milestone Boundaries
- Local `main` is `2` commits ahead of `origin/main` (`43b9aba`, `6899ba6`, unpushed); `3` documentation files (`docs/{PROJECT_STATUS,ROADMAP,WORK_LOG}.md`) are modified and unstaged. No push, deployment, backfill execution, or flag activation performed.


---

## 2026-12-27 — M4 Stage B: Production Hardening (`deae259`), Cloud Provisioning & Consolidated MVP Stabilization

### Work done
- **Pushed Earlier Milestones (`baa7286`) & Hardened Production Runtime (`deae259`):**
  - Pushed commits `43b9aba..baa7286` to `origin/main`, then committed and pushed `deae259` (`feat(deployment): harden production configuration and Docker runtime`: complete `.env.example` files, non-root `appuser` + `/health` `HEALTHCHECK` production `Dockerfile`, `DEPLOYMENT.md` runbook, and configuration tests) with GitHub Actions CI passing on `deae259`.
- **Provisioned Production Infrastructure & Verified Controlled Lookup:**
  - Provisioned Supabase (`kbgkhfmgyibfgrsbofdc`, Session Pooler `aws-0-eu-west-1.pooler.supabase.com:5432`, `ssl=require`), applied existing Alembic migrations `0001`–`0004` (`0004 (head)`), deployed backend `owls-nest-api` on Render and frontend `owls-nest-web` on Vercel, and ran one controlled lookup for barcode `8901058003017` (*Pazzta Masala Penne*, `200 OK`, persisted once in Supabase with `scoring: null`, all four rollout/scientific flags `False`).
- **Implemented Consolidated MVP Stabilization (Uncommitted Local Changes on `deae259`):**
  - **Mobile `375px` Horizontal Overflow:** Added `min-w-0` and `wrap-anywhere` constraints to product/compare cards, long warning/error lists, field states, and titles in `DataQualityProvenanceSection.tsx`, `ProductIdentityCard.tsx`, `IngredientsSection.tsx`, `AllergensSection.tsx`, `NutritionSection.tsx`, and `ProductComparisonView.tsx`.
  - **Dynamic Caching & Error Non-Caching:** Added `await connection()` from `"next/server"` inside `generateMetadata` and dynamic content components of `frontend/app/product/[barcode]/page.tsx` and `frontend/app/compare/page.tsx` (emitting `Cache-Control: private, no-cache, no-store, max-age=0, must-revalidate` so transient `500`/`503` lookup errors are never cached by CDN/Vercel across requests), while keeping `/`, `/about/scoring`, and `/scan` static (`○`).
  - **Alembic `%`-Encoded Password Support:** Updated `backend/alembic/env.py` to escape `%` as `%%` when passing `settings.database_url` to `config.set_main_option("sqlalchemy.url", ...)` while preserving `%(here)s` `script_location` interpolation, plus regression test in `backend/tests/test_migrations.py`.
  - **Database Readiness Endpoint:** Added `ReadinessResponse` and `GET /health/ready` in `backend/app/main.py` (`3.0s` bounded `SELECT 1`, returning `200 ready` / `503 unavailable` without credential leakage), kept `GET /health` as lightweight liveness, updated `openspec/specs/system-health/spec.md` & `docs/DEPLOYMENT.md`, and added unit/timeout/live-PG (`NullPool`-isolated) tests in `backend/tests/test_health.py`.
  - **Production Proxy & Rate-Limit Investigation:** Inspected live Render response headers (`Server: cloudflare`, `rndr-id`, `x-render-origin-server: uvicorn`). Preserved `TRUSTED_PROXY_CIDRS_RAW=""` fail-closed default pending verified Render internal proxy CIDR evidence.
  - **Honest Nutrition Badge & Verified Sample Barcodes:** Extracted `formatNutritionStatusBadge(scoring)` in `frontend/lib/formatters.ts` (replacing hardcoded `"No nutrition score computed"` with `"Facts only · Score unavailable"` / `"Score withheld"` / scored basis label in `NutritionSection.tsx`, receiving `scoring={product.scoring}`) and replaced synthetic `012345678905` sample inputs with verified food barcodes (`8901058003017`, `3017620422003`, `89080795`) in `BarcodeEntryForm.tsx` and `CompareClientForm.tsx`.
  - **Frontend Stabilization Tests & Docs Sync:** Added CI-safe `frontend/tests/stabilization.test.ts` (registered in `frontend/scripts/run-tests.mjs`) and synchronized `docs/{DEPLOYMENT,PROJECT_STATUS,ROADMAP,WORK_LOG}.md`.

### Files created / modified (uncommitted on `deae259`)
- **Backend & OpenSpec:** `backend/alembic/env.py`, `backend/app/main.py`, `backend/tests/{test_health,test_migrations}.py`, `openspec/specs/system-health/spec.md`.
- **Frontend:** `frontend/app/{compare/page.tsx,product/[barcode]/page.tsx}`, `frontend/components/compare/{CompareClientForm,ProductComparisonView}.tsx`, `frontend/components/lookup/BarcodeEntryForm.tsx`, `frontend/components/product/{AllergensSection,DataQualityProvenanceSection,IngredientsSection,NutritionSection,ProductIdentityCard}.tsx`, `frontend/lib/formatters.ts`, `frontend/scripts/run-tests.mjs`, `frontend/tests/stabilization.test.ts`.
- **Docs:** `docs/{DEPLOYMENT,PROJECT_STATUS,ROADMAP,WORK_LOG}.md`.

### Verification
- **Backend (`PG 16` at `0004 (head)`):** Ruff (`check` & `format --check`, `93` files) **passed**; `alembic current` (`0004 (head)`) & `alembic check` **clean**; full `pytest tests/ -q` **`466 passed, 0 failed, 0 skipped`** (`94%` coverage); rollout/scientific flags verified `False False False False`.
- **Frontend:** `npm test` **`70 passed, 0 failed`**; `npm run lint` (`eslint`), `npm run type-check` (`next typegen && tsc --noEmit`), and `npm run build` (`/` `○`, `/about/scoring` `○`, `/scan` `○`, `/compare` `◐`, `/product/[barcode]` `◐`) **passed**.
- **Local Live SSR & Playwright (`next start` + Mock API):** Consecutive `GET /product/8901058003017` (`500` -> `200`) recovered immediately (`Cache-Control: private, no-cache, no-store, max-age=0, must-revalidate`, `"Facts only · Score unavailable"` present); `375×812` & `1280×800` checks reported `overflowX: false` across all 8 routes (`/`, `/about/scoring`, `/scan`, `/compare`, `/compare?a=8901058003017&b=8901058003017`, `/compare?a=8901058003017&b=123`, `/product/123`, `/product/8901058003017`).
- **`openspec validate --all`:** **4 passed, 0 failed**.

### Git & Milestone Boundaries
- Local `HEAD` remains `deae259` (`git diff --check` clean); no commit, push, redeploy, production DB write, backfill execution, or feature-flag change performed during stabilization. Physical hardware `/scan` camera QA and M3 Stage 5 scientific validation remain pending.


---

## 2026-12-28 — `v2.0.0` Phase 1 + Phase 2A Unwired Safety Classifier, Controlled Registry & Generic Engine Infrastructure

### Work done
- Implemented **Phase 1 (`Gate 0` Domain Safety Classifier)** + **Phase 2A (Controlled Registry & Generic `ScoreEngineV2` Mechanics)** strictly offline inside `backend/app/services/scoring/`, leaving `v1.0.0` (`ScoreEngineV1`), `v1.1.0` (`ScoreEngineV1_1`), `evaluate_score_for_source()`, `ProductLookupService`, ORM models, Alembic `0004 (head)`, `config.py` flags (`False`), and `frontend/` completely unchanged:
  - Added additive `v2.0.0` types/contracts in `backend/app/services/scoring/types.py` and re-exports in `__init__.py` (all original `__all__` exports preserved).
  - Created `taxonomy_v2.py` and `classifier.py`: NFKC + `.casefold()` tag normalization, multilingual pet-food & non-food veto tags, bounded multi-word phrase vetoes (protecting culinary homonyms like `"Hot Dog"`, `"Coconut Milk"`, `"Cat's Tongue"`), mandatory corroborated non-broad food tag checks (missing/empty/`["en:Food"]` resolve strictly to `uncertain_unclassified`), and domain preservation keeping policy-excluded human foods (`spices`, `herbs`, `baby-foods`, `medical-foods`, `alcoholic-beverages`, `meal-kits`) as `human_edible`.
  - Created `registry_v2.py`: `ScoreScaleSpec`, `ProfileThresholdSpec`, `DerivedTargetSpec`, `CategoryDefinition`, and `CategoryRegistrySnapshot` with **zero approved profiles/categories in `DEFAULT_PROFILE_REGISTRY_V2` and `DEFAULT_CATEGORY_REGISTRY_V2`** (candidate foods locked in `scientific_review` / `policy_excluded`).
  - Created `adapter_v2.py` and `v2.py`: `obs-v2` 3-way hash verification, unit-safe `input_sets` scaling helper (`per_unit == required_basis_unit`), generic `ScoreEngineV2` parameterized strictly by `ProfileThresholdSpec`, and `get_engine("v2.0.0")` / explicit `evaluate_v2_score(...)` registration in `dispatcher.py`.
  - Created adversarial, registry governance, and `v2.0.0` unit/integration tests (`test_scoring_classifier.py`, `test_scoring_registry_v2.py`, `test_scoring_v2.py` using isolated test-only synthetic profiles) and updated `docs/{SCORING_METHODOLOGY_V2,DECISIONS,PROJECT_STATUS,ROADMAP,WORK_LOG}.md`.

### Files created / modified (uncommitted on `e780b26`)
- **Modified (`7`):** `backend/app/services/scoring/{__init__,dispatcher,types}.py`, `docs/{DECISIONS,PROJECT_STATUS,ROADMAP,WORK_LOG}.md`.
- **Created (`9`):** `backend/app/services/scoring/{adapter_v2,classifier,registry_v2,taxonomy_v2,v2}.py`, `backend/tests/{test_scoring_classifier,test_scoring_registry_v2,test_scoring_v2}.py`, `docs/SCORING_METHODOLOGY_V2.md`.

### Verification
- **Ruff & Alembic:** `ruff check .` passed (`0` errors); `ruff format --check .` (`101` files formatted) passed; `alembic current` verified `0004 (head)` and `alembic check` reported `No new upgrade operations detected.`
- **Feature flags & OpenSpec:** `off_v36_enabled=False`, `scoring_compute_enabled=False`, `scoring_public_exposure_enabled=False`, `STAGE5_SCIENTIFIC_APPROVAL_GRANTED=False`; `openspec validate --all` passed (`4/4`).
- **Tests:**
  - Verified clean isolated PostgreSQL 16 test database (`0004 (head)`) pre-hardening result: **`511 passed, 0 failed, 0 skipped`** (`93%` total coverage); root-cause analysis confirmed the earlier `12` failures (`499 passed, 12 failed`) occurred strictly in untouched `tests/test_models.py` due to pre-existing `gtin14 = '03017620422003'` development database records colliding on `uq_products_gtin14` prior to `test_product_lookup_db.py` teardown cleanup.
  - Post-hardening (`adapter_v2.py` JSONB float handling, negative/invalid nutrient rejection, multi-nutrient `aggregated_set` cross-checks, Gate 4d `sugars.basis`/`unit` checks in `v2.py`, and 2 regression tests in `test_scoring_v2.py`): scoring unit suites (`65 passed`) and complete fresh isolated PostgreSQL 16 test database suite (**`513 passed, 0 failed, 0 skipped`**, `93%` total coverage) passed cleanly.
