# ROADMAP.md — OWL's Nest

> **Status:** Milestones 0–2, M3 Stages 1–4 (`a4919a7`), M4 Stage A (`43b9aba`), MVP Stabilization, and Frontend V2 Jade & Apricot UI (`e780b26`) are pushed to `origin/main` (DB at Alembic `0004 (head)`). **`v2.0.0` Phase 1 + Phase 2A (`Gate 0` Classifier, Empty-Approved Controlled Registry & Generic `ScoreEngineV2` Mechanics)** are implemented locally on top of `e780b26` (uncommitted, unwired, zero approved `v2` profiles); Phase 2B independent nutrition-expert approvals, Phase 3 (`0005` + lookup wiring), physical `/scan` camera QA, and production flag activation (`False`) remain pending; `M5` is deferred.
> Update task checkboxes and status as work is completed. Never mark tasks complete prematurely.

Estimated pace: solo developer, ~10–15 hours/week.

---

## Milestone 0 — Foundation
**Goal:** Working development environment. No user-facing features.
**Estimated duration:** Week 1–2
**Status:** ✅ Complete & committed locally (`0196d36` — `chore: complete milestone 0 foundation`)

**Completion criteria:** `GET /health` returns HTTP 200 (`{"status":"ok","service":"owls-nest-backend","version":"0.1.0"}`) on the locally running FastAPI server. The Next.js dev server successfully calls the local FastAPI `/health` endpoint and displays `Connected (200 OK)`. Local PostgreSQL 16 (Docker Compose) connection confirmed. Linting, type checks, tests, and production build pass. No broken imports. No public deployment required.

### Backend tasks
- [x] `backend/` folder created with planned structure
- [x] FastAPI app scaffolded (`main.py`, `config.py`, `dependencies.py`)
- [x] Pydantic settings with `.env` support
- [x] `GET /health` endpoint with `HealthResponse` schema (`{"status":"ok","service":"owls-nest-backend","version":"0.1.0"}`)
- [x] SQLAlchemy 2.1.9 async engine configured (`>=2.1.0,<2.2.0`)
- [x] Alembic 1.20.1 initialised (zero migrations created)
- [x] `docker-compose.yml` for local PostgreSQL 16 + FastAPI
- [x] `Dockerfile` for FastAPI
- [x] `.env.example` documented
- [x] Backend verification: Ruff (`check` + `format --check`) and `pytest` (`12/12` passing, including live PostgreSQL 16 connectivity)

### Frontend tasks
- [x] `frontend/` folder created
- [x] Next.js 16.4.6 (App Router) + React 19.3.0 scaffolded with TypeScript strict mode
- [x] Tailwind CSS v4 configured
- [x] shadcn/ui initialised
- [x] Home page placeholder renders and connects to `/health`
- [x] `lib/api.ts` placeholder (typed fetch wrapper with strict response validation)
- [x] Frontend verification: ESLint, `tsc --noEmit`, `7/7` `node:test` tests (`scripts/run-tests.mjs`), and `next build` passing

### Infrastructure tasks
- [x] GitHub Actions workflow: lint + test on push (backend: Ruff + pytest; frontend: ESLint, type-check, `node:test`)
- [x] Local `.env` / `.env.local` files configured (from `.env.example`) and verified ignored by Git
- [x] Next.js dev server (`http://localhost:3000`) successfully calls FastAPI (`http://localhost:8000/health`) — confirmed live browser CORS and API connectivity (`Connected (200 OK)`)
- [x] **Vercel deployment deferred** — not required until a deployment milestone is defined
- [x] **Supabase deferred** — not required during local development; Docker Compose Postgres is sufficient for all M0 and M1 work. Supabase provisioned when deployment environment is selected (D-010, D-019)
- [x] **Backend hosting provider not committed** — compare Render / Railway / Fly.io at deployment time (D-010)

### Dependencies to learn
- SQLAlchemy 2.1 async patterns (~2–3 hrs)
- Alembic workflow (~1–2 hrs)
- Docker Compose for Python services (~1–2 hrs)

---

## Milestone 1A (M1-Backend) — Product Data Foundation
**Goal:** Reliable backend lookup (`GET /api/v1/products/{barcode}`), OFF API v3 integration, normalized PostgreSQL storage, provenance, and cache/concurrency semantics. No frontend UI, scoring, camera scanning, or AI in this phase.
**Estimated duration:** Week 3–4
**Status:** ✅ Complete & committed locally (`cfa70e6`)

