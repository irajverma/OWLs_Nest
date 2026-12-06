# DECISIONS.md — OWL's Nest

> This file records important technical and product decisions for OWL's Nest.
> When a decision changes, record the new decision and reason **below** the original entry — do not silently rewrite history.
> Format: each decision has a unique ID (D-001, D-002, ...) and a status.

**Statuses:** `Proposed` | `Approved` | `Superseded` | `Rejected` | `TBD`

---

## D-001 — Architecture Style: Modular Monolith

| Field | Value |
|---|---|
| **Status** | Proposed |
| **Date proposed** | 2026-11-26 |
| **Date approved** | Pending |
| **Decision** | Use a modular monolith: single deployable FastAPI backend with clearly separated internal service modules. |
| **Alternatives considered** | Microservices (separate scoring service, separate ingestion service) |
| **Reasoning** | Microservices add operational overhead that is unjustifiable for a solo developer at MVP scale. The internal module separation preserves the ability to extract services later without requiring it now. |

---

## D-002 — Frontend Framework: Next.js 16 (App Router) + React 19

| Field | Value |
|---|---|
| **Status** | Approved |
| **Date proposed** | 2026-11-26 |
| **Date revised / approved** | 2026-11-26 |
| **Decision** | Next.js 16 (exact version `16.4.6`) with React 19 (exact version `19.3.0`), App Router, and TypeScript strict mode. |
| **Original proposal** | Next.js 15 |
| **Alternatives considered** | Next.js 15 LTS, Remix, SvelteKit, plain React + Vite |
| **Reasoning for revision** | Scaffolding via the official Next.js CLI installed Next.js 16.4.6 and React 19.3.0. Turbopack is default, Tailwind CSS v4 and shadcn/ui integrated without build or bundle issues, and production compilation succeeded (`next build`). Retaining 16.4.6 avoids an immediate downgrade churn while benefiting from current Next.js performance and Turbopack speed. Stricter React 19 compiler rules (such as pure effects without synchronous `setState`) were accounted for in `app/page.tsx`. |

---

## D-003 — UI Library: shadcn/ui + Tailwind CSS

| Field | Value |
|---|---|
| **Status** | Proposed |
| **Date proposed** | 2026-11-26 |
| **Date approved** | Pending |
| **Decision** | Tailwind CSS v4 + shadcn/ui (components owned by the project, not a runtime dependency). |
| **Alternatives considered** | MUI, Chakra UI, Mantine |
| **Reasoning** | shadcn/ui gives production-quality, accessible components that belong to the codebase. Tailwind is the fastest UI stack for a solo developer. Full customisation without fighting an opinionated component library. |

---

## D-004 — Backend Framework: Python + FastAPI

| Field | Value |
|---|---|
| **Status** | Proposed |
| **Date proposed** | 2026-11-26 |
| **Date approved** | Pending |
| **Decision** | Python 3.12+ with FastAPI 0.115+ and Pydantic v2. |
| **Alternatives considered** | Node.js + Hono/Express, Go + Gin |
| **Reasoning** | Developer has existing Python + FastAPI experience. Automatic OpenAPI docs accelerate solo development. Async-first suits I/O-heavy workload. Python is consistent with future ML/scoring work. Node.js would split language context. Go would increase learning curve without meaningful benefit at this scale. |

---

## D-005 — Database: PostgreSQL via Supabase

| Field | Value |
|---|---|
| **Status** | Proposed |
| **Date proposed** | 2026-11-26 |
| **Date approved** | Pending |
| **Decision** | PostgreSQL 16 hosted on Supabase free tier (dev/early prod). Connect via SQLAlchemy direct connection string — do not use the Supabase JS SDK in the backend. |
| **Alternatives considered** | PlanetScale (MySQL), Neon (serverless Postgres), Railway Postgres, MongoDB |
| **Reasoning** | Nutrition data is relational. JSONB support is needed for raw OFF payload storage. Supabase provides a free managed Postgres with a useful dashboard. SQLAlchemy abstraction means migration to any other Postgres host requires zero code changes. MongoDB rejected: relational integrity matters for nutrition data. |

