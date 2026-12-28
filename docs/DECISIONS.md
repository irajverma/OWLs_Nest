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
| **Status** | Approved *(implemented in M2)* |
| **Date proposed** | 2026-11-26 |
| **Date approved** | 2026-12-12 |
| **Decision** | Use the native `BarcodeDetector` Web API as primary (zero bundle cost, hardware-accelerated) and dynamically `import("@zxing/browser")` (`BrowserMultiFormatReader`) as a client-side fallback when native detection or required formats are unavailable or fail initialization. Enforce these M2 rules:<br>1. **Explicit start & on-device privacy:** Camera acquisition requires an explicit `"Start camera"` user click (never auto-started on mount); all frames remain strictly on-device with zero uploads or scan-history persistence.<br>2. **Single-stream fallback & session-scoped cleanup:** Acquire `MediaStream` once via `getUserMedia` and pass the same stream to ZXing `decodeFromStream` (never requesting a second stream or loading ZXing when `camera_api_unavailable`, `insecure_context`, `permission_denied`, or `no_camera` occurs). Scope tracks, RAF handles, and ZXing controls per session and tear down on scan, `"Stop camera"`, unmount, `visibilitychange` (`hidden`), and `pagehide`.<br>3. **Format scope (`D-M1-03` parity):** Restrict both native `BarcodeDetector` and ZXing `possibleFormats` strictly to `EAN-8`, `UPC-A`, and `EAN-13`, excluding `UPC-E` completely. Require non-empty decoded format metadata and validate every accepted scan via `safeValidateBarcode()`. |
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

## D-015 — Scoring Algorithm Formula (Provisional v1.0.0 Baseline)

