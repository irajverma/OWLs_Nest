# ARCHITECTURE.md — OWL's Nest

> **Status:** M0 Complete (commit `0196d36`); M1-Backend architecture approved (2026-12-05, `D-M1-01`–`D-M1-05`).
> **Implementation note:** M0 foundation is implemented (`backend/`, `frontend/`, `docker-compose.yml`). M1-Backend implementation has **not** started yet (Alembic initialised with zero migrations). M1+ modules and schema tables describe the approved target design.

For the full evaluation with alternatives considered and reasoning for each decision, see [`DECISIONS.md`](DECISIONS.md) and the planning archive (`AI_CONTEXT.md`).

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
| Product data | Open Food Facts | API v3 (`/api/v3/product/{code}`) | Cached in PostgreSQL (M1-Backend approved, D-M1-01) |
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
│           Docker Container (Host TBD — D-010)              │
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
│  PostgreSQL (local: Docker │  │   Open Food Facts API v3  │
│  Compose / prod: Supabase) │  │   world.openfoodfacts.org  │
│  products                 │  └───────────────────────────┘
│  product_nutrition        │
│  product_ingredients      │
│  product_allergens        │
│  product_source_records   │
│  data_provenance_log      │
│  scoring_results (M3)     │
└───────────────────────────┘
```

### 3.2 Request Lifecycle (M1-Backend Target)

1. Client calls `GET /api/v1/products/{barcode}`.
2. Backend validates strict GS1 lengths `{8, 12, 13, 14}` (8-digit treated as `EAN-8`; UPC-E unsupported in M1) and Mod-10 check digit; rejects invalid inputs with `422 INVALID_BARCODE`.
3. Backend computes canonical `gtin14` (internal DB identity only) and queries `products` + `product_source_records`.
   - **Cache hit (`source_status = 'active'`, `now < expires_at`):** Return cached product immediately (0 OFF calls).
   - **Cache hit (stale `now >= expires_at` or `source_status` invalidated):** Acquire process-local `asyncio.Lock` (bounded registry) and execute atomic PostgreSQL `UPDATE ... RETURNING` to claim the refresh slot (`45s` `'in_progress'` lease with `refresh_claim_id` UUID fencing token; `15-minute` failure cooldown). If claim fails, serve stale fallback (`200` + `freshness_warning: true`) for `'active'` stale records or `404` for `'invalidated_*'`.
   - **Cache miss or claim won:** Call `GET /api/v3/product/{lookup_barcode}` using unpadded `submitted_barcode` (on miss) or `source_product_id` (on refresh) — never blindly sending zero-padded `gtin14`.
4. Validate OFF v3 envelope (`status` in `success` / `success_with_warnings` / `success_with_errors` / `failure`, `result`, `product`, `errors`, `warnings`), enforce hardened redirect checks (`follow_redirects=False`, max 2 hops), and match `to_gtin14(product.code) == expected_gtin14`.
5. Normalize product, nutrition (`source_name`, `value_origin`, `data_state`, conflict preservation, non-overwrite derivation guards), ingredients, and allergens (`D-016`), replacing child rows atomically in one transaction (`ON CONFLICT (gtin14)`).
   - **Transient error (`timeout`, `429`, `5xx`, corrupt response, untrusted redirect):** If stale `'active'` cache exists, fall back (`200` + `freshness_warning: true`); else `503` / `502`.
   - **Definitive `404` or confirmed `non_food`:** Invalidate any prior cached record (`source_status = 'invalidated_not_found'` / `'invalidated_non_food'`) and return `404`; never silently serve stale data.
6. Log every lookup/fetch attempt (preserving exact `submitted_barcode`) in `data_provenance_log` and return `ProductResponse`.

> **Offline support:** The database cache is a performance and availability optimisation, not an offline capability. Serving data without any network connection requires client-side storage (PWA, service worker) and is deferred to post-MVP (Milestone 5).
> **M1 boundaries:** Nutrition scoring, product health ratings, AI evaluation, recommendations, and camera scanning remain outside M1.

---

## 4. Backend Module Structure (M1-Backend Planned)

| Module | Responsibility |
|---|---|
| `api/v1/products.py` | FastAPI route handler (`GET /api/v1/products/{barcode}`) |
| `services/barcode.py` | Strict `{8,12,13,14}` GS1 validation, `EAN-8` handling, internal `gtin14` key |
| `services/product_lookup.py` | Cache-first pipeline, bounded `asyncio.Lock`, atomic `45s`/`15m` fenced cooldown, provenance |
| `services/normalisation.py` | Orchestrates domain processors from `OFFProductRaw` → internal product models |
| `services/nutrition_processor.py` | Origin (`declared`/`inferred`/`derived`/`none`), states, conflict preservation, guarded conversions |
| `services/ingredient_processor.py` | Preserves raw ingredient text per language, optional OFF parse, `parse_status` |
| `services/allergen_processor.py` | Maps `allergens_tags`, `traces_tags`, `allergens_from_ingredients`, `free_from`, `unknown` (`D-016`) |
| `services/scoring/` *(M3)* | Deferred to Milestone 3 — not implemented in M1 |
| `integrations/open_food_facts/client.py` | `httpx.AsyncClient`, `follow_redirects=False` (2-hop validator), `10s` timeout, `2 MB` cap |
| `integrations/open_food_facts/schemas.py` | Isolated OFF API v3 Pydantic boundary models (`OFFApiV3Response`, `OFFProductRaw`) |
| `integrations/open_food_facts/mapper.py` | Envelope inspection, `to_gtin14(product.code)` check, warning extraction |
| `integrations/open_food_facts/exceptions.py` | Explicit upstream/not-found/non-food/malformed exceptions |
| `models/` | SQLAlchemy 2.1 ORM models (6 M1 tables) |
| `schemas/` | Public Pydantic v2 contracts (`ProductResponse`, `ErrorResponse`), decoupled from OFF |
| `db/session.py` | Async engine + session factory (implemented in M0) |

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

## 6. Backend Folder Structure (M0 Implemented + M1-Backend Planned)

```
backend/
├── app/
│   ├── main.py                           ← Implemented (M0)
│   ├── config.py                         ← Implemented (M0)
│   ├── dependencies.py                   ← Implemented (M0)
│   ├── api/v1/
│   │   ├── router.py                     ← Implemented (M0)
│   │   └── products.py                   ← Planned (M1-Backend)
│   ├── services/                         ← Planned (M1-Backend, except scoring/)
│   │   ├── barcode.py
│   │   ├── product_lookup.py
│   │   ├── normalisation.py
│   │   ├── nutrition_processor.py
│   │   ├── ingredient_processor.py
│   │   ├── allergen_processor.py
│   │   └── scoring/                      ← Deferred to M3
│   ├── models/                           ← Planned (M1-Backend)
│   ├── schemas/                          ← Planned (M1-Backend)
│   ├── integrations/open_food_facts/     ← Planned (M1-Backend)
│   └── db/                               ← Implemented (M0)
├── alembic/                              ← Initialised in M0; 0 migrations yet
├── tests/                                ← M0 tests passing (12/12)
├── Dockerfile                            ← Implemented (M0)
├── docker-compose.yml                    ← Implemented (M0, at repo root)
├── pyproject.toml                        ← Implemented (M0)
└── alembic.ini                           ← Implemented (M0)
```

---

## 7. PostgreSQL Schema (M1-Backend Approved Design + M3 Scoring)

Six tables are created in M1-Backend (`0001_m1_product_foundation`). `scoring_results` remains deferred until Milestone 3 (`D-017`). Missing nutrition values are stored as `NULL`, never `0`.

| Table | Milestone | Purpose |
|---|---|---|
| `products` | M1-Backend | Canonical `gtin14` (`UNIQUE`), normalized `barcode`, `barcode_format`, product identity, `source_completeness_score` + `source_completeness_origin` |
| `product_nutrition` | M1-Backend | Normalized `(product_id, nutrient_key, basis)` rows (`100g`/`100ml`/`serving`), `value_numeric`, `unit`, `data_state`, `value_origin`, `source_name`, `raw_value_text`, `notes` |
| `product_ingredients` | M1-Backend | Raw ingredient text + optional parsed list per `(product_id, language)` with `parse_status` |
| `product_allergens` | M1-Backend | Standardised allergen tags (`contains`, `may_contain`, `free_from`, `unknown`) and `source` (`declared`, `inferred`, `off_tag`) |
| `product_source_records` | M1-Backend | Current source snapshot (`raw_payload`), `source_product_id`, `source_status` (`active` / `invalidated_*`), `source_warnings`, `expires_at` (30d), `last_refresh_attempt_at`, `last_refresh_status`, `refresh_claim_id` |
| `data_provenance_log` | M1-Backend | Immutable append-only audit log preserving exact `submitted_barcode`, `gtin14`, `outcome`, HTTP status, latency |
| `scoring_results` | M3 *(Deferred)* | Versioned scores: `engine_version`, `input_hash`, `score`, `grade`, `confidence`, `scoreable` |

Key schema constraints:
- `products.gtin14` (`CHAR(14) UNIQUE`) is canonical internal identity; `source_completeness_score` represents OFF's completeness checklist only — never OWL's confidence or correctness.
- `product_nutrition.basis` `CHECK IN ('100g', '100ml', 'serving')`.
- `product_nutrition.value_origin` `CHECK IN ('declared', 'inferred', 'derived', 'none')` — unverified OFF values default to `'inferred'` unless explicit label-declaration evidence exists; `value_origin = 'none'` is constrained to `value_numeric IS NULL`.
- `product_nutrition.data_state` `CHECK IN ('known', 'unknown', 'not_declared', 'not_applicable', 'invalid', 'conflicting')` — `conflicting` preserves parsed `value_numeric` + `value_origin` (while the API sets `value: null` and exposes `reported_value`); missing/unverified `no_nutrition_data` defaults to `unknown`; `not_applicable` emission is deferred in M1.
- `product_allergens.status` `CHECK IN ('contains', 'may_contain', 'free_from', 'unknown')` — missing allergen info emits `unknown` (`allergen_tag = '__all__'`); `free_from` requires explicit supporting declaration.
- `product_source_records.refresh_claim_id` fences outlived `45s` `'in_progress'` leases; `source_status` invalidates withdrawn/non-food products on definitive `404`/`non_food`.
- `scoring_results` (M3) has `UNIQUE (product_id, engine_version, input_hash)`.

**Migration phasing (`D-017` refined by `D-M1-02`):** Alembic was initialised in M0 with zero migrations. M1-Backend adds the reviewed initial migration (`0001_m1_product_foundation`) covering all 6 M1 tables; `scoring_results` is added in Milestone 3.

---

## 8. Open Food Facts Integration (API v3 Approved)

**Endpoint:** `GET https://world.openfoodfacts.org/api/v3/product/{lookup_barcode}?fields=...`
Uses unpadded `submitted_barcode` on cache miss or `source_product_id` on stale refresh (never blindly sending zero-padded `gtin14`).