---

## D-006 — ORM and Migrations: SQLAlchemy 2.1 Async + Alembic

| Field | Value |
|---|---|
| **Status** | Approved |
| **Date proposed** | 2026-11-26 |
| **Date revised / approved** | 2026-11-26 |
| **Decision** | SQLAlchemy 2.1 async constrained deliberately to `>=2.1.0,<2.2.0` (currently running `2.1.9`) + Alembic for migrations. |
| **Original proposal** | SQLAlchemy 2.0 async |
| **Alternatives considered** | SQLAlchemy 2.0.x (pinned to `<2.1.0`), Tortoise ORM, Piccolo, raw asyncpg |
| **Reasoning for revision** | Dependency resolution during backend setup installed SQLAlchemy 2.1.9. Rather than leaving an uncontrolled version range (`>=2.0.36`) or rolling back, SQLAlchemy 2.1 is retained and bounded to the 2.1 minor series (`>=2.1.0,<2.2.0`). SQLAlchemy 2.1 fully preserves the 2.0 async paradigms (`create_async_engine`, `AsyncSession`, `async_sessionmaker`, `DeclarativeBase`) and runs cleanly with all 12 backend unit tests. Bounding to `<2.2.0` prevents unexpected future major or minor drift. |

---

## D-007 — Barcode Scanning: BarcodeDetector API + @zxing/browser Fallback

| Field | Value |
|---|---|
| **Status** | Proposed |
| **Date proposed** | 2026-11-26 |
| **Date approved** | Pending |
| **Decision** | Use the native BarcodeDetector Web API as primary (zero bundle cost, hardware-accelerated). Use `@zxing/browser` as a JavaScript fallback for Firefox and older iOS Safari. |
| **Alternatives considered** | QuaggaJS (rejected — abandoned), `zxing-js` only, React Native barcode library |
| **Reasoning** | Native-first maximises performance on Android Chrome and Safari 17+. The JS fallback ensures broad browser support. QuaggaJS is abandoned. React Native is irrelevant — this is a web app. The original proposal mentioned "ZXing" (a Java library) — this was clarified to its JavaScript port. |

---

## D-008 — Product Data Source: Open Food Facts API v2

| Field | Value |
|---|---|
| **Status** | Superseded by D-M1-01 (2026-12-05) |
| **Alternatives considered** | USDA FoodData Central (US only), Edamam (paid), Nutritionix (paid) |
| **Reasoning** | Free, open, global (3M+ products, 200+ countries). No API key required. The only practical free global food database. Missing and inconsistent data is handled as a first-class design constraint, not an afterthought. Attribution required (ODbL 1.0). |

---

## D-009 — Frontend Deployment: Vercel Hobby Tier

| Field | Value |
|---|---|
| **Status** | Proposed |
| **Date proposed** | 2026-11-26 |
| **Date approved** | Pending |
| **Decision** | Vercel Hobby tier for initial deployment. |
| **Alternatives considered** | Cloudflare Pages, Netlify, AWS Amplify |
| **Reasoning** | Zero-config Next.js deployment. Edge CDN. Preview deployments per branch. Free for MVP. Upgrade to Pro or migrate to Cloudflare Pages at monetisation — no code changes required. |

---

## D-010 — Backend Deployment: Provider and Tier TBD

| Field | Value |
|---|---|
| **Status** | Proposed — provider TBD at deployment time |
| **Date proposed** | 2026-11-26 |
| **Date revised** | 2026-11-26 |
| **Date approved** | Pending |
| **Decision** | Use Docker-based hosting on a provider that offers no forced cold-start spin-down. Do **not** commit to a specific provider or paid tier during Milestone 0 foundation setup. Compare current pricing across Render, Railway, and Fly.io immediately before the first backend deployment and select accordingly. |
| **Alternatives considered** | Render (Starter $7/mo), Railway ($5+/mo), Fly.io ($1.94+/mo), AWS Lightsail, DigitalOcean App Platform |
| **Reasoning** | Hosting pricing and feature sets change frequently. Committing to a specific paid tier before deployment introduces unnecessary cost risk. The technical requirement is Docker-compatible hosting with predictable uptime (no forced spin-down in production). The original recommendation of Render Starter was revised because pricing should be evaluated at deployment time, not locked in during planning. |