| Field | Value |
|---|---|
| **Status** | Stage 1 baseline & addenda accepted (`2026-12-14`, provisional & unvalidated); **Stage 2 pure `v1.0.0` engine implemented & pushed (`f9657a6`, unwired from M1 runtime)**; **Proposal B (`Stage 3B-Pre`) & Stage 3B+ (`v1.1.0`) remain Not Started — Not Authorized** *(v16 planning baseline drafted `2026-12-12`; initial Stage 1 accepted `2026-12-14`; Option B addendum & adapter-contract clarification accepted `2026-12-14`; Gate 1(v) 21-key addendum accepted `2026-12-14`; Stage 2 implemented & pushed `2026-12-14` [`f9657a6`]; unvalidated pending post-M3 Stage 5 scientific/expert review)* |
| **Date** | 2026-12-14 *(Gate 1(v) 21-key addendum accepted; Option B Stage 1 addendum + adapter-contract clarification accepted; initial Stage 1 accepted 2026-12-14; drafted 2026-12-12)* |
| **Decision** | Record the **accepted Stage 1 documentation baseline** (including **Option B Stage 1 addendum + mandatory adapter-contract clarification, accepted `2026-12-14`**, and **Gate 1(v) Canonical Hash-Completeness Addendum, accepted `2026-12-14`**) for the provisional, unvalidated **OWL's Nest Nutrition Scoring Methodology `v1.0.0`** specification (recorded in [`docs/SCORING_METHODOLOGY_V1.md`](SCORING_METHODOLOGY_V1.md) with zero change to the scoring formula, taxonomy, or both pinned rule hashes — **not** an official rating or clinically validated nutrition assessment; **Stage 2 subsequently implemented and pushed the frozen pure `v1.0.0` engine in `f9657a6`, unwired from the M1 runtime, while Proposal B & Stage 3B+ remain Not Started — Not Authorized**):<br>1. **Scope, epistemic limits & mandatory UI safeguards:** Covers packaged foods and beverages only; excludes `FVNL` composition points (`Pmax = 10`). Methodology `v1.0.0` is an unvalidated engineering specification—not clinical validation, medical advice, or official Nutri-Score/UK FSA/FSSAI/ICMR-NIN endorsement (referencing ICMR-NIN 2024 `25–30 g/day` practical sugar intake restriction and separate `< 5%` daily-energy added-sugar recommendation strictly as context, not thresholds). Planned M3 **Stage 4** UI must clearly identify results as a limited score based only on selected label nutrients, explicitly state it does **not** measure overall nutritional quality, avoid unsupported health/safety/medical/dietary-suitability/disease claims, and avoid implying official certification or endorsement.<br>2. **Formula, rounding & grades:** OWL's Nest adaptation with **`Nmax = 40`**, **`Pmax = 10`**, **`net = N - P` in `[-10, 40]`**, normalization span **`50`**, strict **`N >= 11`** protein cap (deliberate adaptation of UK FSA/Ofcom 2004–2005), canonical internal sodium in `g` converted to `mg` (`sodium_g * 1000`), exact 3-step `Decimal` rounding (`raw -> clamp [0, 100] -> ROUND_HALF_UP(0.01)`), and half-open `A`–`E` UI presentation bands (`80/60/40/20`) with ascending `{grade_min}–{grade_max}` intervals when crossing boundaries. `"v1.0.0"` names the provisional Stage 1 specification and the Stage 2 `f9657a6` `engine_version` baseline.<br>3. **Two provisional profiles, M1 field mapping, `sugar_basis`, absent rows, ordered upstream derivation & Gate 1–5 failure precedence:** Support `general_solid_foods_100g` and hybrid `non_dairy_beverages_100ml` (keeping beverage scoring eligibility **unvalidated** until suitable fixtures establish accepted category provenance + `"100ml"` nutrition basis). Exclude dairy, plant-based milks, juices, fruit-dominant solids, honeys/syrups, nuts/seeds, oils/fats, confectionery, baby food, alcohol, and herbs/spices (`out_of_profile_coverage`). Map M1-C `NormalizedNutritionItem` / `ProductNutrition` fields (`value_numeric`, verbatim `notes` → `derivation_note`, type-safe `resolve_derivation_rule_version` → `Literal["m1c-v1"] \| None`) explicitly via mandatory-`raw_payload` `adapter.build_scoring_input(normalized_product, *, raw_payload: Mapping[str, Any], ...)` (zero default and zero silent fallback—never reconstructing raw fields from `NormalizedProduct.product_type`, `NormalizedProduct.source_schema_version`, `raw_payload_dict()`, or `OFFProductRaw.model_dump()`, while preserving distinction between raw source values and normalized domain values including runtime `source_api_version` [`"v3"` vs. `"v3.6"`]). Define `sugar_basis` (`"added_sugars"` when routing and Gate 4a–4e pass and Section 3.3 either passes Step 2 or skips cross-check under Step 3 for unavailable/incomparable `sugars`, else `None`; `"total_sugars_proxy"` disabled in `v1.0.0` pending parser completeness) with strict non-contradiction invariants between `scoreable` and `sugar_basis`. Distinguish absent nutrient rows (`row_present = False`) from persisted states (never `0`), enforce the 9-step ordered derived-upstream validation sequence (distinguishing absent Case 3A, unresolvable-note Case 3B, and present-invalid Case 4), enforce ordered Gates 1–5 failure-reason precedence (enforcing exact built-in `type(v) is str and v == "food"` over `raw_product_type` at Gate 1(i) and exact built-in `type(v) is int and v == 1004` at Gate 1(ii), splitting Gate 1(v) into **(v-a)** raw `nutriments` `Mapping` check [`raw_nutriments_state`] vs. **(v-b)** normalized `nutrition_rows` duplicate & unsupported-slot check [`duplicate_nutrition_rows` — running strictly after Gates 1(i)–(iv) pass AND `raw_nutriments_state == "present_mapping"`, using strict `type(v) is str \| None` grouping with `("unsupported", row_index)` positional sentinel so distinct malformed objects never group by runtime type or invoke `__eq__`/`__hash__`/`repr()`, capturing both duplicate-group rows and unsupported-slot rows in `ScoringDuplicateRowSnapshot`, and withholding any non-empty `duplicate_nutrition_rows` as `missing_or_invalid_nutriments`], preserving Gate 1(iii)–(iv) evaluated `categories_tags_state` / `normalized_categories_tags` when Gate 1(v) fails, enforcing strict pre-unit/comparability `known` `sugars` `Decimal` validation at Section 3.3 Step 1 / Gate 4b, and separating Gate 3 zero-rows-on-basis [`ambiguous_category`] from Gate 4e individual missing required nutrients), enforce deterministic same-basis `added_sugars <= sugars + 0.5 g` checks, and compute joint `(fiber, proteins)` candidate intervals (`<= 10.00`-pt max width, zero-width collapse preserving `missing_inputs`, never converting `not_applicable` to `{0, 5}`).<br>4. **Raw OFF validation, Option B `raw_product_type` & Gate 1(v) 21-key hashing, invalid numeric semantics, Stage 2/3B boundary & test/coverage gates:** Pin mandatory two-level `Mapping` `raw_payload` as the single raw source shared by Gate 1(i), Gate 1(ii), Gate 1(v-a), and canonical hashing (deterministic `"missing_or_invalid_envelope"` / `"missing_or_invalid_product"` encoding without fallback); scope **Stage 2** (`f9657a6`, completed) to the pure engine + explicit `raw_payload` fixtures & adversarial raw-type tests (unwired from M1/cache-hit/DB runtime); require **Proposal B (`Stage 3B-Pre`) + Stage 3B** to propagate `OFFFetchedProduct.raw_payload` (live fetch) and `ProductSourceRecord.raw_payload` (cache-hit/DB recalculation), verify PostgreSQL `JSONB` round-trip behavior for relevant raw `schema_version` / `product_type` values, prove live-fetch vs. cache-hit parity, and deliver a bounded/validated `nutrition.aggregated_set.nutrients` ingestion contract before wiring `/api/v3.6/` into scoring; validate un-coerced `raw_payload["product"]["product_type"]` (`type(v) is str and v == "food"`) and `raw_payload["product"]["schema_version"]` (`type(v) is int and v == 1004` + normalized `source_schema_version == 1004`) strictly from hashed fields without consulting mutable `data_quality_warnings`; keep `"manufacturer"` (`unknown_source` in `v1.0.0`) and `"packaging"` (`inferred_packaging`) excluded with strict exact lowercase `source_key` matching; omit confidence scoring completely; keep processing cues separate; plan static `/about/scoring` for **Stage 4**; specify the Stage 2 acyclic `Level 0–5` module DAG (`types.py` → `hashing.py` [pure] → `taxonomy.py` → `adapter.py` & `v1.py` → `registry.py` [common `get_scoring_engine` dispatch for `evaluate_score`, `compute_input_hash`, `serialize_scoring_input`] → `__init__.py`); encode raw fields via shared `_encode_raw_product_field()` + depth-4 `_sanitize_non_json_schema_value()` (pinning the nested `float`-subclass wrapper key and distinguishing nested custom `list`/`dict`/`Mapping` subclasses from built-in `list`/`dict`) and invalid scalars via `_encode_nutrient_slot_value()` (`__invalid_scalar__:*` vs. object-only `__invalid_type__:<module>.<qualname>`); preserve pinned Section 6.2 digests and require Stage 2 to reproduce all `23` Section 8.1 canonical JSON reference vectors (`Cases 1–4`, `5A–5D`, `6A–6J`, `6H_alt`, `6I_mult3`, `7A–7B`) through the actual adapter, canonicalizer, and registry implementation; and require the Stage 2 tests (`test_scoring_adapter.py`, `test_scoring_hashing.py`, `test_scoring_taxonomy.py`, `test_scoring_v1.py`, implemented & pushed in `f9657a6`) to pass `uv run pytest -v --cov=app/services/scoring --cov-branch --cov-report=term-missing tests/test_scoring_adapter.py tests/test_scoring_hashing.py tests/test_scoring_taxonomy.py tests/test_scoring_v1.py` with **`>= 95%` statements**, **`>= 92%` branches**, and **`100%` statements + branches** on `hashing.py` & `registry.py`. |
| **Blocking** | Separate Stage 3B provenance/ingestion (`D-020`, accepted `2026-12-16`) + Proposal B bounded v3.6 normalization prerequisite; `v1.1.0` minor bump required when distinct `"manufacturer"` rule & `estimate` exclusion wire into `services/scoring/`; unresolved beverage qualification & scientific validation gates |
| **Notes** | Stage 2 (`f9657a6`) implemented the frozen `v1.0.0` pure scoring engine cleanly (`TAXONOMY_HASH`, `TAG_SOURCE_RULE_HASH`, 23 vectors). See approved **`D-020`** (`2026-12-16`, Stage 3A.1 accepted baseline) for the provenance, mixed/unknown-`tags_sources`, bounded v3.6 dual-contract ingestion, and `v1.1.0` versioning decisions arising from Phase 3A fixture evidence. |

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
| **Decision** | Use Open Food Facts **API v3** (`GET https://world.openfoodfacts.org/api/v3/product/{lookup_barcode}?fields=...`) via direct `httpx.AsyncClient` (`3s` connect timeout, `8s` read timeout, `10s` overall request deadline enforced separately via `asyncio.timeout(10.0)`, `2 MB` body cap, mandatory `User-Agent`, max 1 retry on timeout/`502`/`503`/`504` only, never retrying `400`/`404`/`429`). Disable automatic redirects (`follow_redirects=False`) and validate every redirect hop (max 2 hops): `https` only, no URL credentials, port `443`, exact/label-bounded OFF host allow-list, expected `/api/v3` product path regex, and non-private destination (async `loop.getaddrinfo` if DNS IP check is enabled). Inspect `status` (`success`, `success_with_warnings`, `success_with_errors`, `failure`), `result`, `errors`, `warnings`, and `product`; accept usable food products with non-fatal warnings/errors, verify `to_gtin14(product.code) == expected_gtin14`, and keep external OFF Pydantic models strictly separated from internal/public schemas. |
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