**Completion criteria:** `GET /api/v1/products/{barcode}` validates `{8,12,13,14}` GS1 barcodes, resolves via `gtin14` cache-first lookup, fetches OFF v3 using unpadded `submitted_barcode`/`source_product_id`, stores 6 normalized tables via reviewed Alembic migration `0001_m1_product_foundation`, enforces origin/state/allergen/conflict invariants, and passes mocked OFF v3 + PostgreSQL 16 tests and Ruff.

### Phase M1-A — Schema & Migration (`8eb07b8`)
- [x] SQLAlchemy 2.1 ORM models (`products`, `product_nutrition`, `product_ingredients`, `product_allergens`, `product_source_records`, `data_provenance_log`) with `CHECK` invariants and `refresh_claim_id`
- [x] Reviewed Alembic migration `0001_m1_product_foundation` (`upgrade` + `downgrade` verified on local PostgreSQL 16)

### Phase M1-B — Barcode & OFF API v3 Integration (`a5c2a87`)
- [x] Barcode validator (`services/barcode.py`): `{8,12,13,14}` digits, GS1 Mod-10 check digit, 8-digit = `EAN-8` (UPC-E unsupported), internal `gtin14` key
- [x] OFF API v3 `httpx.AsyncClient` (`integrations/open_food_facts/`): `follow_redirects=False` (max 2 hops, HTTPS/port `443`/no-creds/exact-bounded host allow-list/path regex/async `loop.getaddrinfo` non-private check), `10s` timeout, `2 MB` cap, User-Agent, 1 retry on transient error only
- [x] Isolated `OFFApiV3Response` mapper: handles `success`/`success_with_warnings`/`success_with_errors`/`failure`, `to_gtin14(product.code) == expected_gtin14` check, non-food separation
- [x] Mocked `httpx.MockTransport` unit tests for all OFF response, redirect, and error cases

### Phase M1-C — Normalization & Domain Processors (`3ecaac9`, `056ed62`, `2a1a264`)
- [x] `nutrition_processor.py`: separated `source_name`/`value_origin`/`data_state`, `inferred` default for unverified OFF values, guarded energy (`kcal` ↔ `kJ`) & salt/sodium conversions (never overwrite source or mask `invalid`/`conflicting`), conflict preservation (`value_numeric` kept in DB; API sets `value: null` + `reported_value`), `unknown` default (`not_applicable` deferred)
- [x] `ingredient_processor.py`: preserves `raw_text` per language, optional parsed items, `parse_status`
- [x] `allergen_processor.py`: `contains`/`may_contain`/`free_from`/`unknown` (`D-016`), absent tags → `unknown` (`__all__`)
- [x] `normalisation.py` + parameterized unit tests

### Phase M1-D — Cache-First Lookup & Concurrency Orchestration (`f586456`)
- [x] `product_lookup.py`: bounded process-local `KeyedLockRegistry` (idle-only eviction), atomic `UPDATE ... RETURNING` refresh claim (`45s` lease, `15-min` cooldown, `refresh_claim_id` fencing), transactional child-row replacement, Option B2 local rate-limit state (`failed_rate_limit`), stale fallback on transient errors vs `invalidated_*` on definitive `404`/`non_food` (and post-cooldown re-lookup), `data_provenance_log` preserving `submitted_barcode`
- [x] PostgreSQL 16 integration, lease-fencing & concurrency tests (`test_product_lookup_db.py`, `test_product_lookup_unit.py`)

### Phase M1-E — API Contract & Dependency Wiring (`cfa70e6`)
- [x] Public Pydantic v2 schemas (`ProductResponse`, `ErrorResponse`, `source_completeness_score`, basis-qualified `missing_fields`, exact `Decimal` strings, raw payload/warning exclusion), `app/dependencies.py` / `app/main.py` lifespan shared `OFFClient` + resilient disposal wiring, `GET /api/v1/products/{barcode}` (lookup only; no search endpoint), and unit/API/PostgreSQL 16 integration tests (`220/220` passed)