---

## D-011 — Caching Strategy: PostgreSQL Only, Synchronous Refresh with Fallback

| Field | Value |
|---|---|
| **Status** | Refined by D-M1-04 (2026-12-05) |
| **Date proposed** | 2026-11-26 |
| **Date revised** | 2026-11-26 |
| **Date approved** | Pending |
| **Decision** | No separate caching layer. Product data is cached directly in PostgreSQL with a 30-day staleness threshold. Fresh cache hits are returned immediately. Stale cache hits trigger a synchronous refresh from Open Food Facts. If OFF is unavailable or times out, stale data is returned with an explicit `freshness_warning: true` flag in the response. No background jobs or task queues in the initial release. The database cache is a performance and availability optimisation, not offline support. |
| **Alternatives considered** | Redis, in-memory LRU cache, stale-while-revalidate with background job, serve-stale-always |
| **Reasoning** | The original stale-while-revalidate-with-background-refresh pattern was revised because background jobs require additional infrastructure (task queue, worker process) unjustified for an MVP. The synchronous-refresh-with-fallback approach achieves data freshness goals without added complexity. Serving stale data with a warning is preferable to silently serving outdated information or blocking on a slow external API. |

---

## D-012 — AI and Vector Databases: Excluded from First Release

| Field | Value |
|---|---|
| **Status** | Approved (by constraint) |
| **Date** | 2026-11-26 |
| **Decision** | No LLM integration, no vector database, no FAISS, no LangChain in the first release. |
| **Reasoning** | No real requirement exists in the initial feature set. These would add cost, complexity, and latency without user benefit. The architecture accommodates adding them later (pgvector is available on Supabase). The rule that AI must never invent nutrition facts makes uncontrolled LLM use particularly risky. |

---

## D-013 — Missing Nutrition Data: NULL, Never Zero

| Field | Value |
|---|---|
| **Status** | Approved (non-negotiable) |
| **Date** | 2026-11-26 |
| **Decision** | Missing nutrition values are stored as `NULL` in the database and listed by name in a `missing_fields` array. The scoring engine must reject or flag incomplete profiles. The UI must surface missing data explicitly. |
| **Reasoning** | Treating missing data as zero would falsely represent foods as lower in energy, fat, sugar, etc. This is a data integrity and consumer trust issue. It is not a UX optimisation. |

---

## D-014 — Scoring Immutability: Version + Input Hash