---

## D-M1-06 — M1-C Product Normalization, Conversion Tolerances, Provenance & Allergen Conflict Policy

| Field | Value |
|---|---|
| **Status** | Approved *(refines D-M1-02 and D-016 for M1-C)* |
| **Date** | 2026-12-07 |
| **Decision** | Adopt the following deterministic normalization rules for `M1-C` (`nutrition_processor.py`, `ingredient_processor.py`, `allergen_processor.py`, `normalisation.py`) with zero AI/LLM logic, scoring, DB writes, HTTP calls, or M1-D orchestration:<br>1. **Energy consistency & un-suffixed `energy` (`C-M1C-01`):** Convert with `1 kcal = 4.184 kJ`. When both `energy-kcal` and `energy-kj` exist in the same basis and `|kj - kcal * 4.184| > max(41.84 kJ, 15% of the larger equivalent energy value)`, mark both rows `data_state = 'conflicting'` while preserving both parsed source numbers and origins. Accept un-suffixed `energy_*` fields only when `energy_unit` explicitly identifies `kcal` or `kJ`.<br>2. **Salt / sodium canonical unit & tolerance (`C-M1C-02`):** Store `sodium` canonically in **grams (`g`)** using `salt_g = sodium_g * 2.5`. When both `salt` and `sodium` exist in the same basis and `|salt_g - (sodium_g * 2.5)| > max(0.05 g, 15% of the larger equivalent salt value)`, mark both rows `data_state = 'conflicting'` while preserving both source values and origins.<br>3. **Core nutrients, macro tolerance & physical/energy bounds (`C-M1C-03`):** Always evaluate the core nutrient set (`energy_kcal`, `energy_kj`, `fat`, `saturated_fat`, `carbohydrates`, `sugars`, `fiber`, `proteins`, `salt`, `sodium`, plus optional micronutrients when present). Use a `0.5 g` macro consistency tolerance (`sugars > carbohydrates + 0.5 g`, `saturated_fat > fat + 0.5 g` → `conflicting`). Apply the `100 g` mass-nutrient physical bound strictly to the `100g` basis (never assume the same mass cap for `100ml` without density evidence). For per-`100g` energy, treat `1,000 kcal` / `4,184 kJ` as a **suspicious-value threshold**: preserve values above this threshold (while valid within `NUMERIC(12,4)` and non-negative) and emit a `data_quality_warnings` entry rather than marking them `invalid` solely for exceeding the threshold. Do not apply a universal physical energy ceiling to `100ml` or `serving` without reliable density/serving evidence; enforce PostgreSQL `NUMERIC(12,4)` storage limits and basic validity checks (`< 0`, unparseable, bad unit, or `NUMERIC(12,4)` overflow → `invalid` with raw text preserved).<br>4. **Provenance origins (`C-M1C-04`):** Classify all unverified Open Food Facts nutrition values as `value_origin = 'inferred'` (never `'declared'`). Keep the verified manufacturer/packaging declaration contract deferred; M1-C OFF ingestion must not emit `'declared'` solely from OFF data. Derived values use `'derived'`; missing values use `data_state = 'unknown'` with `value_origin = 'none'` and `value_numeric = NULL`.<br>5. **Basis resolution & `serving` boundary (`C-M1C-05`):** Use OFF `nutrition_data_per` to resolve OFF `*_100g` keys (`100ml` → `basis = '100ml'`; `100g` → `basis = '100g'`). Never reinterpret OFF `*_100g` keys as `serving` values. Normalize actual `*_serving` fields as `basis = 'serving'` only when serving nutrient values exist, and never invent `serving` values from per-`100g` values. If `nutrition_data_per == "serving"` and `*_100g` fields are also populated (or when `nutrition_data_per` is unrecognized), preserve raw values in the raw payload, do not create misleading assumed `100g`/`100ml`/`serving` records from ambiguous fields, and emit a `data_quality_warnings` entry.<br>6. **Allergen mapping & conflict disclosure (`C-M1C-06`):** Preserve conflicting allergen claims in `product_allergens` (`UNIQUE (product_id, allergen_tag, status)`) and emit structured `AllergenConflict` disclosures without silently picking a winner. Unverified OFF `allergens_tags` map to `contains` with `source = 'off_tag'` (never establishing manufacturer declaration); `traces_tags` map to `may_contain` with `source = 'off_tag'`; `allergens_from_ingredients` map to `contains` with `source = 'inferred'`; `allergens_from_user` alone is not proof of manufacturer declaration; `free_from` requires a deferred verified manufacturer/packaging declaration contract (`source = 'declared'`), is never inferred from tag absence (`__all__` / `unknown` fallback), and M1-C OFF ingestion must not emit `free_from` based solely on OFF data.<br>7. **Informational state tags (`C-M1C-07`):** Map OFF `states_tags` strictly into informational `data_quality_warnings`; missing nutrients and allergens remain `unknown`. Keep raw OFF payload and original source values recoverable. |
| **Alternatives considered** | Guessing `energy_100g` units without `energy_unit`; storing `sodium` in `mg`; applying `100g` mass bounds to `100ml`; promoting `allergens_tags`/`allergens_from_user` to `declared`; silently dropping contradictory allergen claims |
| **Reasoning** | Encodes explicit, auditable mathematical tolerances and conservative provenance semantics directly aligned with the six M1-A tables (`ck_product_nutrition_nonnegative_value`, `ck_product_allergens_free_from_declared`, `uq_product_allergens_tag_status`) without fabricating label verification, density assumptions, or scoring formulas. |