**Allowed `fields` projection:**
```
code,product_type,product_name,brands,generic_name,quantity,
serving_size,serving_quantity,serving_quantity_unit,nutrition_data_per,
nutriments,ingredients_text,ingredients,lang,languages_tags,countries_tags,
allergens_tags,traces_tags,allergens_from_ingredients,allergens_from_user,
tags_sources,image_url,image_front_url,image_thumb_url,
completeness,states_tags,data_quality_errors_tags,data_quality_warnings_tags,
last_modified_t,schema_version
```

**Key handling rules:**
- `follow_redirects=False`: inspect every redirect hop (max 2 hops) for `https`, no credentials, port `443`, exact/bounded host allow-list, `/api/v3` product path, and non-private destination (async `loop.getaddrinfo` if DNS IP check used). Confirmed non-food sister hosts (`openbeautyfacts`, `openpetfoodfacts`, `openproductsfacts`) → `non_food` (`404`); unexpected hosts → `OFFUpstreamError` (`503`).
- Inspect v3 `status` (`success`, `success_with_warnings`, `success_with_errors`, `failure`), `result`, `errors`, `warnings`, and `product`. Accept usable food `product` payloads even when non-fatal warnings/errors exist; verify `to_gtin14(product.code) == expected_gtin14`.
- Rate limits (official OFF Product-Opener docs): **15 req/min per IP** for product reads (`10 req/min` search). Single-process `asyncio.Lock` (bounded) + atomic PostgreSQL `45s` lease / `15-min` cooldown protect upstream quota.
- Request bounds: `User-Agent: OWLsNest/0.1.0 (https://github.com/irajverma/OWLs_Nest)`, `10s` total timeout (`3s` connect / `8s` read), `2 MB` body cap, max 1 retry on timeout/`502`/`503`/`504` only (never retry `400`/`404`/`429`).
- Cache staleness: `30-day` TTL. Stale fallback (`200` + `freshness_warning: true`) only on transient errors; definitive `404` / `non_food` invalidates cached records (`404`).

