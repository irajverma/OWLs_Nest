# ROADMAP.md — OWL's Nest

> **Status:** Milestone 0 (`0196d36`), Milestone 1 (`M1-Backend` `cfa70e6`; `M1-Frontend` `0b37086`), Milestone 2 (`8ca805a`, real-device camera check outstanding), CI fixes (`462ed9f`), **M3 Stage 1** (`8f57027`), **M3 Stage 2** (`f9657a6`, pure scoring engine `v1.0.0`, unwired), **M3 Phase 3A** (20 sanitized OFF v3.6 fixtures accepted `2026-12-15`, untracked), **Proposal A** (`56a9cff`, source Decimal precision preserved, CI Run #4 `49609587711` passing), and **Stage 3A.1 (`D-020`, `2026-12-16`, docs only — ACCEPTED)** are complete. `D-020` establishes the approved category-provenance policy (keeping `"manufacturer"` distinct from `"packager"` and non-allowlisted alongside `"packaging"` / `"rules"` / `"ml"`, never discarding unknown provenance keys, failing closed whenever unknown source keys participate in category provenance, and evaluating all category tags independently for exclusions), non-score-eligibility of `source == "estimate"`, Proposal B vs. Stage 3B `v1.1.0` boundary, separate OFF v3.6 dual-contract ingestion (`Proposal B`), and planned default-disabled scoring feature flags (not yet implemented in `backend/app/config.py`). **Proposal B (Stage 3B-Pre) and Stage 3B (`v1.1.0`) remain Not Started — Not Authorized.** `M4` (incl. hardware camera QA, deployment, rate limiting) has **not** started; `M5` is deferred.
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
- **Phase 3A (`off_v3_6/`):** ✅ Accepted `2026-12-15` (untracked evidence set: `20` sanitized fixtures, `manifest.json`, `collection_log.json`, `COLLECTION_REPORT.md`)
- **Proposal A (`56a9cff`):** ✅ Complete & pushed (tuple-based precision preservation `<= 24` sig frac digits, Alembic `0002`, bounded fixed-point serializer; CI Run #4 passing)
- **Stage 3A.1 (`D-020`):** ✅ Accepted `2026-12-16` (Docs/Spec baseline only — provenance, bounded parsing & OFF v3.6 prerequisites)
- **Proposal B (`Stage 3B-Pre`) & Stage 3B+:** ⏳ **Not Started — Not Authorized**

### Stages 1–2, Phase 3A, Proposal A & Stage 3A.1 (Completed & Preserved Baseline)
- [x] **Stage 1 (`8f57027`):** Provisional `v1.0.0` methodology accepted and pushed ([`docs/SCORING_METHODOLOGY_V1.md`](SCORING_METHODOLOGY_V1.md), `D-015`).
- [x] **Stage 2 (`f9657a6`):** Pure, acyclic `services/scoring/` domain engine `v1.0.0` (`types.py`, `hashing.py`, `taxonomy.py`, `adapter.py`, `v1.py`, `registry.py`, `__init__.py`), mandatory keyword-only `raw_payload` adapter contract, and `test_scoring_{adapter,hashing,taxonomy,v1}.py` reproducing all `23` reference vectors (`>=95%` stmt / `100%` hashing+registry coverage). Unwired from M1 runtime.
- [x] **Phase 3A (`backend/tests/fixtures/off_v3_6/`):** `20` sanitized OFF v3.6 fixtures (`phase3a-manifest-v2`), proving trace micronutrient `< 50 µg` precision requirements, empty `nutriments: {}`, `source == "estimate"` prevalence, and `0/20` Stage 2 category-source eligibility.
- [x] **Proposal A (`56a9cff`):** Preserve source decimal precision end-to-end (`<= 24` sig frac digits, `< 10^8`, PostgreSQL unconstrained `Numeric()`, Alembic `0002`, bounded Pydantic serializer, legacy v3 & `m1c-v1` parity preserved).
- [x] **Stage 3A.1 (`D-020`):** Accepted `2026-12-16` (`D-020`): recognizes `"manufacturer"` as a distinct non-allowlisted provenance source (never equated with `"packager"` without authoritative evidence), keeps `"packaging"` / `"rules"` / `"ml"` non-allowlisted, requires never silently discarding unknown source keys and failing closed on scoring eligibility whenever unknown provenance source keys participate (while evaluating all category tags independently for exclusions), excludes `source == "estimate"` from score eligibility while preserving raw values/modifiers/provenance, keeps implemented `v1.0.0` frozen on `f9657a6`, and requires a separately approved `v1.1.0` methodology addendum + Stage 3B authorization for any scoring-rule change.

### Proposal B (Stage 3B-Pre) — Bounded OFF v3.6 Ingestion & Revision Identity (Not Started — Not Authorized)
- **Dependencies:** Accepted Stage 3A.1 (`D-020`) + Proposal A (`56a9cff`) + separate explicit authorization.
- **Exact Scope:**
  - **Bounded JSON parser & exact `Decimal` decoding:** Enforce `MAX_BYTES` against the response body before parsing; enforce `MAX_DEPTH`, `MAX_CONTAINER_ELEMENTS`, and `MAX_TOTAL_NODES` **during** parsing via a streaming/token-level parser or another demonstrably bounded approach before an unbounded object tree is constructed (do not treat `json.loads(..., parse_float=Decimal)` + post-parse structural validation as pre-allocation enforcement; no parser dependency selected yet); explicitly bound numeric-token length and exponent limits before accepting numbers; decode directly to `Decimal` with zero `float` conversion.
  - **Ingestion-layer `"manufacturer"` & mixed `tags_sources` provenance preservation (no scoring-rule activation):** Proposal B may recognize, parse, and preserve `"manufacturer"` and mixed `tags_sources` as distinct ingestion metadata (preserving every recognized classification independently, keeping `"manufacturer"` distinct from `"packager"`, preserving all unknown provenance information, and never silently discarding unknown source keys), **without** modifying frozen `v1.0.0` scoring rules or taxonomy. Implemented `v1.0.0` (`f9657a6`) remains frozen and reproducible; any scoring-rule change requires a separately approved `v1.1.0` methodology addendum and Stage 3B authorization.
  - **Separate `/api/v3.6/` ingestion contract:** `OFF_PRODUCT_FIELDS` extended for `categories_tags`, `additives_tags`, `nutrition`; legacy `/api/v3/` contract & Proposal A preserved cleanly.
  - `nutrition.aggregated_set.nutrients` normalizer: per-nutrient `source_per` routing (`100g`/`100ml`/`serving`), deterministic nutrient-specific `{value, unit}` conversion, `value_computed` non-override, explicit uncertainty/modifier handling (`~`, `<`, `>`), and exclusion of `source == "estimate"` from `"known"` scoreable rows while preserving `raw_value_text`, `raw_unit`, `source`, and `modifier` for audit/display.
  - `Product` (`categories_tags`, `additives_tags`) & `ProductSourceRecord` (`source_snapshot_hash`, `source_revision`, monotonic `normalization_generation` fencing) + Alembic migration `0003`.
- **Acceptance Criteria:** Safe ingestion, normalization, and provenance preservation across all `20` Phase 3A fixtures (including `"manufacturer"` and mixed/unknown `tags_sources`) without altering implemented `v1.0.0` scoring rules or taxonomy; bounded streaming/token-level parser resource-limit tests passing before tree allocation; legacy v3 tests intact; live PostgreSQL `0001 -> 0002 -> 0003` + downgrade verified; runtime scoring remains unwired (planned flags `scoring_compute_enabled` and `scoring_public_exposure_enabled` are introduced later in Stage 3B and Stage 4, respectively).
- [ ] Bounded streaming/token-level parser, dual v3/v3.6 normalizer, ingestion-layer `"manufacturer"` & mixed-`tags_sources` provenance preservation, `source_snapshot_hash`/`normalization_generation` schema (`0003`), and 20-fixture regression tests.

### Stage 3B — Scoring Persistence & Pipeline Wiring (`v1.1.0`, Not Started — Not Authorized)
- **Dependencies:** Proposal B complete + separately approved `v1.1.0` methodology addendum & explicit Stage 3B authorization.
- **Deliverables:** Separately approved `v1.1.0` methodology addendum and implementation (`taxonomy.py`, `TAG_SOURCE_RULE_HASH`, and `adapter.py` / `v1.py` behavior for distinct non-allowlisted `"manufacturer"`, deterministic fail-closed scoring eligibility whenever unknown provenance source keys participate, independent `EXCLUSION_TAGS` evaluation across all category tags, and v3.6 rules, while keeping implemented `v1.0.0` frozen and reproducible), immutable `scoring_results` (`UNIQUE (product_id, engine_version, input_hash)`) + transactional current-score pointer (`0004`), explicit `raw_payload` propagation on live fetch & PostgreSQL cache hit, and **introducing and verifying the planned default-disabled `scoring_compute_enabled = False` config flag in `backend/app/config.py`** (not yet implemented).
- **Acceptance Criteria:** Byte-identical `ScoringInput`, `input_hash`, and `ScoringResult` across live fetch and PostgreSQL `JSONB` cache hit; `scoring_compute_enabled = False` default verified; `0` failures in full pytest + DB tests.
- [ ] Explicit `v1.1.0` methodology addendum approval & implementation, immutable `scoring_results` (`0004`), `ProductLookupService` wiring, `scoring_compute_enabled = False` config/verification, and live/cache parity tests.

### Stage 4 — Public API Schema Extension, Compare & Scoring UI (Not Started)
- **Dependencies:** Stage 3B accepted + explicit product release decision on exposing provisional scores prior to post-M3 scientific validation.
- **Deliverables:** Additive `ProductResponse` scoring extension (**introducing and verifying the planned default-disabled `scoring_public_exposure_enabled = False` config flag in `backend/app/config.py`** — not yet implemented), `NutritionScore` component (with limited-nutrient / non-overall-quality / non-claim / non-endorsement disclaimers and distinct withheld state), static `/about/scoring`, and MVP **two-product comparison UI** (`/compare`).
- [ ] Public `ProductResponse` scoring contract, `scoring_public_exposure_enabled = False` config/verification, `NutritionScore`, `/about/scoring`, `/compare` UI, OpenAPI/OpenSpec & frontend verification.

### Stage 5 (M4 Prerequisites) — Post-M3 Scientific Gate & Hardware QA (Not Started)
- [ ] Independent nutrition-expert review & stratified validation (required before any clinical/scientific reliability claims).

### Dependencies to learn
- Algorithm design for scoring (domain knowledge, not new technology)
- pytest parametrised testing (~1–2 hrs)

---

## Milestone 4 — Polish and Public MVP
**Goal:** Application ready for real users.
**Estimated duration:** Week 11–14
**Status:** ⏳ Not started — depends on M3

**Completion criteria:** Public URL accessible. Product pages shareable. No broken or empty error states. ODbL attribution present. Allergen disclaimer present. API rate-limited.

### Backend tasks
- [ ] slowapi rate limiting middleware
- [ ] CORS restricted to production Vercel domain (no wildcard)
- [ ] Verify 30-day synchronous refresh & 15-minute cooldown metrics/logging in production (D-M1-04)

### Frontend tasks
- [ ] Allergen badges refined: `contains` / `may_contain` / `free_from` / `unknown` with legal disclaimer (D-016)
- [ ] Open Food Facts attribution in footer (ODbL 1.0 compliance)
- [ ] Error boundary pages
- [ ] Next.js `metadata` API: page titles, `og:` tags for shareable product pages
- [ ] JSON-LD structured data on product pages

### Infrastructure tasks
- [ ] Backend hosting provider selected and deployed (compare Render / Railway / Fly.io — see D-010)
- [ ] Confirm no cold-start spin-down on selected hosting tier
- [ ] Vercel project connected to `frontend/`
- [ ] Supabase project provisioned; connection string added to production environment variables
- [ ] Supabase storage: set alert at 400 MB
- [ ] CORS updated to restrict to production frontend domain

### Dependencies to learn
- Next.js metadata API (~1 hr)
- JSON-LD structured data (~1–2 hrs)
- slowapi middleware (~1 hr)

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