---

## D-M1-07 — M1-E Public Barcode Lookup API Contract, Error Mapping & App-Scoped Lifecycle

| Field | Value |
|---|---|
| **Status** | Approved *(implemented & verified in M1-E)* |
| **Date** | 2026-12-11 |
| **Decision** | Finalize the public `M1-E` HTTP API contract and FastAPI resource lifecycle while keeping `GET /health` unchanged and excluding product search from M1:<br>1. **Endpoint scope:** Expose only `GET /api/v1/products/{barcode}` delegating to `ProductLookupService.lookup(barcode)`. Do not expose a search endpoint in M1.<br>2. **Public schemas (`app/schemas/`):** Use strict Pydantic v2 models (`ConfigDict(extra="forbid")`) completely isolated from ORM models and external OFF schemas. Serialize `Decimal` values as JSON strings with exact precision (canonicalizing valid zero to `"0.0000"`, never `null` or `-0.0000`). Set `value: null` for `unknown`/`invalid`/`not_declared`/`not_applicable`/`conflicting` nutrition entries, disclosing `reported_value` + `issue` for `conflicting`. Express `missing_fields` as basis-qualified identifiers (`100g:fiber`, `serving:protein`). Preserve nested ingredients, `raw_text`, allergen states (`contains`, `may_contain`, `free_from` requiring `declared`, `__all__` unknown fallback), and `AllergenConflict` disclosures. Omit raw OFF payloads, raw OFF `source_warnings` dicts, DB UUIDs, and `refresh_claim_id`.<br>3. **Error envelope (`ErrorResponse`) & HTTP mapping:** Map `LookupInvalidBarcodeError` → `422` (`INVALID_BARCODE`); `ProductNotFoundError(reason="not_found")` → `404` (`PRODUCT_NOT_FOUND`); `ProductNotFoundError(reason="non_food")` → `404` (`NON_FOOD_PRODUCT`); `ProductUpstreamUnavailableError(outcome="rate_limited", http_status=None)` → `503` (`LOCAL_RATE_LIMITED`); `ProductUpstreamUnavailableError(outcome="rate_limited", http_status=429)` → `503` (`UPSTREAM_RATE_LIMITED`); `timeout` → `503` (`UPSTREAM_TIMEOUT`); `upstream_error` → `503` (`UPSTREAM_UNAVAILABLE`); `malformed` → `502` (`UPSTREAM_MALFORMED_RESPONSE`); unexpected errors → `500` (`INTERNAL_ERROR`). Preserve `Retry-After` header strictly when `retry_after_seconds` is available (never inventing one) and never echo raw exception strings, stack traces, internal DB details, or upstream URLs.<br>4. **App-scoped resource lifecycle:** FastAPI `lifespan` constructs one app-scoped `SlidingWindowRateLimiter`, `OFFClient`, `KeyedLockRegistry`, and `ProductLookupService` on `app.state`. Shutdown reliably executes `await off_client.aclose()` and `await engine.dispose()` even if an earlier cleanup step fails, clearing `app.state`. Dependencies (`get_off_client`, `get_product_lookup_service`) fail explicitly with `RuntimeError` if lifespan has not initialized `app.state`. |
| **Alternatives considered** | Returning HTTP `429` for local/upstream rate limits; exposing search endpoints in M1; creating fallback per-request `OFFClient` instances; returning float/numeric JSON for `Decimal` |
| **Reasoning** | Enforces strict boundary isolation against raw exception/payload leakage, prevents float rounding of nutrition measurements, guarantees single-process `15 req/min` OFF quota enforcement, and eliminates unclosed client leaks. |

