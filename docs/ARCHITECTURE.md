# ARCHITECTURE.md — OWL's Nest

> **Status:** Approved (as of 2026-11-26; aligned to M0 implementation on 2026-12-03).
> Milestone 0 foundation is implemented (`backend/`, `frontend/`, `docker-compose.yml`). Milestone 1+ modules and schema tables remain **planned** until their respective milestones are approved.

For the full evaluation with alternatives considered and reasoning for each decision, see the source planning document:
`AI_CONTEXT.md` → planning session of 2026-11-26 → `owls-nest-architecture.md` (Antigravity artifact).

---

## 1. Architecture Style

**Modular monolith** — single deployable backend service with clearly separated internal modules.

Microservices are explicitly rejected for the first release. The scoring engine is an internal module within the backend, not a separate service.

---

## 2. Technology Stack

| Layer | Technology | Version | Notes |
|---|---|---|---|
| Frontend framework | Next.js + React | 16.4.6 / 19.3.0 (App Router) | TypeScript strict mode (approved M0 revision) |
| UI components | shadcn/ui + Radix | Latest | Tailwind CSS v4 |
| Barcode scanning | BarcodeDetector API | Native | `@zxing/browser` JS fallback (M2 planned) |
| Backend framework | FastAPI | 0.165.0 (`>=0.115.0`) | Python 3.12 |
| Data validation | Pydantic | v2 (`2.14.4`) | Strict types |
| ORM | SQLAlchemy | 2.1.9 async | Constrained to `>=2.1.0,<2.2.0` (approved M0 revision) |
| Migrations | Alembic | 1.20.1 | Initialised with async template; zero migrations in M0 |
| Database (local dev) | PostgreSQL | 16, via Docker Compose | Verified locally (`owls_nest_db`) |
| Database (production) | PostgreSQL | 16, via Supabase | Provisioned at deployment time — not during M0/M1 |
| Product data | Open Food Facts | API v2 | Cached in DB (M1 planned) |
| HTTP client (backend) | httpx | 0.28+ | Async |
| Frontend deployment | Vercel | Hobby tier | Deferred until a deployment milestone is defined |
| Backend deployment | TBD | TBD | Docker-based; provider compared at deployment time (D-010) |
| Containers | Docker + Docker Compose | Latest | Local dev environment |
| Python linting | Ruff | 0.17+ | Active in M0 & CI |
| TS linting | ESLint | 9 | Active in M0 & CI |
| Backend testing | pytest + httpx | 9.2+ / 0.28+ | Active in M0 & CI (`12/12` passing) |
| Frontend testing | `node:test` + `tsc` | Node built-in | Compiled via `frontend/scripts/run-tests.mjs` (`7/7` passing in M0) |

**Technologies explicitly excluded:**

| Rejected | Reason |
|---|---|
| Redis / caching layer | Unnecessary for MVP; DB query cache is sufficient |
| Vector database / FAISS | No RAG requirement exists yet |
| LangChain | No LLM integration in first release |
| GraphQL | REST is simpler and sufficient |
| Message queue (Celery, RQ) | No async background jobs in first release |
| Microservices | Single deployable monolith is correct at this scale |
| Supabase JS SDK (backend) | Connect via SQLAlchemy direct connection string only |

---

## 3. System Architecture

### 3.1 High-Level Components

```
┌──────────────────────────────────────────────────────────┐
│                   Client (Browser)                        │
│  Next.js App (React + TypeScript)  │  Camera / Barcode   │
└─────────────────────┬────────────────────────────────────┘
                      │ HTTPS
┌─────────────────────▼────────────────────────────────────┐
│                 Vercel Edge (CDN)                         │
│            Next.js Server (SSR / API Routes)              │
└─────────────────────┬────────────────────────────────────┘
                      │ HTTPS REST
┌─────────────────────▼────────────────────────────────────┐
│              Render — Docker Container                     │
│                   FastAPI REST API                         │
│  ┌────────────┐ ┌────────────┐ ┌────────────────────┐    │
│  │  Product   │ │Normalisa-  │ │  Scoring Engine     │    │
│  │  Lookup    │ │tion        │ │  (versioned)        │    │
│  │  Service   │ │Service     │ │                     │    │
│  └────────────┘ └────────────┘ └────────────────────┘    │
│  ┌────────────┐ ┌────────────┐                            │
│  │ Nutrition  │ │ Allergen   │                            │
│  │ Processor  │ │ Processor  │                            │
│  └────────────┘ └────────────┘                            │
└───────────────┬──────────────────────────┬───────────────┘
                │                          │ HTTPS
┌───────────────▼───────────┐  ┌───────────▼───────────────┐
│  PostgreSQL (local: Docker │  │   Open Food Facts API v2  │
│  Compose / prod: Supabase) │  │   world.openfoodfacts.org  │
│  products                 │  │   world.openfoodfacts.org  │
│  nutrition_facts          │  └───────────────────────────┘
│  ingredients              │
│  allergens                │
│  scoring_results          │
│  data_provenance_log      │
└───────────────────────────┘
```