### Phase M1-E — Verification & Documentation
- [x] Ruff (`check` + `format --check`) and full `pytest` suite passing (`220 passed, 0 skipped`)
- [x] Update `DECISIONS.md`, `PROJECT_STATUS.md`, `WORK_LOG.md`, `ROADMAP.md`, `AI_CONTEXT.md`, and OpenSpec `tasks.md`

### Dependencies to learn
- Pydantic v2 validators (~2–3 hrs)
- FastAPI async endpoints and dependency injection (~2–3 hrs)
- httpx async client & `MockTransport` (~1–2 hrs)
- PostgreSQL JSONB, CHECK constraints & atomic `UPDATE ... RETURNING` (~2–3 hrs)

---

## Milestone 1B (M1-Frontend) — Manual Barcode & Product UI
**Goal:** Enter a barcode manually in Next.js → see a product detail page with nutrition, ingredients, allergens, and honest missing/conflicting/stale indicators.
**Estimated duration:** Week 5
**Status:** ✅ Complete & committed locally (`0b37086`)

**Completion criteria:** Manual barcode entry resolves to an SSR product page backed by `GET /api/v1/products/{barcode}`.

### Frontend tasks
- [x] Manual barcode entry form (`BarcodeEntryForm.tsx`, GS1 Mod-10 validation in `lib/barcode.ts`: 8, 12, 13, 14 digits)
- [x] `lib/types.ts`: strict TypeScript contracts matching M1-E Pydantic schemas (`ProductResponse`, `NutritionValueResponse`, `AllergenItemResponse`, `ProvenanceResponse`, `ErrorResponse`)
- [x] `lib/api.ts`: typed fetch (`fetchProductByBarcode`) to `GET /api/v1/products/{barcode}` with strict parser invariants and server-only `INTERNAL_API_URL` isolation
- [x] ~~`useProduct` hook~~ *(superseded by approved Next.js 16 Server Component + `<Suspense>` rendering via `loadProductForRoute` / `fetchProductByBarcode` in `app/product/[barcode]/page.tsx`)*
- [x] Product detail page (SSR + `<Suspense>`): identity card, standard `<img>` (`referrerPolicy="no-referrer"`, client-safe URL validation in `lib/urls.ts`), and 3-basis nutrition tables (handling `0.0000`, `value: null` + `reported_value` conflicts, invalid, and missing states)
- [x] Missing-data, conflicting-value, data-quality completeness, and freshness/stale fallback sections (`NutritionSection`, `DataQualityProvenanceSection`, stale banners)
- [x] `IngredientsSection` (recursive tree + `raw_only` / `unparseable` / `unknown` states)
- [x] `AllergensSection` (`contains` / `may_contain` / `free_from` / `unknown`, `__all__` fallback, conflicts, and non-medical disclaimer)
- [x] Error states & route boundaries: `422` (`INVALID_BARCODE`), `404` (`PRODUCT_NOT_FOUND` / `NON_FOOD_PRODUCT`), `502`, `503` (local/upstream rate limits, timeout, unavailable), `500`, `app/not-found.tsx`, and `app/product/[barcode]/error.tsx`
- [x] Note: Nutrition scoring remains excluded until Milestone 3 (`NutritionScore` not in M1).
- [ ] Optional manual live-browser desktop/mobile spot-check (Chrome DevTools automation unavailable in current environment)

---

## Milestone 2 — Camera Barcode Scanning
**Goal:** Scan real product barcodes with the device camera.
**Estimated duration:** Week 6–7
**Status:** ✅ Committed (`8ca805a`; real-device / live-browser camera verification checklist still outstanding)

**Completion criteria:** Point a phone camera at a food product's barcode and reach the product page automatically.

### Frontend tasks
- [x] `useBarcodeDetector` hook + `scanner-controller.ts`: explicit `"Start camera"` button, `BarcodeDetector` primary, same-stream dynamic `@zxing/browser` fallback (`EAN-8`, `UPC-A`, `EAN-13` only; `UPC-E` excluded; mandatory format metadata)
- [x] Scanner page (`/scan`): camera viewfinder, status/error guidance, and on-device privacy notice
- [x] On successful decode: stop camera cleanly and navigate once to `/product/[barcode]`
- [x] Camera permission denied / missing / insecure / unavailable: graceful fallback to manual `BarcodeEntryForm`
- [x] Mobile-responsive layout across `/`, `/scan`, and `/product/[barcode]` (plus `Header.tsx` & `app/page.tsx` Scan links)
- [x] `@zxing/browser` (`0.2.1`) package added and CI updated to Node `24`
- [ ] Real-device / live-browser camera verification checklist (EAN-13/UPC-A/EAN-8 hardware decode, permission denied, tab-switch LED shutoff)

