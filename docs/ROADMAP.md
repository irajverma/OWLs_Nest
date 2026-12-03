# ROADMAP.md — OWL's Nest

> **Status:** Architecture approved. Milestone 0 implementation is complete (final sign-off pending). Milestones 1–4 are planned; Milestone 5 is deferred.
> Update task checkboxes and status as work is completed. Never mark tasks complete prematurely.

Estimated pace: solo developer, ~10–15 hours/week.

---

## Milestone 0 — Foundation
**Goal:** Working development environment. No user-facing features.
**Estimated duration:** Week 1–2
**Status:** 🟡 Implementation complete (final sign-off pending)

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

## Milestone 1 — Product Lookup Core
**Goal:** Enter a barcode manually → see a product page with nutrition data.
**Estimated duration:** Week 3–5
**Status:** ⏳ Not started — depends on M0

**Completion criteria:** Manual barcode entry resolves to a product page showing nutrition facts, ingredients, allergens, and clear missing-data indicators. Product is cached in DB on second lookup.

### Backend tasks
- [ ] Open Food Facts httpx client (`client.py`): async, retry, User-Agent, timeout
- [ ] OFF response mapper (`mapper.py`): raw JSON → `OFFProductRaw` Pydantic model
- [ ] Normalisation service: `OFFProductRaw` → `ProductData`
- [ ] Nutrition processor: per-100g extraction, unit conversion, missing-field detection
- [ ] Allergen processor: tag extraction and standardisation
- [ ] Scoring engine stub (returns `scoreable=False` until M3)
- [ ] `product_lookup.py` orchestration: cache check → OFF → normalise → score → persist
- [ ] DB persistence: products, nutrition_facts, ingredients, allergens, provenance_log
- [ ] `GET /api/v1/products/{barcode}` endpoint
- [ ] Error responses: 404, 503, 422 with structured error schema
- [ ] Barcode format validation (regex)
- [ ] Unit tests: normalisation, nutrition processor, allergen processor (with fixture JSON)

### Frontend tasks
- [ ] Manual barcode entry form (validation: 8–14 digits)
- [ ] `lib/types.ts`: `Product`, `NutritionFacts`, `Score`, `Allergen` TypeScript types
- [ ] `lib/api.ts`: typed fetch to `GET /api/v1/products/{barcode}`
- [ ] `useProduct` hook
- [ ] Product detail page (SSR): name, brand, image, nutrition table
- [ ] `MissingDataWarning` component: surfaced when fields are absent
- [ ] `IngredientList` component
- [ ] `AllergenBadges` component (status badges: contains / may contain)
- [ ] `NutritionScore` component (placeholder pending M3)
- [ ] Error states: product not found, service unavailable

### Dependencies to learn
- Pydantic v2 validators (~2–3 hrs)
- FastAPI async endpoints and dependency injection (~2–3 hrs)
- httpx async client (~1 hr)
- PostgreSQL JSONB queries (~2 hrs)

---

## Milestone 2 — Camera Barcode Scanning
**Goal:** Scan real product barcodes with the device camera.
**Estimated duration:** Week 6–7
**Status:** ⏳ Not started — depends on M1

**Completion criteria:** Point a phone camera at a food product's barcode and reach the product page automatically.

### Frontend tasks
- [ ] `useBarcodeDetector` hook: BarcodeDetector API primary, `@zxing/browser` JS fallback
- [ ] Scanner page (`/scan`): camera feed + live barcode overlay
- [ ] On successful decode: navigate to `/product/[barcode]`
- [ ] Camera permission denied: graceful fallback to manual entry
- [ ] Mobile-responsive layout across all pages
- [ ] `@zxing/browser` package added

### Dependencies to learn
- BarcodeDetector API + MediaStream API (~2–3 hrs)
- `@zxing/browser` integration (~1–2 hrs)

---

## Milestone 3 — Scoring Engine v1
**Goal:** Every product receives a transparent, versioned nutrition score.
**Estimated duration:** Week 8–10
**Status:** ⏳ Not started — depends on M1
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
- [ ] Stale-while-revalidate: products older than 30 days re-fetched in background

### Frontend tasks
- [ ] Allergen badges refined: `contains` / `may_contain` / `free_from` with legal disclaimer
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