---

## D-020 — Stage 3A.1 Category Provenance Policy, OFF v3.6 Dual-Contract Ingestion & Feature-Gated Scoring

| Field | Value |
|---|---|
| **Status** | Approved (`2026-12-16` — Stage 3A.1 documentation & decision baseline accepted; Proposal B / Stage 3B-Pre and Stage 3B / `v1.1.0` remain **Not Started — Not Authorized**) |
| **Date** | 2026-12-15 *(accepted `2026-12-16`)* |
| **Decision** | Formalize empirical provenance, v3.6 ingestion, versioning, and safety decisions from M3 Phase 3A (`20` OFF v3.6 fixtures) and Proposal A (`56a9cff`) prior to wiring M3 scoring:<br>1. **Category provenance policy & unresolved `"manufacturer"` question:** Explicitly recognize **`"manufacturer"`** as a **distinct provenance source**, separate from both `"packager"` (`accepted_packager`) and generic `unknown_source`. Open Food Facts `openfoodfacts-server` `docs/api/ref-api-and-product-schema-change-log.md` (`Schema 1004` / `API v3.6`) documents `tags_sources` (`packaging`, `rules`) but does **not** publish an authoritative verification contract establishing `"manufacturer"` semantics or equivalence to `"packager"`; accordingly, this remains an open upstream question and **`"manufacturer"` stays non-allowlisted** until authoritative evidence exists. Keep **`"packaging"`, `"rules"`, and `"ml"` non-allowlisted** (`inferred_*`); continue evaluating all parsed category tags across all sources for `EXCLUSION_TAGS` (`Gate 2` > `Gate 3`).<br>2. **Proposal B vs. Stage 3B boundary & mixed/unknown provenance-source handling (`tags_sources` with multiple keys):** **Proposal B (`Stage 3B-Pre`)** may recognize, parse, and preserve `"manufacturer"` and mixed `tags_sources` provenance metadata (preserving all unknown provenance information and never silently discarding unknown source keys), **without modifying frozen `v1.0.0` scoring eligibility rules or taxonomy** (`f9657a6` remains frozen and reproducible). Any scoring-rule change requires a separately approved **`v1.1.0`** methodology addendum and explicit **Stage 3B** authorization. Define the deterministic multi-source provenance contract across Proposal B metadata preservation and explicit **Stage 3B (`v1.1.0`)** scoring activation: (a) preserve every recognized distinct source classification independently (e.g., `packager`, `manufacturer`, `packaging`, `rules`, `ml`) rather than collapsing them; (b) keep `"manufacturer"` distinct from `"packager"` and non-allowlisted without authoritative evidence; (c) never silently discard an unknown/unrecognized source key; (d) trigger a deterministic **fail-closed scoring-eligibility decision** whenever unknown provenance source keys participate in category provenance data; and (e) evaluate all category tags independently for exclusions (`Gate 2` precedence preserved).<br>3. **Methodology versioning (`v1.0.0` frozen vs. Stage 3B `v1.1.0` approval):** Keep implemented Stage 2 **`v1.0.0`** (`f9657a6`, `TAXONOMY_HASH = 7c2bc4e5...`, `TAG_SOURCE_RULE_HASH = 256b38ae...`) frozen and reproducible. Because recognizing `"manufacturer"` in `TAG_SOURCE_KEY_MAP` as its own distinct non-allowlisted class and wiring v3.6 nutrition/estimate-exclusion checks into `services/scoring/` alters `tag_source_rule_hash`, `tags_sources_canonical`, and Gate 1(v) nutrition-state rules, **Stage 3B** requires **separate approval of a `v1.1.0` methodology addendum** and Stage 3B authorization implementing `engine_version = "v1.1.0"`, updated taxonomy, `TAG_SOURCE_RULE_HASH`, and `adapter.py` / `v1.py` behavior (preserving `D-014` `v1.0.0` immutability).<br>4. **Separate OFF v3.6 ingestion contract (`nutrition.aggregated_set.nutrients`) & Proposal A preservation:** Preserve existing OFF `/api/v3/` `nutriments` normalization and Proposal A tuple-based precision (`<= 24` significant fractional digits, `< 10^8`, `"0.0000"` canonical zero, M1-C `0.0001` derivations) unchanged. Design `/api/v3.6/` ingestion as a separate contract (Proposal B prerequisite before Stage 3B) enforcing:<br>   - **Bounded JSON parsing & exact `Decimal` decoding:** Enforce `MAX_BYTES` against the HTTP response body **before** parsing; enforce `MAX_DEPTH`, `MAX_CONTAINER_ELEMENTS`, and `MAX_TOTAL_NODES` **during** parsing via a streaming/token-level parser or another demonstrably bounded parsing approach before an unbounded Python object tree is constructed (never classifying ordinary `json.loads(..., parse_float=Decimal)` followed by post-parse structural validation as pre-allocation structural enforcement; no parser dependency selected or installed in Stage 3A.1); explicitly bound numeric-token length and exponent limits **before** accepting numeric values; and decode numbers directly to exact `Decimal` with zero intermediate Python `float` conversion.<br>   - **Per-nutrient normalization:** Per-nutrient `source_per` basis routing (`"100g"`, `"100ml"`, `"serving"` — ignoring top-level `nutrition_data_per` overrides and banning cross-basis fill); deterministic nutrient-specific `{value, unit}` conversions (`kg`, `mg`, `µg`/`μg`/`mcg`/`ug` → `g`, rejecting `value_computed` overrides and unsupported units cleanly); and explicit handling of approximate modifiers (`~`, `<`, `>`).<br>5. **Exclusion of `"estimate"` & uncertainty preservation:** Treat `source == "estimate"` strictly as **non-score-eligible** (never `"known"`/`"declared"`/`"inferred"` for scoring), while preserving original `value`, `unit`, `source`, `modifier`, and provenance for audit and transparent non-score reporting. Missing/unknown values must never become zero or verified declarations. All `20` Phase 3A fixtures must be ingested safely and classified accurately at ingestion/metadata level without weakening rules to force incomplete/unsuitable products into scoreability.<br>6. **Cache reproducibility & planned feature-gated rollout:** Enforce `source_snapshot_hash` / `source_revision` separation from monotonic `normalization_generation` fencing, live-fetch vs. PostgreSQL `JSONB` cache-hit parity, immutable `scoring_results` + pointer updates, and **planned** default-disabled configuration flags (`scoring_compute_enabled = False` to be introduced and verified in **Stage 3B**; `scoring_public_exposure_enabled = False` to be introduced and verified in **Stage 4**). **Neither flag currently exists in [`backend/app/config.py`](../backend/app/config.py)** (scoring is currently unwired from the M1 runtime, and neither flag is added during this documentation-only stage). |
| **Alternatives considered** | Promoting `"manufacturer"` or `"packaging"` to allowlists to raise Phase 3A eligibility; equating `"manufacturer"` with `"packager"`; discarding unknown mixed `tags_sources` keys; treating `source == "estimate"` as `"inferred"` (`known`); relying on post-parse validation after `json.loads(parse_float=Decimal)`; switching `/api/v3.6/` directly inside Stage 3B |
| **Reasoning** | Prevents synthetic algorithmic estimates (`added-sugars: 0`) and unverified OCR/import tags from producing misleading scores, avoids silently conflating `"manufacturer"` with `"packager"` without upstream documentation, ensures deterministic fail-closed handling for mixed/unknown category provenance, enforces genuine pre-tree-allocation resource bounds for untrusted JSON payloads, protects legacy v3/Proposal A precision behavior, and enforces clean staging before Stage 3B wiring. |