**OFF Licensing (Technical Guidance — Not Legal Advice):** Database structure is **ODbL**, contents are **DbCL**, and product images are **CC-BY-SA** (potentially depicting third-party trademarks/copyrighted packaging). Attribution is mandatory in UI/API; adapted/derivative databases may carry ODbL share-alike obligations. Passing through image URLs without downloading binaries does not eliminate image-licensing obligations.

---

## 9. Security Requirements

| Concern | Required mitigation |
|---|---|
| Barcode injection | Strict `{8,12,13,14}` digits + GS1 check-digit validation (`422`); parameterized SQLAlchemy queries only |
| Redirect / SSRF safety | `follow_redirects=False`, max 2 hops, HTTPS + port `443` + no credentials + exact/bounded OFF allow-list + API path regex + no private IPs |
| Secrets | Never commit `.env`; environment-configured secrets only |
| CORS | Restrict to configured frontend origins (production domain at deploy time, no wildcard) |
| Input validation | Pydantic v2 validates all inputs and isolates external OFF payloads from public schemas |
| Rate limiting | Add `slowapi` middleware before public launch (M4) |
| Allergen & data liability | Mandatory legal disclaimer in UI/API; surface `unknown` allergen status and `conflicting` nutrition explicitly |

---

## 10. Decisions Reference

For the full record of decisions, alternatives considered, and rationale, see [`DECISIONS.md`](DECISIONS.md).