| Field | Value |
|---|---|
| **Status** | Approved (non-negotiable) |
| **Date** | 2026-11-26 |
| **Date revised** | 2026-11-26 |
| **Decision** | Every `scoring_result` row stores the exact `engine_version` string and an `input_hash` (SHA-256 of the normalised `NutritionProfile` input, as a hex string). A new result row is created when **either** the algorithm version changes **or** the nutrition input data changes (i.e. a product's nutrition facts are updated by Open Food Facts). The unique constraint is `(product_id, engine_version, input_hash)`. Old rows are never overwritten or deleted — the full history of scores for every input/algorithm combination is preserved. |
| **Reasoning** | The original constraint `UNIQUE (product_id, engine_version)` was insufficient because product nutrition data can change independently of the scoring algorithm. A product re-fetched from OFF after a data correction would produce a different score under the same engine version, and the original result would be silently overwritten. The `input_hash` field makes every score fully reproducible and auditable: given the same engine version and the same input hash, the score is always the same. |

---

## D-015 — Scoring Algorithm Formula

| Field | Value |
|---|---|
| **Status** | TBD |
| **Date** | Pending developer decision |
| **Decision** | Not yet designed. |
| **Blocking** | Milestone 3 |
| **Notes** | Developer must define: nutrient weights, grade thresholds (A–E or similar), minimum data requirements for scoreability, and whether to adopt an existing framework (Nutri-Score, NOVA) or build proprietary. |

---

## D-016 — Allergen Safety: Strict Status Enforcement

| Field | Value |
|---|---|
| **Status** | Approved (non-negotiable) |
| **Date** | 2026-11-26 |
| **Decision** | Allergen status is a four-value enum: `contains`, `may_contain`, `free_from`, `unknown`. The `unknown` status is mandatory whenever allergen presence cannot be positively determined from the available data. Missing OFF allergen data is stored as `unknown`, never inferred as `free_from`. The `source` field (`declared`, `inferred`, `off_tag`) must always be recorded so consumers of the data can evaluate its reliability. The UI must display `unknown` allergen statuses explicitly and must never present them as safe. |
| **Reasoning** | Presenting missing allergen data as allergen-free creates a direct safety risk for users with food allergies. The only honest representation of an unknown is `unknown`. The legal and ethical liability of an incorrect `free_from` classification is severe. Strict source tracking (`declared` vs `inferred` vs `off_tag`) allows the UI and future features to communicate data reliability accurately. |

---

## D-017 — Database Migrations: Incremental by Milestone

| Field | Value |
|---|---|
| **Status** | Refined by D-M1-02 (2026-12-05) |
| **Date** | 2026-11-26 |
| **Decision** | Alembic migrations are created and reviewed incrementally, one per milestone, covering only the tables needed for that milestone's features. Milestone 0: no application tables (Alembic initialised only). Milestone 1 migration: `products`, `nutrition_facts`, `ingredients`, `data_provenance_log`. Milestone 1 (allergen feature): `allergens`. Milestone 3: `scoring_results`. Each migration file is reviewed before running. |
| **Reasoning** | Creating all six tables in Milestone 0 means writing schema for features that will not be implemented for weeks or months. Incremental migrations reduce the risk of premature schema commitments, make each migration smaller and easier to review, and allow the schema to evolve naturally as implementation details become clear. |

---

## D-018 — Offline Support: Deferred to Post-MVP

| Field | Value |
|---|---|
| **Status** | Approved |
| **Date** | 2026-11-26 |
| **Decision** | Offline support (serving data without a network connection) is deferred to Milestone 5 (post-MVP). The backend database cache is explicitly **not** an offline capability — it is a performance and availability optimisation that still requires a functioning server. True offline support requires client-side storage via a Progressive Web App (service worker caching) and will be implemented only after the MVP is validated. |
| **Reasoning** | The original architecture document implied that database caching made the app "usable offline". This was incorrect. Database caching prevents redundant external API calls and improves response times, but it requires the backend server to be reachable. Claiming offline support without implementing a PWA would create false user expectations. PWA implementation adds meaningful complexity and is not part of the initial feature set. |

---

## D-019 — Database Environments: Local Docker vs Hosted Supabase

| Field | Value |
|---|---|
| **Status** | Approved |
| **Date** | 2026-11-26 |
| **Decision** | Use two distinct PostgreSQL environments separated by configuration, not code. **Local development:** PostgreSQL 16 running in Docker Compose — no external service account or network dependency required. **Production/staging:** PostgreSQL 16 on Supabase — provisioned only when a deployment environment is selected (after D-010 is resolved). SQLAlchemy connects to both using the same `DATABASE_URL` environment variable; the value changes per environment. The Supabase JS SDK is never used in the backend. |
| **Alternatives considered** | Use Supabase for local development too (rejected — requires external account and network during dev); use a separate local Postgres install without Docker (rejected — not reproducible across machines); use SQLite for local dev (rejected — behaviour divergence from production Postgres) |
| **Reasoning** | Requiring a Supabase account and project during Milestone 0 adds unnecessary setup friction and an external dependency before any application code exists. Docker Compose Postgres is fully self-contained, reproducible, and matches the production engine version. The environment-variable-based approach means zero code changes are needed when switching from local to production — only the connection string changes. Supabase is provisioned at the point it is actually needed: deployment. |

---

## D-M1-01 — Open Food Facts API v3 Integration & Hardened Redirect Validation

| Field | Value |
|---|---|
| **Status** | Approved *(supersedes D-008)* |
| **Date** | 2026-12-05 |
| **Decision** | Use Open Food Facts **API v3** (`GET https://world.openfoodfacts.org/api/v3/product/{lookup_barcode}?fields=...`) via direct `httpx.AsyncClient` (`10s` total timeout, `2 MB` body cap, mandatory `User-Agent`, max 1 retry on timeout/`502`/`503`/`504` only, never retrying `400`/`404`/`429`). Disable automatic redirects (`follow_redirects=False`) and validate every redirect hop (max 2 hops): `https` only, no URL credentials, port `443`, exact/label-bounded OFF host allow-list, expected `/api/v3` product path regex, and non-private destination (async `loop.getaddrinfo` if DNS IP check is enabled). Inspect `status` (`success`, `success_with_warnings`, `success_with_errors`, `failure`), `result`, `errors`, `warnings`, and `product`; accept usable food products with non-fatal warnings/errors, verify `to_gtin14(product.code) == expected_gtin14`, and keep external OFF Pydantic models strictly separated from internal/public schemas. |
| **Alternatives considered** | Keep deprecated OFF API v2 (D-008); use `openfoodfacts` Python SDK; enable `follow_redirects=True` |
| **Reasoning** | Official OFF docs mark API v2 deprecated and recommend API v3 (v3.6 removed `*_hierarchy` / `*_lc` fields and introduced `tags_sources`, structured `errors`/`warnings`, and `product_type`). Official read rate limits are `15 req/min` per IP (`10 req/min` search). Explicit redirect inspection prevents SSRF and avoids treating cosmetics/pet-food redirects as human food or misclassifying untrusted redirects as `non_food`. |

---

## D-M1-02 — Six-Table M1 Schema, Nutrition Provenance, Conflict Preservation & Missing-Data Rules

| Field | Value |
|---|---|
| **Status** | Approved *(refines D-017 migration phasing and replaces `nutrition_facts` draft)* |
| **Date** | 2026-12-05 |
| **Decision** | Implement 6 normalized PostgreSQL tables in M1-Backend (`0001_m1_product_foundation`): `products`, `product_nutrition`, `product_ingredients`, `product_allergens`, `product_source_records`, `data_provenance_log` (`scoring_results` stays deferred to M3). In `product_nutrition`, separate `source_name`, `value_origin` (`declared`, `inferred`, `derived`, `none`), and `data_state` (`known`, `unknown`, `not_declared`, `not_applicable`, `invalid`, `conflicting`) with DB `CHECK` invariants (`value_origin = 'none'` only when `value_numeric IS NULL`). Do not auto-label crowd-sourced OFF values as `declared` — require explicit label-declaration evidence and default unverified OFF values to `inferred`, preserving raw OFF fields/metadata. Guard energy (`kcal` ↔ `kJ`) and salt/sodium derivations so they never overwrite source values or mask `invalid`/`conflicting` entries. Preserve parsed `value_numeric` + `value_origin` on `conflicting` rows while returning `value: null` + `reported_value` + `issue` in the API. Require explicit evidence for `not_declared` (OFF's unverified `no_nutrition_data` alone defaults to `unknown`), defer emitting `not_applicable` in M1 ingestion (missing measurements default to `unknown`), store OFF `completeness` solely as `source_completeness_score`, and replace stale child rows (`__all__` unknown allergens, nutrition, ingredients) transactionally on refresh. |
| **Alternatives considered** | Wide `nutrition_facts` table; generic `field_provenance` EAV table; global `ingredients` master dictionary in M1; nulling conflicting numbers in DB |
| **Reasoning** | Normalized `product_nutrition` rows capture per-nutrient provenance, units, invalid/conflicting states, and global micronutrients without DDL churn or premature EAV complexity. Preserving source numbers in `conflicting` rows avoids destroying audit evidence while `value: null` prevents downstream callers from consuming untrustworthy figures. |

---

## D-M1-03 — Strict GS1 Barcode Validation & Canonical vs. External Identity Separation

| Field | Value |
|---|---|
| **Status** | Approved |
| **Date** | 2026-12-05 |
| **Decision** | Accept only explicitly supported GTIN digit lengths **`{8, 12, 13, 14}`** (rejecting 9–11 digit strings and bad GS1 Mod-10 check digits with `422 INVALID_BARCODE`). Interpret all 8-digit inputs strictly as **`EAN-8`**; **UPC-E recognition is unsupported in M1** (deferred until camera metadata provides an explicit `UPC_E` format indicator). Use `gtin14` (`CHAR(14) UNIQUE`) exclusively as the internal canonical PostgreSQL identity, while sending unpadded `submitted_barcode` (on cache miss) or `product_source_records.source_product_id` (on stale refresh) to OFF — never blindly sending zero-padded `gtin14`. Preserve every exact submitted barcode in `data_provenance_log.barcode`. |
| **Alternatives considered** | Permissive `8–14` digit regex allowing 9–11 digits; heuristic UPC-E guessing; sending zero-padded `gtin14` to OFF |
| **Reasoning** | Separating internal `gtin14` deduplication from external retail barcode lookup prevents duplicate DB rows across equivalent UPC-A/EAN-13 scans without causing false `404` misses on OFF. |

---

## D-M1-04 — Single-Process Concurrency, Fenced Atomic Cooldown & Cache Invalidation

| Field | Value |
|---|---|
| **Status** | Approved *(refines D-011)* |
| **Date** | 2026-12-05 |
| **Decision** | Explicitly assume a **single-process deployment** in M1. Coordinate concurrent in-process requests with a bounded process-local `asyncio.Lock` registry (evicting idle locks), backed by PostgreSQL `UNIQUE (gtin14)` / `INSERT ... ON CONFLICT` transactional upserts. Before calling OFF for stale (`> 30 days`) or invalidated records, claim refresh ownership via atomic PostgreSQL `UPDATE ... WHERE ... RETURNING id` with a **`45-second` `'in_progress'` lease** (exceeding the `20.5s` max HTTP retry budget), a **`15-minute` failure cooldown** (`last_refresh_attempt_at`), and a **`refresh_claim_id` (`UUID`) fencing token** so stalled refreshes outliving the lease update `0` rows on completion. Permit stale fallback (`200` + `freshness_warning: true`) **only** for transient errors (`timeout`, `429`, `5xx`, corrupt transient payload); on definitive OFF `404` or confirmed `non_food`, invalidate `product_source_records.source_status` (`invalidated_not_found` / `invalidated_non_food`) and return `404`. |
| **Alternatives considered** | Redis distributed locks; unguarded timestamp checks; serving stale data on definitive `404` |
| **Reasoning** | Delivers safe concurrency, crash recovery, and `15 req/min` OFF quota protection with zero extra infrastructure (no Redis or background workers), while refusing to serve withdrawn or non-food records as valid. |

---

## D-M1-05 — Backend-First M1 Scope Split (`M1-Backend` → `M1-Frontend`)

| Field | Value |
|---|---|
| **Status** | Approved |
| **Date** | 2026-12-05 |
| **Decision** | Split Milestone 1 into **M1-Backend** (product data foundation, OFF v3 integration, 6-table PostgreSQL schema, normalization/provenance, `GET /api/v1/products/{barcode}`, and automated unit/DB tests) followed by **M1-Frontend** (manual barcode entry and SSR product UI). Nutrition scoring, product ratings, ingredient health assessments, recommendations, camera scanning, user accounts, and AI features remain outside M1. |
| **Alternatives considered** | Combined M1 backend + frontend delivery in one phase |
| **Reasoning** | Locking down data integrity, provenance, and cache contracts in `M1-Backend` first prevents UI rework and keeps scope practical for a solo developer. |