### Dependencies to learn
- BarcodeDetector API + MediaStream API (~2–3 hrs)
- `@zxing/browser` integration (~1–2 hrs)

---

## Milestone 3 — Nutrition Intelligence (Scoring Engine v1 & OFF v3.6 Readiness)
**Goal:** Every eligible product receives a transparent, reproducible, versioned nutrition assessment (with honest withholding when incomplete, estimated, unattributed, or out-of-profile).
**Status:**
- **Stage 1 (`8f57027`):** ✅ Accepted & pushed (provisional, unvalidated `v1.0.0` methodology docs)
- **Stage 2 (`f9657a6`):** ✅ Complete & pushed (`services/scoring/` pure domain engine `v1.0.0` + 4 test suites + 23 reference vectors; unwired from M1 pipeline)
- **Phase 3A (`2e5700f`):** ✅ Committed locally (`backend/tests/fixtures/off_v3_6/` + `.gitattributes`: `20` sanitized fixtures, `manifest.json`, `collection_log.json`, `COLLECTION_REPORT.md`)
- **Proposal A (`56a9cff`):** ✅ Complete & pushed (tuple-based precision preservation `<= 24` sig frac digits, Alembic `0002`, bounded fixed-point serializer; CI Run #4 passing)
- **Stage 3A.1 (`e16afac`, `D-020`):** ✅ Accepted & committed locally (Docs/Spec baseline — provenance, bounded parsing & OFF v3.6 prerequisites)
- **Proposal B — Phases 1A–1C (`81a3333`–`d46dfed`):** ✅ **ACCEPTED, Committed & Pushed (`2026-12-22`, CI Run `50901870983` PASS)**
- **Stage 3B `v1.1.0` Methodology Addendum (`39f8141`, `SCORING_METHODOLOGY_V1_1.md`, `D-021`):** ✅ **APPROVED & Pushed (`2026-12-22`)**
- **Stage 3B Implementation (`v1.1.0` Engine, `0004`, Wiring & Tests):** ✅ **IMPLEMENTED, Audited (`ACCEPT`) & Verified (`2026-12-22`, uncommitted; `scoring_compute_enabled=False`)**

### Stages 1–2, Phase 3A, Proposal A & Stage 3A.1 (Completed & Preserved Baseline)
- [x] **Stage 1 (`8f57027`):** Provisional `v1.0.0` methodology accepted and pushed ([`docs/SCORING_METHODOLOGY_V1.md`](SCORING_METHODOLOGY_V1.md), `D-015`).
- [x] **Stage 2 (`f9657a6`):** Pure, acyclic `services/scoring/` domain engine `v1.0.0` (`types.py`, `hashing.py`, `taxonomy.py`, `adapter.py`, `v1.py`, `registry.py`, `__init__.py`), mandatory keyword-only `raw_payload` adapter contract, and `test_scoring_{adapter,hashing,taxonomy,v1}.py` reproducing all `23` reference vectors (`>=95%` stmt / `100%` hashing+registry coverage). Unwired from M1 runtime.
- [x] **Phase 3A (`2e5700f` — `backend/tests/fixtures/off_v3_6/`):** `20` sanitized OFF v3.6 fixtures (`phase3a-manifest-v2`), proving trace micronutrient `< 50 µg` precision requirements, empty `nutriments: {}`, `source == "estimate"` prevalence, and `0/20` Stage 2 category-source eligibility.
- [x] **Proposal A (`56a9cff`, Alembic `0002`):** Preserve source decimal precision end-to-end (`<= 24` sig frac digits, `< 10^8`, PostgreSQL unconstrained `Numeric()`, bounded Pydantic serializer, legacy v3 & `m1c-v1` parity preserved).
- [x] **Stage 3A.1 (`e16afac`, `D-020`):** Accepted `2026-12-16` (`D-020`): recognizes `"manufacturer"` as a distinct non-allowlisted provenance source (never equated with `"packager"` without authoritative evidence), keeps `"packaging"` / `"rules"` / `"ml"` non-allowlisted, requires never silently discarding unknown source keys and failing closed on scoring eligibility whenever unknown provenance source keys participate (while evaluating all category tags independently for exclusions), excludes `source == "estimate"` from score eligibility while preserving raw values/modifiers/provenance, keeps implemented `v1.0.0` frozen on `f9657a6`, and requires a separately approved `v1.1.0` methodology addendum + Stage 3B authorization for any scoring-rule change.

### Proposal B (Stage 3B-Pre) — Bounded OFF v3.6 Ingestion & Revision Identity (Phases 1A–1C Committed `81a3333`–`d6569e8`; 6 Follow-Up Tests Audited & Uncommitted)
- **Dependencies:** Accepted Stage 3A.1 (`D-020`) + Proposal A (`56a9cff`).
- **Delivered Scope:**
  - **Phase 1A (`✅ 81a3333`):** Bounded iterative RFC 8259 JSON parser (`bounded_json.py`) enforcing pre-decode `MAX_BYTES` (`2 MiB`) and incremental during-parse structural/container/node/string/numeric bounds + exact `Decimal` decoding, canonical snapshot/observation-set hashers, canonical `BoundedJsonLimits` upper bounds, legacy v3 compatibility, M-01/I-01 tests (`test_bounded_json.py`), and 4 offline benchmarks (`test_bounded_json_bench.py`).
  - **Phase 1B (`✅ ff2691c`):** Dual `/api/v3.6/` 32-field client/mapper/schemas (`config.py` `off_v36_enabled=False`, `client.py`, `mapper.py`, `schemas.py`), `nutrition_v36.py` + `normalisation.py` + `normalization_types.py` (exact `Decimal` v3.6 ingestion, per-nutrient `source_per`, estimate/modifier isolation, distinct `"manufacturer"` & unknown `tags_sources` preservation, frozen `v1.0.0` scoring untouched).
  - **Phase 1C (`✅ f391ef9` / docs `d6569e8`):** `ProductNutritionObservation` (24 columns, 22 `ck_obs_*` constraints), `ProductSourceRecord` 0003 snapshot/fencing columns & `ck_source_record_claim_state_consistency`, Alembic `0003` upgrade/fail-closed downgrade (applied to local PG `owls_nest`), and `product_lookup.py` Rev19 concurrency/persistence (strict global lock order, DB `clock_timestamp()` lease/cooldown evaluation, `P2a`/`P2b` zero-write `tx.rollback()`/`P2c`/`P2d`/`P2-Malformed`, `P3` `A1`/`A2a`/`A2b`/`A-Renewal` + `Branch C`, `Branch D` preserved `last_refresh_attempt_at` + separate `cooldown_until`, standalone `Branch B` `REPEATABLE READ READ ONLY` verifier, `P4` offline renormalization + `-1ms` claim rotation, and legacy `v3` parity).
- [x] **Phase 1A (`81a3333`):** Bounded iterative JSON parser, canonical serializer, hashers, limit validation, tests, and benchmarks.
- [x] **Phase 1B (`ff2691c`):** OFF v3.6 client/mapper, `nutrition_v36.py`, dual v3/v3.6 normalizer, ingestion-layer `"manufacturer"` & mixed/unknown provenance preservation, and 20-fixture checks (`off_v36_enabled=False`).
- [x] **Phase 1C (`f391ef9`, `d6569e8`):** Alembic `0003`, `ProductNutritionObservation`, `product_lookup.py` Rev19 concurrency & fencing, and PostgreSQL 16 integration verification (`411/411` initial suite, `49/49` focused, `alembic check` clean, Ruff clean).
- [x] **Phase 1C Follow-Up Concurrency & Fault-Injection Hardening Tests (`2026-12-22`, audited, uncommitted in `test_proposal_b_db.py`, `417/417` full suite):**
  - Split-registry (`KeyedLockRegistry` x2) concurrent cold-cache `lookup()` `P2a`+`P2b`/`P2d` race on PostgreSQL *(limitation: runs two independent services within one asyncio event loop rather than separate OS processes)*.
  - Lease expiry *during* a live `product_source_records FOR UPDATE` row-lock wait observed via `pg_blocking_pids()` (`clock_timestamp()`, real `2s` lease wait window).
  - End-to-end live PG `v3.6` `lookup()` refresh exercising `A-Renewal` Step 8 failure rollback on corrupted observation rows.
  - Barrier-interleaved `P3` active worker vs `P4` `-1ms` claim rotation race on live PG.
  - Step 7 post-flush observation hash corruption & transaction rollback across `P2a`/`P2c`/`P3`/`P4` *(limitation: fault-injected at `_verify_three_way_observation_hash` rather than spontaneous PG storage corruption)*.
  - Live PG `ERRCODE '40001'` retry (`begin_count == 2`) + concurrent MVCC check in `verify_committed_observations_readonly` *(limitation: PostgreSQL `ERRCODE '40001'` is deliberately raised inside the live `REPEATABLE READ READ ONLY` tx on attempt 1 rather than a natural `SERIALIZABLE`/standby failure)*.

### Stage 3B — Scoring Persistence & Pipeline Wiring (`v1.1.0`: Committed & Pushed `b0680c9`, Verified `2026-12-22`)
- **Delivered & Verified Scope:**
  - Implemented `v1.1.0` modules (`types.py`, `taxonomy_v1_1.py`, `adapter_v1_1.py`, `v1_1.py`, `dispatcher.py`), `ScoringResultRecord` + `Product.current_scoring_result_id`, migration `0004_scoring_results`, `ProductLookupService` hydration/persistence/lock-order wiring with `scoring_compute_enabled=False` default, canonical JSONB `input_snapshot` re-serialization verification (`verify_input_snapshot_hash`), and Stage 4 follow-up tests closing the residual `P2c` CAS overwrite, `Branch C` fenced claim loss, and `Branch D` `invalidated_non_food` DB scenarios (`test_scoring_stage3b_db.py`).
- [x] `v1.1.0` methodology addendum & architecture design recorded and approved (`docs/SCORING_METHODOLOGY_V1_1.md`, `D-021`, `39f8141`).
- [x] `v1.1.0` engine (`ScoreEngineV1_1`, `ScoringInputV1_1`, strict `v3`/`v3.6` dispatcher, `ObservationIntegrityError` pre-gate, JSONB canonical re-serialization check), immutable `scoring_results` + sole `products.current_scoring_result_id` pointer (`0004`), `ProductLookupService` wiring, `scoring_compute_enabled = False` config/verification, and full Stage 3B + residual `P2c`/`Branch C`/`Branch D non-food` PostgreSQL tests.

### Stage 4 — Public API Schema Extension, Compare & Scoring UI (Committed & Pushed `a4919a7`, `D-022`, Verified `2026-12-22`)
- **Delivered & Verified Scope (`2026-12-22`, `a4919a7`):**
  - Added default-disabled `Settings.scoring_public_exposure_enabled = False` with fail-closed `effective_scoring_public_exposure` enforcement (`ProductLookupService` suppresses exposure with `scoring=None` whenever `scoring_compute_enabled=False`), additive nullable `ProductResponse.scoring` (`ProductScoringResponse` isolating internal hashes/UUIDs/snapshots), zero-write `P2b` replay preservation for legacy unscored rows (`current_scoring_result_id IS NULL`), frontend TypeScript/API scoring validation, `NutritionScoreSection` (all `24` withholding code explanations, intervals, accurate unavailable `scoring === null` copy, mandatory `D-015` disclaimer), static `/about/scoring`, two-product `/compare` route & helpers (`100g`/`100ml` mismatch warning, single-side errors, mobile stacking), and `openspec/specs/public-product-scoring/spec.md`.
  - Verification: Backend **`439 passed, 0 failed, 0 skipped`** (`PG 16` at `0004`), Ruff & `alembic check` clean; Frontend `eslint`, `tsc --noEmit`, `npm test` (**59 passed, 0 failed**), `next build`, client `INTERNAL_API_URL` scan (`0` matches), live SSR HTTP E2E (`6/6` routes `200 OK`), `openspec validate --all` (**3/3 passed**). *(Chrome interactive desktop/mobile visual QA and physical hardware camera QA remain pending due to local `DevToolsActivePort` unavailability.)*
- [x] Public `ProductResponse` scoring contract, fail-closed `scoring_public_exposure_enabled = False` config/verification, `NutritionScoreSection`, `/about/scoring`, `/compare` UI, OpenAPI/OpenSpec, and backend/frontend verification (`a4919a7`).

### Stage 5 / `v2.0.0` Phases — Safety Infrastructure, Scientific Gate & Staged Rollout
- [x] **Phase 1 + Phase 2A (`v2.0.0` Unwired Infrastructure, uncommitted on `e780b26`):** `Gate 0` Product Safety Classifier (`classifier.py`, `taxonomy_v2.py`), Controlled Category Registry with `0` approved default profiles (`registry_v2.py`), unit-safe `input_sets` scaling & `obs-v2` guards (`adapter_v2.py`), generic `ScoreEngineV2` (`v2.py`, `dispatcher.py` `get_engine("v2.0.0")`), `test_scoring_{classifier,registry_v2,v2}.py`, `docs/SCORING_METHODOLOGY_V2.md`, and `D-024` (`v1.0.0`/`v1.1.0`, `0004 (head)`, `ProductLookupService`, flags `False`, and `frontend/` untouched).
- [ ] **Phase 2B (Scientific Approval Gate):** Independent nutrition-expert review & ratification of provenance (`packaging`/`manufacturer`), bounded sugar uncertainty intervals, plain/mineral water anchors, calibration vectors, seasoning exclusions, and new category profile thresholds.
- [ ] **Phase 3 & 4 (`0005`, Lookup Wiring & 4-Stage Rollout):** Implement Alembic `0005` + runtime wiring + rate-limited backfill CLI (`<= 10 req/min`), verify PG16/frontend, then activate `OFF_V36_ENABLED`, `SCORING_COMPUTE_ENABLED`, audited backfill, and `SCORING_PUBLIC_EXPOSURE_ENABLED` only after separate acceptance sign-off.

### Dependencies to learn
- Algorithm design for scoring (domain knowledge, not new technology)
- pytest parametrised testing (~1–2 hrs)

---

## Milestone 4 — Polish and Public MVP
**Goal:** Application ready for real users.
**Estimated duration:** Week 11–14
**Status:** ⏳ **Stage A (`43b9aba`), Data-Quality Fixes (`6899ba6`), & Initial Cloud Provisioning (`deae259`) Pushed/Deployed; Consolidated Local Stabilization Ready for Review/Commit; Hosting Tuning, Physical Camera QA & Stage 5 Scientific Gate Pending**

**Completion criteria:** Public URL accessible. Product pages shareable. No broken or empty error states. ODbL attribution present. Allergen disclaimer present. API rate-limited.

### M4 Stage A — Operational Hardening, Backfill Tooling, Metadata & Data-Quality Fixes (`43b9aba`, `6899ba6`, unpushed)
- [x] Dependency-free per-IP sliding-window HTTP rate limiting middleware (`app/services/http_rate_limit.py`, `/api/v1/*` protected with `HTTP 429` + `Retry-After` + `ErrorResponse`, `/health` exempt, explicit `trusted_proxy_cidrs_raw` CIDR boundary + multi-header `X-Forwarded-For` handling + single-process vs multi-worker edge-proxy limitation documented)
- [x] Production CORS validation in `Settings` (requires explicit `https://` origins and rejects empty/wildcard/`null` when `app_env="production"`)
- [x] Sanitized structured operational JSON logging (`app/services/observability.py`) covering lookup fresh hits, cache-miss fetches, refreshes, failure/stale fallbacks, cooldown skips, fail-closed exposure suppression, and `429` ingress rate limits
- [x] Safe offline scoring backfill service & CLI (`app/services/scoring_backfill.py`, `app/cli/scoring_backfill.py`): default read-only `--dry-run`, hard fail-closed `STAGE5_SCIENTIFIC_APPROVAL_GRANTED = False` gate + explicit `--confirm-stage5-approved` operator acknowledgement (`--confirm-stage5-approved` alone cannot authorize writes), global Rev19 lock order (`products FOR NO KEY UPDATE` -> `product_source_records FOR UPDATE`), keyset pagination, idempotency, integrity-error isolation, and JSON/text audit reporting *(live execution blocked & not performed pending M3 Stage 5 scientific approval)*
- [x] Next.js `generateMetadata` + OpenGraph cards, React `cache()` single-fetch deduplication on `/product/[barcode]`, dynamic `/compare` metadata, conservative script-escaped Schema.org `Product` / `NutritionInformation` JSON-LD (`frontend/lib/metadata.ts`), and root `frontend/app/global-error.tsx` recovery boundary
- [x] Allergen badges refined (`contains` / `may_contain` / `free_from` / `unknown` with legal disclaimer — delivered in M1-Frontend & D-016)
- [x] Open Food Facts attribution in footer (ODbL 1.0 compliance — delivered in M1-Frontend & Stage 4)
- [x] OpenSpec `openspec/specs/operational-hardening-and-backfill/spec.md` & architecture decision `D-023`
- [x] Post-QA allergen precautionary/trace extraction (`OFF_PRODUCT_FIELDS` + `allergen_processor.py` + `AllergensSection.tsx` missing-trace caution & `Inferred`/`Declared` badges), additive `quantity` & `is_in_taxonomy` preservation, `percent_estimate=0` suppression, contradiction flagging, 3-product P4 offline renormalization + live Playwright Chromium (`1280x800`) inspection (`6899ba6`, `459/459` backend + `66/66` frontend)

### M4 Stage B — Infrastructure, Stabilization & Public Release (`deae259` Deployed; Stabilization Uncommitted Locally)
- [x] Push local commits (`43b9aba`, `6899ba6`, `baa7286`) to `origin/main`, harden production `Dockerfile` / `.env.example` / `DEPLOYMENT.md` (`deae259`), and confirm GitHub Actions CI passes
- [x] Provision initial cloud stack: Supabase (`kbgkhfmgyibfgrsbofdc`, Session Pooler port `5432`, SSL `require`), Render (`owls-nest-api`), and Vercel (`owls-nest-web`), configure `DATABASE_URL` / `APP_ENV=production` / `CORS_ORIGINS_RAW` / `NEXT_PUBLIC_API_URL`, and apply Alembic `0001`–`0004` (`0004 (head)`)
- [x] Controlled production verification lookup for `8901058003017` (`200 OK`, single DB persistence, `scoring: null`, all 4 rollout/scientific flags `False`)
- [x] Consolidated MVP Stabilization (local, uncommitted on `deae259`): fix `375px` horizontal overflow (`ProductComparisonView` & product sections), add `connection()` dynamic opt-out on `/product/[barcode]` & `/compare`, escape `%` in `backend/alembic/env.py`, add `GET /health/ready` (`SELECT 1` `200`/`503`) + OpenSpec `system-health`, inspect Render proxy headers (`Server: cloudflare`, `rndr-id`, `x-render-origin-server: uvicorn`; keep `TRUSTED_PROXY_CIDRS_RAW=""` fail-closed pending verified CIDRs), fix `NutritionSection` status badge & real barcode samples (`backend`: `466/466`, `frontend`: `70/70`, Playwright `375×812`/`1280×800`: `0` overflow across all 8 routes)
- [ ] Commit, push, and redeploy stabilization updates to Render & Vercel, then verify live production `/health/ready`, `/compare`, and `/product/[barcode]`
- [ ] Confirm no cold-start spin-down on production tier (~27s free-tier wake observed on Render) and verify Render internal reverse-proxy CIDRs before configuring `TRUSTED_PROXY_CIDRS_RAW` / edge rate limiting
- [ ] Supabase storage: set alert at 400 MB
- [ ] Physical device `/scan` camera QA completed over production HTTPS (desktop & mobile hardware: `EAN-8`, `UPC-A`, `EAN-13`, permission denial, LED shutoff)
- [ ] Post-M3 Stage 5 scientific approval obtained before running `--execute --confirm-stage5-approved` backfill or enabling rollout flags (`off_v36_enabled`, `scoring_compute_enabled`, `scoring_public_exposure_enabled`)

---

## Milestone 5 — Post-MVP (Deferred)
**Goal:** Expand product to serve returning users and specific needs.
**Status:** 🔮 Deferred — not planned for first release. Do not implement prematurely.

| Feature | Notes |
|---|---|
| User accounts | Supabase Auth |
| Scan history | Requires auth |
| Personalised allergen filtering | Requires auth |
| Multi-language product names | OFF supports multiple languages |
| Regional scoring variants | Different markets, different nutritional priorities |
| PWA upgrade | Offline support, install prompt |
| Native mobile app | React Native (TBD) |
| LLM ingredient explanations | Summarise only — never generate numbers |
| Contribute corrections to OFF | Write API — requires OFF account |
| Nutri-Score / NOVA integration | Use OFF fields already retrieved |