### 3.2 Request Lifecycle

1. User scans or enters a barcode in the browser.
2. Frontend sends `GET /api/v1/products/{barcode}` to FastAPI.
3. FastAPI checks the database for a cached product.
   - **Cache hit (fresh):** Return product + score immediately.
   - **Cache hit (stale > 30 days):** Attempt a synchronous refresh from OFF. If OFF responds within the timeout, return fresh data and update the cache. If OFF is unavailable or times out, return the stale cached data with an explicit `freshness_warning: true` flag in the response so the client can display a staleness notice. No background jobs in the initial release.
   - **Cache miss:** Call Open Food Facts API.

> **Offline support:** The database cache is a performance and availability optimisation, not an offline capability. Serving data without any network connection requires client-side storage (PWA, service worker) and is deferred to post-MVP (Milestone 5).
4. If calling OFF: map raw JSON → normalise → process nutrition → process allergens → score.
5. Persist all results to database. Log provenance.
6. Return `ProductResponse` JSON to frontend.
7. Frontend renders product detail page (SSR).

---

## 4. Backend Module Structure

| Module | Responsibility |
|---|---|
| `api/v1/products.py` | FastAPI route handlers |
| `services/product_lookup.py` | Orchestrates the full barcode lookup pipeline |
| `services/normalisation.py` | Maps raw OFF JSON → typed internal `ProductData` model |
| `services/nutrition_processor.py` | Per-100g normalisation, unit conversion, missing-field detection |
| `services/allergen_processor.py` | Allergen extraction and standardisation |
| `services/scoring/engine.py` | Entry point: accepts `NutritionProfile`, returns `ScoringResult` |
| `services/scoring/v1.py` | Algorithm v1 — pure function, no side effects |
| `services/scoring/registry.py` | Maps version string → scoring function |
| `integrations/open_food_facts/client.py` | httpx async client, retry, User-Agent |
| `integrations/open_food_facts/mapper.py` | Raw OFF JSON → `OFFProductRaw` Pydantic model |
| `models/` | SQLAlchemy ORM models |
| `schemas/` | Pydantic request/response schemas |
| `db/session.py` | Async engine + session factory |

---

## 5. Frontend Folder Structure (Planned)

```
frontend/
├── app/
│   ├── layout.tsx
│   ├── page.tsx                          ← Home / scanner landing
│   ├── product/[barcode]/page.tsx        ← Product detail (SSR)
│   ├── scan/page.tsx                     ← Camera scanner (client)
│   └── not-found.tsx
├── components/
│   ├── ui/                               ← shadcn/ui components
│   ├── scanner/
│   │   ├── BarcodeScanner.tsx
│   │   ├── ManualEntry.tsx
│   │   └── useBarcodeDetector.ts
│   ├── product/
│   │   ├── ProductCard.tsx
│   │   ├── NutritionTable.tsx
│   │   ├── NutritionScore.tsx
│   │   ├── IngredientList.tsx
│   │   ├── AllergenBadges.tsx
│   │   └── MissingDataWarning.tsx
│   └── layout/
│       ├── Header.tsx
│       └── Footer.tsx
├── lib/
│   ├── api.ts
│   ├── types.ts
│   └── utils.ts
├── hooks/
│   └── useProduct.ts
└── [config files]
```

---

## 6. Backend Folder Structure (Planned)

```
backend/
├── app/
│   ├── main.py
│   ├── config.py
│   ├── dependencies.py
│   ├── api/v1/
│   │   ├── router.py
│   │   └── products.py
│   ├── services/
│   │   ├── product_lookup.py
│   │   ├── normalisation.py
│   │   ├── nutrition_processor.py
│   │   ├── allergen_processor.py
│   │   └── scoring/
│   │       ├── engine.py
│   │       ├── v1.py
│   │       └── registry.py
│   ├── models/
│   ├── schemas/
│   ├── integrations/open_food_facts/
│   └── db/
├── alembic/
├── tests/
├── Dockerfile
├── docker-compose.yml
├── pyproject.toml
└── alembic.ini
```