---

## D-021 — Stage 3B (`v1.1.0`) Scoring Methodology Addendum & Persistence Architecture

| Field | Value |
|---|---|
| **Status** | **Approved as methodology & design baseline (`2026-12-22`)** *(Stage 3B source-code implementation, migration `0004`, config flag wiring & runtime scoring remain **Not Started — Not Authorized**)* |
| **Date** | 2026-12-22 |
| **Decision** | Formally approve [`SCORING_METHODOLOGY_V1_1.md`](SCORING_METHODOLOGY_V1_1.md) (`v1.1.0`) and its corresponding Stage 3B architecture baseline, resolving `D-020` Stage 3B prerequisites subject to the constraints below:<br>1. **Frozen `v1.0.0` & strict source-version routing:** Keep frozen Stage 2 `v1.0.0` (`TAXONOMY_HASH = 7c2bc4e5...`, `TAG_SOURCE_RULE_HASH = 256b38ae...`, 23 reference vectors, legacy `v3` adapter) completely unchanged. Route `source_api_version == "v3"` strictly to `v1.0.0` and `"v3.6"` strictly to `v1.1.0` (with zero `v1.1.0` legacy `v3` compatibility branch); unknown versions fail closed.<br>2. **Nutrition vs. category provenance separation (`D-020`):** Retain eligible `as_sold` OFF `v3.6` observations from both `packaging` (`value_origin="declared"`) and `manufacturer` (`value_origin="inferred"`) in Gate 4 subject to observation eligibility, validity, `modifier is None`, basis, unit, and conflict rules, while keeping `estimate`/`rules`/`ml`/modified values ineligible for scoring. Keep category provenance allowlist strictly `{"user", "packager", "category_properties"}` (`manufacturer`/`packaging`/`rules`/`ml` stay non-allowlisted; unknown keys fail closed at Gate 3 with `unknown_category_provenance_source`). Neither category recognition nor `value_origin` grants category eligibility.<br>3. **Exact five-gate precedence & three `v1.1.0` withholding codes:** Preserve all 21 `v1.0.0` `WithholdingReason`s and add `missing_or_invalid_v36_nutrition`, `unsupported_nutrition_preparation`, and `unknown_category_provenance_source`. Execute strictly in Gate 1 → Gate 2 (universal `EXCLUSION_TAGS` ONLY across `normalized_categories_tags` and every `tags_sources.categories` bucket) → Gate 3 (provenance, unknown-source rejection, allowlist, profile/basis resolution & basis-level `>= 1` nutrition presence) → Gate 4 → Gate 5 order.<br>4. **Observation-integrity boundary vs. canonical early-withholding hashes:** Explicitly distinguish upstream missing/malformed nutrition containers (Gate 1 withhold `missing_or_invalid_v36_nutrition`) from persisted/integrity defects (missing `obs-v2` metadata alongside observations or broken pair constraint, unsupported `observation_hash_version != "obs-v2"`, or invalid/mismatched `observation_set_hash`), which **must raise `ObservationIntegrityError` before scoring persistence** and never become ordinary withholding rows. Define deterministic canonical `ScoringInputV1_1` serialization across every stage (`withheld_gate1`..`evaluated_gate4_or_5`) unified 1-to-1 with `scoring_results.input_snapshot` (`JSONB`) and `input_hash` (`CHAR(64)`). Because PostgreSQL `JSONB` does not preserve original bytes or key ordering, hash verification **must re-serialize hydrated `input_snapshot` using the exact canonical serialization contract before comparing hashes**.<br>5. **Single pointer & `0004` schema:** Designate **`products.current_scoring_result_id`** (`UUID NULL REFERENCES scoring_results(id) ON DELETE SET NULL`) as the sole current-score pointer; reconcile `scoring_results` columns with [`ScoringResult`](../backend/app/services/scoring/types.py) (`NUMERIC(5, 2)` scores/intervals, no obsolete `confidence` column); extend global lock order cleanly (`products FOR NO KEY UPDATE` → `product_source_records FOR UPDATE` → children → pre-gate integrity check → `scoring_results` upsert → `products.current_scoring_result_id` update → `data_provenance_log`). Keep planned config flag `scoring_compute_enabled = False` by default.<br>6. **Mandatory Stage 3B Gate 4–5 test scope:** Because the 20 Phase 3A fixtures test Gate 1–3 withholding only (`14` `ambiguous_category`, `5` `out_of_profile_coverage`, `1` `unsupported_nutrition_preparation`), Stage 3B must independently verify Gate 4, Gate 5, nutrient eligibility, intervals, and score computation using dedicated synthetic and reference vectors. |
| **Alternatives considered** | Adding a legacy `v3` compatibility branch inside `v1.1.0`; excluding `manufacturer` nutrition observations from Gate 4 without separate evidence; placing `current_scoring_result_id` on `product_source_records`; returning `NULL` `input_hash` on early withholdings or converting `ObservationIntegrityError` to withholding rows |
| **Reasoning** | Preserves `v1.0.0` reproducibility, enforces fail-closed integrity and `D-020` provenance guarantees, prevents JSONB key-order false mismatches during verification, ensures canonical lock-order consistency, and separates empirical Gate 1–3 corpus evidence from synthetic Gate 4–5 mathematical verification. |

