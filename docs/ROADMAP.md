# ROADMAP.md — OWL's Nest

> **Status:** Milestone 0 (`0196d36`), Milestone 1 (`M1-Backend` `cfa70e6`; `M1-Frontend` `0b37086`), and Milestone 2 (`8ca805a`, real-device camera check outstanding) complete locally. **M3 Stage 1 (Documentation Only)** (`docs/SCORING_METHODOLOGY_V1.md` + `D-015`) baseline, **Option B Stage 1 addendum + mandatory adapter-contract clarification**, and **Gate 1(v) Canonical Hash-Completeness Addendum (`21`-key contract & `23` vectors)** accepted `2026-12-14` as a **provisional, unvalidated** documentation baseline; **Stage 2+ implementation Not Started — Not Authorized** (requires separate explicit authorization). `M4` has **not** started; `M5` is deferred.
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

## Milestone 3 — Nutrition Intelligence (Scoring Engine v1)
**Goal:** Every eligible product receives a transparent, reproducible, versioned nutrition assessment (with honest withholding when incomplete/out-of-profile).
**Estimated duration:** Week 8–10
**Status:** 🟡 Stage 1 baseline + Option B addendum & adapter-contract clarification + Gate 1(v) 21-key addendum accepted `2026-12-14` ([`docs/SCORING_METHODOLOGY_V1.md`](SCORING_METHODOLOGY_V1.md) + `D-015` — provisional & unvalidated documentation baseline only); Stage 2+ implementation **Not Started — Not Authorized** (requires separate explicit authorization)

**Completion criteria:** Eligible products display a normalized score / `A`–`E` presentation band (or ascending `B–A` interval when bounded) clearly labeled as a limited score over selected label nutrients (explicitly disclaiming overall nutritional quality, health/safety/medical/dietary-suitability claims, and official certification/endorsement), honest withholding (`scoreable = false`) when inputs/categories/schema cannot be scored, factual evidence disclosures only (no confidence score), separate processing indicators, and the planned static `/about/scoring` documentation page.

