# ROADMAP.md — OWL's Nest

> **Status:** Milestone 0 (`0196d36`) and Milestone 1 (`M1-Backend` `cfa70e6`; `M1-Frontend` `0b37086`) complete locally. Milestone 2 (Camera Barcode Scanning) Stages 1–3 are implemented and verified locally (`53/53` unit tests, ESLint, TypeScript, `next build`, and `/scan` bundle-isolation checks passing; real-device camera/browser verification outstanding), pending local commit. `M3`–`M4` have **not** started; `M5` is deferred.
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
**Status:** 🟡 Stages 1–3 implemented & verified (pending local commit; real-device camera verification outstanding)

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

## Milestone 3 — Scoring Engine v1
**Goal:** Every product receives a transparent, versioned nutrition score.
**Estimated duration:** Week 8–10
**Status:** ⏳ Not started — depends on M1-Backend
**Blocker:** Scoring algorithm formula not yet designed. Developer approval required before implementation.

**Completion criteria:** Products display a grade and confidence score. The methodology is documented publicly. Products with insufficient data display an honest "unscoreable" state.

### Pre-implementation requirement
- [ ] Developer defines and approves scoring algorithm formula (nutrient weights, grade thresholds, minimum data requirements)

### Backend tasks
- [ ] Scoring engine v1 (`services/scoring/v1.py`): pure function, no side effects
- [ ] Scoring registry (`services/scoring/registry.py`)
- [ ] `scoring_results` table populated on every product fetch
- [ ] Re-scoring logic: when engine version changes, existing products get new score row (never overwritten)
- [ ] Unit tests: scoring engine with parametrised test cases including edge cases (all fields missing, some fields missing)

### Frontend tasks
- [ ] `NutritionScore` component: grade badge + confidence indicator + "how scored" link
- [ ] "How is this scored?" explainer page (`/about/scoring`)
- [ ] Unscoreable state: distinct UI when `scoreable = false`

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