---

## D-022 — Stage 4 Public Scoring Exposure, Withholding Semantics & Two-Product Compare Contract

| Field | Value |
|---|---|
| **Status** | Approved & Implemented (`2026-12-22`, uncommitted) |
| **Date** | 2026-12-22 |
| **Decision** | Connect Stage 3B persisted scoring safely to the public HTTP API and Next.js frontend while keeping all three rollout flags disabled by default (`off_v36_enabled=False`, `scoring_compute_enabled=False`, `scoring_public_exposure_enabled=False`):<br>1. **Fail-closed public exposure gate:** `Settings.scoring_public_exposure_enabled` defaults to `False`. Whenever `scoring_compute_enabled` is `False`, public scoring exposure MUST fail closed (`Settings.effective_scoring_public_exposure == False` and `ProductLookupService` suppresses exposure with `scoring=None` and logs a warning).<br>2. **Zero lazy scoring writes on `P2b` cache hits:** Additive nullable `ProductResponse.scoring: ProductScoringResponse | None = None` projects persisted `scoring_results` (via `products.current_scoring_result_id`) only when both `scoring_compute_enabled` and `scoring_public_exposure_enabled` are `True`. Older records with `current_scoring_result_id IS NULL` return `scoring: null` on `P2b` cache hits with zero database writes or lazy evaluation.<br>3. **Strict boundary isolation:** Public responses preserve exact bounded `Decimal` score strings (`score`, `score_min`, `score_max`), `grade`/`grade_min`/`grade_max`, `withholding_reason`, `missing_inputs`, `warnings`, N/P points, `protein_capped`, `computed_at`, and `DEFAULT_SCORING_DISCLAIMER` (`D-015`), while never exposing `input_hash`, `taxonomy_hash`, `tag_source_rule_hash`, `input_snapshot`, or internal UUIDs.<br>4. **Frontend honest presentation & `/compare` basis guard:** Frontend `scoring === null` renders `"Score not available yet"` without misrepresenting `null` as proof that scoring is globally disabled. `Withheld` scores display plain-language explanations for all `24` `v1.0.0`/`v1.1.0` withholding codes alongside the machine code. Static `/about/scoring` documents methodology, intervals, exclusions, and `D-015`. Side-by-side `/compare` reuses `GET /api/v1/products/{barcode}` independently per slot and explicitly flags `100g` vs `100ml` measurement or scoring basis mismatches as not directly comparable. |
| **Alternatives considered** | Computing scores lazily during `P2b` cache reads; exposing `input_hash`/`input_snapshot` in public JSON; reporting `scoring=null` as "Scoring is disabled"; auto-converting `100g` vs `100ml` on `/compare` without density evidence |
| **Reasoning** | Preserves Stage 3B read-only cache guarantees (`P2b` `REPEATABLE READ READ ONLY`), prevents unverified or cross-unit miscomparison, keeps deployment flags strictly opt-in, and ensures users understand withheld vs unavailable states without misleading defaults. |

---

## D-023 — M4 Stage A Pre-Deployment Hardening, Offline Scoring Backfill & Shareable Metadata