### Stage 1 — Methodology & Decision Specification (Documentation Only — Baseline, Option B Addendum & Gate 1(v) 21-Key Addendum Accepted `2026-12-14`)
- **Deliverables:** [`docs/SCORING_METHODOLOGY_V1.md`](SCORING_METHODOLOGY_V1.md), `D-015` in [`docs/DECISIONS.md`](DECISIONS.md), and synchronized tracking documentation.
- **Stage boundary / exclusions:** Zero application code, Pydantic/TypeScript schemas, Alembic migrations, dependencies, or config changes. Acceptance covers documentation only and does **not** authorize Stage 2 or validate OFF v3.6 integration, real-world category qualification, beverage eligibility, or scientific/clinical validity.
- **Gate to Stage 2:** Initial Stage 1 baseline (`2026-12-14`), Option B Stage 1 addendum + mandatory adapter-contract clarification (`2026-12-14`), and Gate 1(v) Canonical Hash-Completeness Addendum (`2026-12-14`, 21-key contract & 23 vectors) accepted; **separate explicit developer authorization still required before Stage 2 starts** (while keeping Section 9's Stage 2 synthetic fixture scope, deferred `total_sugars_proxy` parser completeness, unvalidated beverage scoring eligibility, and Stage 3+ OFF v3.6 / scientific-validation limits unresolved).
- [x] Developer reviews and accepts initial Stage 1 methodology documentation (`D-015`, [`docs/SCORING_METHODOLOGY_V1.md`](SCORING_METHODOLOGY_V1.md) — **baseline accepted `2026-12-14` as provisional, unvalidated documentation baseline only; Stage 2+ not authorized**)
- [x] Developer reviews and accepts Option B Stage 1 documentation addendum + mandatory adapter-contract clarification (`raw_product_type` 19th key, exact `type(v) is str`, scalar-preserving invalid numeric hashing, mandatory keyword-only `raw_payload: Mapping[str, Any]` contract with zero fallback & Stage 2/Stage 3 boundary, acyclic Stage 2 DAG / common registry dispatch / `test_scoring_adapter.py` / branch coverage specification — **accepted `2026-12-14` as documentation only; Stage 2+ remains Not Started — Not Authorized**)
- [x] Developer reviews and accepts Gate 1(v) Canonical Hash-Completeness Addendum (`21`-key canonical payload adding `raw_nutriments_state` & `duplicate_nutrition_rows`, strict `type(v) is str | None` grouping, fail-closed unsupported-slot capture under Gate 1 precedence, type-safe `resolve_derivation_rule_version`, and `23` Section 8.1 reference vectors — **accepted `2026-12-14` as documentation only; Stage 2+ remains Not Started — Not Authorized**)
- [ ] Developer explicitly authorizes **M3 Stage 2** implementation (`services/scoring/` pure engine & Stage 2 unit tests — **pending separate explicit authorization**)
- [ ] Developer decides deferred Stage 2 / Stage 3+ items (confirming synthetic fixture authorization for Stage 2, unlocking `total_sugars_proxy` via parser span-completeness, keeping `non_dairy_beverages_100ml` unvalidated until `"100ml"` + accepted-provenance fixtures exist, capturing live `/api/v3.6/` fixtures for older stored OFF revisions, and resolving the Stage 3+ OFF v3.6 dependencies — `v3.6` integration, validated `product.nutrition` vs. M1 `nutriments` normalization without treating `source: "estimate"` as declarative/verified, `"manufacturer"`/`"packaging"` provenance without auto-allowing either, and beverage scoring coverage)

### Stage 2 — Pure Scoring Domain Engine & Hashing (Not Started — Not Authorized)
- **Dependencies:** Stage 1 baseline & Option B addendum (+ mandatory adapter-contract clarification) accepted (`2026-12-14`) **+ separate explicit Stage 2 authorization (pending)**; existing M1-C `NormalizedNutritionItem` / `NormalizedProduct` domain types; **explicit authorization to use synthetic normalized + explicit un-coerced `raw_payload` fixtures** while live `/api/v3/` (`schema_version = 999`) and `/api/v3.6/` (`nutriments = {}`) remain blocked and existing M1 `NormalizedProduct` / `ProductLookupResult` do not retain non-food / subclass / `Enum` raw types or `raw_payload` across the lookup boundary.
- **Deliverables:** Pure, side-effect-free `services/scoring/` acyclic domain package (`Level 0 types.py` → `Level 1 hashing.py` [pure] → `Level 2 taxonomy.py` → `Level 3 adapter.py` & `v1.py` → `Level 4 registry.py` [common `get_scoring_engine` dispatch for `evaluate_score`, `compute_input_hash`, and `serialize_scoring_input`] → `Level 5 __init__.py` — `"v1.0.0"` specification once implemented), **mandatory keyword-only `adapter.build_scoring_input(normalized_product, *, raw_payload: Mapping[str, Any], ...)` contract** (no default and no silent fallback; Gate 1(i), Gate 1(ii), and canonical hashing derive raw fields strictly from supplied `raw_payload` and never reconstruct from `NormalizedProduct.product_type`, `NormalizedProduct.source_schema_version`, `raw_payload_dict()`, or `OFFProductRaw.model_dump()`; preserves raw vs. normalized separation and runtime `source_api_version` [`"v3"` vs. `"v3.6"`]), ordered Gate 1–5 eligibility & failure precedence, invalid scalar vs. non-scalar object encoding, `sugar_basis` derivation, separated `categories_tags` / `tags_sources.categories` exact matching, shared `_encode_raw_product_field()` + bounded depth-4 `_sanitize_non_json_schema_value()` (pinning the exact nested `float`-subclass wrapper key and distinguishing nested custom `list`/`dict`/`Mapping` subclasses from built-in `list`/`dict`) + recursive `_canonicalize_for_hash()`, implementing all 4 planned Stage 2 test suites (`backend/tests/test_scoring_adapter.py` [including explicit raw-payload fixtures, adversarial raw types, and no-fallback proofs], `tests/test_scoring_hashing.py` [including nested `float`/`list`/`dict`-subclass checks], `tests/test_scoring_taxonomy.py`, `tests/test_scoring_v1.py`) passing `uv run pytest -v --cov=app/services/scoring --cov-branch --cov-report=term-missing tests/test_scoring_adapter.py tests/test_scoring_hashing.py tests/test_scoring_taxonomy.py tests/test_scoring_v1.py` with **`>= 95%` statements**, **`>= 92%` branches**, and **`100%` statements + branches** on `hashing.py` & `registry.py`, and 30–50 synthetic product engineering benchmark (`non_dairy_beverages_100ml` kept flagged as empirically unvalidated).
- **Stage boundary / exclusions:** Zero changes to M1 normalization, lookup, persistence, schemas, or ORM models/Alembic migrations; zero OFF HTTP client, API endpoint, or frontend UI changes; and **no claim of production cache-hit or DB recalculation integration** in Stage 2.
- **Gate to Stage 3:** Independent review **PASS**, all offline unit/benchmark checks & branch coverage gates & Ruff/formatting passing, and explicit Stage 3 authorization.
- [ ] Scoring engine v1 (`services/scoring/types.py`, `hashing.py`, `taxonomy.py`, `adapter.py`, `v1.py`) implementing the approved `v1.0.0` specification (`engine_version = "v1.0.0"` once implemented), mandatory-`raw_payload` `adapter.build_scoring_input(...)`, Gate 1–5 precedence, exact normalized tag matching, recursive hashing, and Stage 2 test suite (`test_scoring_adapter.py` incl. adversarial raw types, `test_scoring_hashing.py`, `test_scoring_taxonomy.py`, `test_scoring_v1.py` with `--cov-branch` targets)
- [ ] Scoring registry (`services/scoring/registry.py`) & `__init__.py` common dispatch (`evaluate_score`, `compute_input_hash`, `serialize_scoring_input`)

### Stage 3 — Persistence, Migration & OFF v3.6 Integration (Not Started)
- **Dependencies:** Stage 2 approved; Stage 3+ raw-payload/OFF v3.6 dependencies resolved (explicit `OFFFetchedProduct.raw_payload` live-fetch + `ProductSourceRecord.raw_payload` cache-hit/recalculation propagation without reconstruction from `NormalizedProduct`/`ProductLookupResult` scalars, PostgreSQL `JSONB` round-trip verification for raw `schema_version` / `product_type` values, live-fetch vs. cache-hit scoring parity, `v3.6` integration + validated `product.nutrition` vs. M1 `nutriments` normalization layer before pinning `/api/v3.6/product/{barcode}.json`, never treating `source: "estimate"` as declarative/verified, `"manufacturer"`/`"packaging"` category provenance, suitable `"100ml"` + accepted-provenance beverage fixtures, and older stored OFF revisions); existing M1-A/M1-B/M1-D models & `ProductLookupService`.
- **Deliverables:** Alembic migration adding `scoring_results` (`UNIQUE (product_id, engine_version, input_hash)`, no `confidence` column) + `products` (`categories_tags`, `additives_tags`) + ORM models; pinning OFF client to `/api/v3.6/product/{barcode}.json` and extending `OFF_PRODUCT_FIELDS` / `OFFProductRaw` / `NormalizedProduct` / `ProductLookupResult` for `categories_tags`, `additives_tags`, and `raw_payload` propagation; integrating `ScoringService` into `ProductLookupService` (`OFFFetchedProduct.raw_payload` on live fetch/refresh and `ProductSourceRecord.raw_payload` on cache hit/recalculation, `ON CONFLICT DO NOTHING` append-only history, identical `ScoringInput`/`input_hash`/`ScoringResult` between live fetch and cache hit) and live PostgreSQL 16 integration + `JSONB` raw `schema_version` round-trip tests.
- **Stage boundary / exclusions:** No public API route/response changes and no frontend UI changes.
- **Gate to Stage 4:** Independent review **PASS**, all offline and live PostgreSQL 16 tests passing (`0` skipped), and explicit Stage 4 authorization.
- [ ] `scoring_results` & `products` (`categories_tags`, `additives_tags`) Alembic migration + OFF `/api/v3.6/product/{barcode}.json` pinning + `ProductLookupService` integration + live PostgreSQL 16 tests

### Stage 4 — Public API Schema Extension & HTTP Contract Tests (Not Started)
- **Dependencies:** Stage 3 approved; existing M1-E `ProductResponse` schema and `GET /api/v1/products/{barcode}`.
- **Deliverables:** Additive strict Pydantic v2 scoring/analysis response extension on `ProductResponse` (limited score / `A`–`E` presentation band / ascending interval, `missing_inputs`, `withholding_reason`, `sugar_basis`, `added_sugars` provenance disclosures, separate `additives_tags` / `from_palm_oil` cues; zero confidence field; `/api/v1/scoring/methodology` kept deferred), FastAPI API & live PostgreSQL HTTP tests, and OpenAPI schema verification.
- **Stage boundary / exclusions:** No frontend UI or route changes.
- **Gate to Stage 5:** Independent review **PASS**, full backend + OpenAPI + OpenSpec verification passing, and explicit Stage 5 authorization.
- [ ] Public `ProductResponse` additive scoring/analysis contract, API/PostgreSQL HTTP tests, and OpenAPI verification

### Stage 5 — Frontend Nutrition Intelligence UI & Static Explainer (Not Started)
- **Dependencies:** Stage 4 approved; existing M1-Frontend SSR `/product/[barcode]` page and strict `lib/api.ts` / `lib/types.ts` parser.
- **Deliverables:** Updated frontend TypeScript contracts & runtime parser; `NutritionScore` component (`A`–`E` band / ascending `{grade_min}–{grade_max}` interval, honest `scoreable = false` withheld state, factual evidence disclosures only, separate processing cues, and mandatory limited-nutrient / non-overall-quality / non-claim / non-endorsement safeguards); planned static `"How is this scored?"` page (`/about/scoring`); and frontend unit, lint, type-check, build, and SSR verification.
- **Stage boundary / exclusions:** No M4 deployment/SEO work; no scientific reliability claims.
- **Final M3 Gate:** Stage 5 independent review **PASS** + full-stack backend/PostgreSQL/frontend verification; separate **post-M3 gate** requiring independent nutrition-expert review & stratified validation before any clinical/scientific reliability claims:
- [ ] `NutritionScore` component, strict `lib/api.ts` scoring contract updates, planned `/about/scoring` page, and distinct withheld UI state (`scoreable = false`)
- [ ] Independent nutrition-expert review & stratified validation (post-M3 gate before any scientific reliability claims)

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