---

## 7. PostgreSQL Schema (Planned)

Six tables. All nutrition values stored per 100g/100ml. Missing fields stored as `NULL`, never `0`.

| Table | Purpose |
|---|---|
| `products` | Core product identity (barcode, name, brand, image, countries) |
| `nutrition_facts` | Macronutrients + micronutrients per 100g/100ml; `missing_fields[]` array |
| `ingredients` | Raw ingredient text + OFF parsed ingredient tree (per language) |
| `allergens` | Standardised allergen tags with four statuses: `contains`, `may_contain`, `free_from`, `unknown`. Missing OFF allergen data is stored as `unknown` — never assumed to be `free_from`. |
| `scoring_results` | Versioned scores: `engine_version`, `score`, `grade`, `confidence`, `scoreable` |
| `data_provenance_log` | Immutable audit trail for every lookup event |

Key schema constraints:
- `nutrition_facts.per_unit` CHECK IN ('100g', '100ml')
- `allergens.status` CHECK IN ('contains', 'may_contain', 'free_from', 'unknown') — `unknown` is mandatory when allergen presence cannot be determined from the available data. Missing allergen information is **never** interpreted as allergen-free.
- `allergens.source` CHECK IN ('declared', 'inferred', 'off_tag') — always records how the allergen data was obtained so consumers can evaluate its reliability.
- `scoring_results` has UNIQUE (product_id, engine_version, input_hash) — `input_hash` is a SHA-256 of the normalised `NutritionProfile` input (hex string). A new result row is created when either the algorithm version **or** the nutrition input data changes. Old rows are never deleted — the full history is preserved.
- `scoring_results.scoreable` = FALSE when data is insufficient to score; `score` and `grade` are NULL

**Migration phasing:** Not all tables are created in Milestone 0. The initial Alembic migration covers only the tables needed for Milestone 1: `products`, `nutrition_facts`, `ingredients`, `data_provenance_log`. The `allergens` and `scoring_results` tables are added through subsequent reviewed Alembic migrations when those features are implemented (M1 for allergens, M3 for scoring).

Full SQL DDL was generated during architecture planning (2026-11-26). When migrations are created, verify the Alembic output matches the intended schema.

---

## 8. Open Food Facts Integration

**Endpoint:** `GET https://world.openfoodfacts.org/api/v2/product/{barcode}?fields=...`

**Always request only needed fields** — reduces payload.

**Required field list:**
```
product_name,brands,generic_name,image_url,image_thumb_url,
quantity,serving_size,nutriments,ingredients_text,
allergens_tags,traces_tags,countries_tags,languages_tags,
ecoscore_grade,nutriscore_grade,nova_group,
last_modified_t,product_type,states_tags
```

**Key handling rules:**
- `status = 0` → 404
- `nutriments` absent → all nutrition fields NULL; do not score
- Nutriment value absent/null → store NULL; add to `missing_fields[]`
- Nutriment value = 0 → accept as 0 only if `_100g` suffix confirms it
- Always set `User-Agent: OWLsNest/1.0 (https://github.com/irajverma/OWLs_Nest)`
- Timeout: 10 seconds. Retry once on 5xx only.
- Cache staleness threshold: 30 days. On a stale cache hit, attempt a synchronous refresh; fall back to stale data with `freshness_warning: true` if OFF is unavailable. No background refresh jobs in the initial release.

**OFF Licence:** ODbL 1.0 — attribution mandatory in UI. Data must not be resold.

---

## 9. Security Requirements

| Concern | Required mitigation |
|---|---|
| Barcode injection | Validate barcode: digits only, 8–14 chars, regex |
| Secrets | Never commit `.env`. Use Render environment variables. |
| CORS | Restrict to Vercel production domain. No wildcard. |
| Input validation | Pydantic validates all inputs. Reject unknown fields. |
| Rate limiting | Add slowapi middleware before public launch (M4) |
| Allergen liability | High | Mandatory legal disclaimer in UI. Allergen status of `unknown` must be surfaced to users — never silently omitted or treated as safe. |

---

## 10. Decisions Reference

For the full record of decisions, alternatives considered, and rationale, see [`DECISIONS.md`](DECISIONS.md).