| Field | Value |
|---|---|
| **Status** | Approved & Implemented (`2026-12-22`, uncommitted; rollout flags remain `False`) |
| **Date** | 2026-12-22 |
| **Decision** | Deliver pre-deployment operational hardening, safe backfill tooling, and SEO/error-boundary foundations (`M4 Stage A`) without creating new database migrations, executing live backfills, or enabling feature flags:<br>1. **Dependency-free per-IP ingress limiter (`http_rate_limit.py`):** Implement process-local sliding-window limiting on `/api/v1/*` (`http_rate_limit_enabled=True`, `60/min`, `10_000` LRU-bounded client buckets) returning `HTTP 429` (`HTTP_RATE_LIMITED` + `Retry-After`) while exempting `GET /health`. Combine all `X-Forwarded-For` header lines (`getlist`), ignore forwarding headers unless direct peer IP belongs to `Settings.trusted_proxy_networks`, select the rightmost untrusted hop, and fail closed on malformed chains. Document explicitly that in-memory state is single-process scoped; multi-worker deployments must enforce shared edge limits or Redis storage (`D-010`).<br>2. **Production CORS & sanitized operational logging:** Enforce `https://`-only non-wildcard/non-null `cors_origins` in `Settings` when `app_env="production"`. Emit structured compact JSON events (`observability.py`) across lookup hits, refreshes, cooldown skips, upstream failures, fail-closed exposure suppression, and `429` events with control-character/long-barcode redaction.<br>3. **Stage 5-gated offline scoring backfill (`scoring_backfill.py` / `app.cli.scoring_backfill`):** Default to read-only `--dry-run` (zero writes) using `evaluate_persisted_product`. Keep write execution fail-closed via hardcoded `STAGE5_SCIENTIFIC_APPROVAL_GRANTED = False` until M3 Stage 5 empirical validation and separate scientific approval unlock it, AND require explicit `--confirm-stage5-approved` operator acknowledgement (`--confirm-stage5-approved` alone does NOT authorize writes). Acquire accepted Rev19 lock order (`products FOR NO KEY UPDATE` -> `product_source_records FOR UPDATE`), paginate via `Product.id` keyset, enforce idempotency on `current_scoring_result_id`, and isolate per-product `ObservationIntegrityError` failures without rolling back earlier committed products. Never execute live backfill writes prior to M3 Stage 5 validation.<br>4. **Frontend metadata, safe JSON-LD & `global-error.tsx`:** Deduplicate `/product/[barcode]` metadata + page lookup via React `cache()`, restrict OG/JSON-LD image URLs via `isSafeHttpUrl`, set `noindex` only on terminal `404`/`422` lookups, generate conservative Schema.org `Product`/`NutritionInformation` preserving `"0.0000"` without coercing missing/unknown fields to zero and escaping `<`/`>`/`&` (`serializeJsonLdSafe`), add dynamic `/compare` metadata, and add root `app/global-error.tsx`. |
| **Alternatives considered** | Adding external `slowapi`/`limits` dependency; enabling scoring flags or auto-running backfill on deploy; using client `X-Forwarded-For` unconditionally; adding Next.js `/api` proxy routes |
| **Reasoning** | Avoids unrequested dependency bloat while closing proxy-spoofing, cross-worker, XSS/JSON-LD, and accidental pre-Stage-5 backfill write risks cleanly within the frozen M3 scoring and Stage 3B lock baselines. |

---

## D-024 — `v2.0.0` Phase 1 + Phase 2A Classification, Controlled Registry & Generic Engine Infrastructure

| Field | Value |
|---|---|
| **Status** | Infrastructure Implemented (`2026-12-28`, uncommitted; **zero approved v2 scientific profiles**; rollout flags remain `False`; schema remains `0004 (head)`) |
| **Date** | 2026-12-28 |
| **Decision** | Implement the unwired **Phase 1 (`Gate 0` Product Safety Classifier) + Phase 2A (Controlled Category Registry & Generic `ScoreEngineV2` Mechanics)** infrastructure inside `backend/app/services/scoring/` while keeping scientific approval, DB schema changes (`0005`), lookup wiring, and rollout flags strictly separated:<br>1. **Immutable `v1.0.0` & `v1.1.0` baselines preserved:** `ScoreEngineV1`, `ScoreEngineV1_1`, and default `evaluate_score_for_source()` routing (`v3 -> v1.0.0`, `v3.6 -> v1.1.0`) remain unchanged.<br>2. **Zero active scientific assumptions in defaults:** `DEFAULT_PROFILE_REGISTRY_V2` contains `0` profiles and `DEFAULT_CATEGORY_REGISTRY_V2.approved_categories()` is `()`, guaranteeing production `ScoreEngineV2` calls always fail closed until Phase 2B independent nutrition-expert sign-off. Synthetic profiles are permitted only inside isolated test modules.<br>3. **`Gate 0` domain fidelity:** `classifier.py` and `taxonomy_v2.py` distinguish `human_edible`, `animal_pet_food`, `non_food`, and `uncertain_unclassified`, resolving broad-root-only/missing tags (`["en:Food"]`) to `uncertain_unclassified` while keeping policy-excluded human foods (`spices`, `herbs`, `baby-foods`, `medical-foods`, `alcoholic-beverages`, `meal-kits`) in `human_edible` and failing closed inside `registry_v2.py`. |
| **Alternatives considered** | Authoring an interim `v1.2.0` engine; promoting unvalidated `v1` thresholds silently into `v2` defaults; adding migration `0005` or wiring `ProductLookupService` before Phase 2B scientific ratification |
| **Reasoning** | Decouples deterministic safety engineering and unit-safe `input_sets` scaling from pending scientific decisions, avoids dual migrations, guarantees `v2.0.0` cannot accidentally score before expert sign-off, and keeps Phase 1 + 2A low-risk and additively reversible. |
