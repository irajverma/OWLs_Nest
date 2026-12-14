# PROMPT_LOG.md — OWL's Nest

> Record of significant prompts given to AI assistants, their purpose, notable outputs, and resulting decisions.
> Log entries that meaningfully shaped the project — routine implementation prompts do not need to be recorded.
> Append entries. Never edit past entries.

Format per entry:
```
## [DATE] — [PL-NNN] [Short title]
### Prompt summary
### AI session / model
### Key outputs
### Resulting decisions or actions
### Notes
```

---

## 2026-11-26 — PL-001 — Architecture Planning and Technology Selection

### Prompt summary

Full architecture planning prompt requesting:
- Repository inspection.
- Evaluation of proposed technology stack against developer background and product requirements.
- Final technology stack recommendation with alternatives and reasoning.
- System architecture design with Mermaid diagrams.
- Frontend and backend folder structures.
- Initial PostgreSQL schema.
- Barcode-to-product lookup workflow.
- Open Food Facts integration strategy.
- External dependencies, API limitations, and security concerns.
- 14-week development roadmap for a solo developer.
- Learning requirements per milestone.

Developer background provided: React, Next.js, TypeScript, Tailwind, Astro, Python, FastAPI, Flask, Node.js, PostgreSQL, Supabase, SQLite, MongoDB, ML, RAG, LangChain, FAISS, Gemini API, Git, Docker, AWS, Vercel, Cloudflare.

Product: OWL's Nest — global nutrition intelligence, initial product: barcode-based packaged food scanner.

Explicit constraint: planning only — no implementation, no code, no installs.

### AI session / model

Antigravity — Claude Sonnet 4.6 (Thinking)
Conversation: 2026-11-26

### Key outputs

1. **Repository audit:** Clean slate confirmed — single initial commit, README.md only.
2. **Technology evaluations:** Nine technology assessments with alternatives, pros/cons, and final reasoning.
3. **One technology revision:** Original "ZXing" proposal clarified to its JavaScript port. Recommended two-tier approach: native `BarcodeDetector` API (primary) + `@zxing/browser` (fallback).
4. **Final stack confirmed:** Next.js 15, shadcn/ui, FastAPI, Pydantic v2, SQLAlchemy 2.0, Alembic, PostgreSQL/Supabase, Open Food Facts API v2, Render, Vercel, Docker.
5. **Explicitly rejected:** Redis, FAISS, LangChain, GraphQL, Celery, microservices.
6. **System architecture:** Component diagram, request lifecycle sequence diagram, scoring engine design diagram.
7. **Folder structures:** Full frontend and backend directory trees with file-level descriptions.
8. **PostgreSQL schema:** Six tables with SQL DDL — products, nutrition_facts, ingredients, allergens, scoring_results, data_provenance_log.
9. **Barcode-to-product workflow:** Flowchart with error branches, cache logic, stale-while-revalidate.
10. **Open Food Facts integration:** Field list, response handling rules, normalisation strategy, rate limiting, licence obligations.
11. **Security requirements:** Seven identified concerns with mitigations.
12. **Roadmap:** Five milestones with task lists, completion criteria, and learning requirements.
13. **Non-negotiable rules identified:** NULL ≠ 0 for nutrition, AI must not invent facts, scores are versioned.

### Resulting decisions or actions

- Architecture document created as Antigravity artifact (`owls-nest-architecture.md`).
- 15 decision records created in `docs/DECISIONS.md` (D-001 to D-015).
- One open decision: scoring algorithm formula (D-015, TBD).
- Architecture status: Proposed — awaiting developer approval.

### Notes

The developer's existing stack largely matched the recommendation. The main clarification was the barcode library. No major disagreements with the proposed stack.

---

## 2026-11-26 — PL-002 — Project Documentation and AI Memory System

### Prompt summary

Documentation-only task requesting creation of a permanent project memory system in the repository:

- `README.md` — project introduction and documentation index.
- `AI_CONTEXT.md` — primary context file and AI session entry point.
- `docs/PROJECT_BRIEF.md` — product vision, scope, MVP boundaries.
- `docs/ARCHITECTURE.md` — technology stack and architecture (from PL-001 output).
- `docs/ROADMAP.md` — milestones, tasks, completion criteria.
- `docs/PROJECT_STATUS.md` — current phase, completed work, blockers, next task.
- `docs/DECISIONS.md` — decision records with alternatives and reasoning.
- `docs/WORK_LOG.md` — chronological implementation log.
- `docs/PROMPT_LOG.md` — this file.

Explicit constraints:
- Do not create application code.
- Do not install packages.
- Do not create migrations.
- Do not deploy anything.
- Do not commit to Git.
- Mark unknown decisions as TBD.

### AI session / model

Antigravity — Claude Sonnet 4.6 (Thinking)
Conversation: 2026-11-26 (same session as PL-001)

### Key outputs

Nine documentation files created in the repository. Architecture not yet approved — documented as proposed.

### Resulting decisions or actions

- Documentation system established.
- Handoff protocol defined in `AI_CONTEXT.md`.
- Architecture remains in "Proposed — awaiting developer approval" state.
- Six open questions identified and recorded.

### Notes

No application code, packages, migrations, deployments, or Git commits were made. Developer must review documentation and explicitly approve the architecture before implementation begins.

---

## 2026-12-03 — PL-003 — Debug & Align M0 Health Endpoint Contract

### Prompt summary

Two follow-up debugging prompts addressing `http://localhost:8000/health` returning `{"status": "healthy", "timestamp": ..., "last_event_timestamps": {"STORE_BLR_002": ...}, "warnings": []}` while the frontend expected `{status: "ok", service: "owls-nest-backend", version: "0.1.0"}`:
1. Investigate why the frontend initially rendered `Disconnected` with blank `Service` / `Version` and `Status: healthy`.
2. Align both backend and frontend to the authoritative M0 `/health` contract without weakening response validation, add strict backend and frontend schema tests, run all checks, and update documentation without committing.

### AI session / model

Antigravity — Gemini 4 Hydrogen (High)
Conversation: 2026-12-03

### Key outputs

1. **Port 8000 collision diagnosed:** Confirmed via `netstat`, `Win32_Process`, `docker ps`, and `Invoke-WebRequest http://localhost:8000/openapi.json` that an unrelated Docker container (`shri-backend-1`, `"Purplle Store Intelligence API"`) is bound to `0.0.0.0:8000` and `[::]:8000`, intercepting `localhost:8000` ahead of OWL's Nest `uvicorn`.
2. **Authoritative contract enforced:** Confirmed `{status: "ok", service: "owls-nest-backend", version: "0.1.0"}` as the authoritative M0 contract in `backend/app/main.py` (`HealthResponse` Pydantic model) and `frontend/lib/api.ts` (`parseHealthResponse` strict validator).
3. **Verification:** Ruff, Pytest (12/12 passed including live PostgreSQL `test_database_connection` against `owls_nest_db`), ESLint, `tsc --noEmit`, Node `node:test` (7/7 passed), and `next build` all passed.

### Resulting decisions or actions

- Kept OWL's Nest `/health` minimal (`status`, `service`, `version`); did not adopt `shri-backend-1` fields (`timestamp`, `last_event_timestamps`, `warnings`).
- Enforced strict frontend validation so foreign HTTP 200 services on port `8000` are rejected rather than shown as `Connected (200 OK)`.
- Documented remaining host port-8000 cleanup required before browser CORS verification against OWL's Nest FastAPI.

---

## 2026-12-05 — PL-004 — Milestone 1 Planning, Architecture Review & Documentation Approval

### Prompt summary

Multi-step Milestone 1 planning and architecture review covering:
1. Official Open Food Facts API v3 (v3.6) vs. deprecated API v2 comparison, rate limits (`15 req/min` read), redirects, staging vs. production, and ODbL/DbCL/CC-BY-SA licensing.
2. Normalized 6-table PostgreSQL schema (`products`, `product_nutrition`, `product_ingredients`, `product_allergens`, `product_source_records`, `data_provenance_log`) with strict `gtin14` internal canonicalization vs. unpadded external barcode lookups, `{8,12,13,14}` GS1 validation, EAN-8 only (UPC-E unsupported in M1), three-axis nutrition provenance (`source_name`, `value_origin`, `data_state`), conflict preservation (`value_numeric` retained in DB; `value: null` + `reported_value` in API), and conservative `unknown` defaults (`not_applicable` deferred).
3. Hardened `follow_redirects=False` 2-hop validation, cache invalidation on definitive `404`/`non_food`, single-process `asyncio.Lock` + atomic PostgreSQL `45s`/`15m` fenced cooldown (`refresh_claim_id`), and `source_completeness_score` isolation.
4. Final architecture audit identifying 0 blockers and 5 `IMPORTANT` implementation safeguards, followed by developer approval of `D-M1-01`–`D-M1-05` for documentation-only alignment.

### AI session / model

Antigravity — Gemini 4 Hydrogen (High)
Conversation: 2026-12-03 – 2026-12-05

### Resulting decisions or actions

- Approved and recorded `D-M1-01` through `D-M1-05` in `docs/DECISIONS.md` (with `D-008`, `D-011`, `D-017` preserved and cross-referenced).
- Split Milestone 1 in `docs/ROADMAP.md` into `M1-Backend` (approved for docs, implementation not started) followed by `M1-Frontend`.
- Captured the 5 `IMPORTANT` safeguards in `docs/PROJECT_STATUS.md` and `docs/ROADMAP.md`.
- Stopped before Phase M1-A implementation pending explicit authorization.

---

## 2026-12-06 – 2026-12-11 — PL-005 — Milestone 1-Backend (`M1-A`–`M1-E`) Execution & Verification

### Prompt summary

Sequential planning, implementation, independent read-only code review, corrective refinement, PostgreSQL 16 verification, and local commits across all five backend M1 phases (`M1-A` through `M1-E`).

### Resulting decisions or actions

- Approved and recorded `D-M1-06` (normalization tolerances, three-axis nutrition provenance, conflict disclosure, and allergen mapping rules) and `D-M1-07` (`GET /api/v1/products/{barcode}` Pydantic v2 contract, error envelope, and FastAPI lifespan wiring) in `docs/DECISIONS.md`.
- Committed `M1-A` (`8eb07b8`), `M1-B` (`153efe5`, `a5c2a87`), `M1-C` (`1c3d89c`, `3ecaac9`, `056ed62`, `2a1a264`), `M1-D` (`f586456`, `d14b3f9`), and `M1-E` (`cfa70e6`) locally on `main` (`220/220` pytest tests passing, `97%` coverage, Ruff and OpenSpec passing).

---

## 2026-12-11 — PL-006 — Milestone 1-Frontend (Stages 1–4) Implementation & Hardening

### Prompt summary

Four-stage planning, implementation, and independent code review of M1-Frontend:
1. **Stage 1:** Strict TypeScript API contracts (`lib/types.ts`), GS1 Mod-10 validator (`lib/barcode.ts`), pure formatters (`lib/formatters.ts`), and `fetchProductByBarcode` (`lib/api.ts`) with server-only `INTERNAL_API_URL` isolation.
2. **Stage 2:** Light-theme Next.js 16 shell (`Header`, `Footer`), home barcode lookup page (`/`), `BarcodeEntryForm`, and `HealthStatusIndicator`.
3. **Stage 3:** Server-rendered `/product/[barcode]` route inside `<Suspense>` (`Partial Prerender`) displaying product identity, standard `<img>` (`no-referrer`), 3-basis nutrition tables, nested/raw ingredients, conservative allergen disclosures, OFF completeness/provenance, and sanitized HTTP error states.
4. **Stage 4:** Client-safe URL extraction (`lib/urls.ts`), `app/not-found.tsx`, `app/product/[barcode]/error.tsx` boundary, Stage 3 minor cleanups, isolated full-stack E2E verification, and documentation wrap-up.

### Resulting decisions or actions

- Replaced the planned client `useProduct` hook in `docs/ROADMAP.md` with Next.js 16 Server Component + `<Suspense>` rendering (`loadProductForRoute` → `fetchProductByBarcode`), without adding npm dependencies or nutrition scoring.
- Verified `32/32` frontend unit tests, ESLint (`0` warnings), `tsc --noEmit`, `next build`, bundle isolation scan, error-boundary render tests, and isolated FastAPI + PostgreSQL 16 E2E checks (with mocked OFF transport); documented Chrome DevTools automation block for optional manual browser spot-check.
- Stopped before staging, committing, or starting Milestone 2 pending explicit developer review.

---

## 2026-12-12 — PL-007 — Milestone 2 (Stages 1–3) Camera Barcode Scanning

### Prompt summary

Three-stage planning, review, and implementation of Milestone 2 camera barcode scanning:
1. **Stage 1 & CI update:** Added `@zxing/browser@0.2.1`, updated `.github/workflows/ci.yml` to Node `24` LTS, and implemented `lib/scanner.ts` + `tests/scanner.test.ts` with mandatory format metadata and `UPC-E` exclusion.
2. **Stage 2:** Implemented session-scoped `lib/scanner-controller.ts`, `useBarcodeDetector.ts`, `BarcodeScanner.tsx`, and `tests/scanner-controller.test.ts` covering `video.play()` failures, single-stream ZXing fallback, async cancellation races, camera switching, and duplicate-navigation locking.
3. **Stage 3:** Created `app/scan/page.tsx`, added `Header.tsx` and `app/page.tsx` Scan links, verified `/scan` rendering and chunk isolation, and promoted `D-007` to `Approved`.

### Resulting decisions or actions

- Approved `D-007` (`BarcodeDetector` primary + same-stream dynamic `@zxing/browser` fallback, explicit `"Start camera"` button, `EAN-8`/`UPC-A`/`EAN-13` only, on-device processing).
- Verified `53/53` unit tests, ESLint (`0` warnings), `tsc --noEmit`, `next build`, `/scan` SSR rendering, and bundle isolation (`0` `INTERNAL_API_URL` or ZXing leaks on `/`); noted physical device camera testing as outstanding.
- Stopped before staging, committing, pushing, or starting Milestone 3.

---

## 2026-12-12 – 2026-12-14 — PL-008 — Milestone 3 Stage 1 (Documentation Only): Nutrition Intelligence Methodology v1.0.0

### Prompt summary

- **2026-12-12 (Planning & Initial Draft):** Multi-round architecture and methodology design (`v1`–`v16`) for **M3 — Nutrition Intelligence**, followed by explicit authorization for **Stage 1 (Documentation Only)**. Created `docs/SCORING_METHODOLOGY_V1.md` and updated `D-015` in `docs/DECISIONS.md` and tracking docs (`ROADMAP.md` explicit Stage 1–5 boundaries, deliverables, dependencies, and gates) capturing the provisional & unvalidated `v1.0.0` methodology specification (`Nmax=40`, `Pmax=10`, span `50`, strict `N>=11` protein cap, `general_solid_foods_100g` and hybrid `non_dairy_beverages_100ml` tables, omitted confidence score, mandatory UI safeguards, planned `/about/scoring` & future `engine_version`, verified M1-C `notes` mapping, `sugar_basis` Step 3 & non-contradiction invariants, absent nutrient-row rules, pre-unit/comparability `known` `sugars` `Decimal` validation at Section 3.3 Step 1 / Gate 4b, strict `added_sugars` with `total_sugars_proxy` disabled, deterministic `added_sugars <= sugars + 0.5 g` order, joint positive intervals & zero-width collapse, ICMR-NIN `25–30 g/day` practical sugar intake restriction + separate `< 5%` daily-energy added-sugar contextual citation, and expanded worked examples 1–8) without touching code, tests, dependencies, migrations, or Git history.
- **2026-12-13 (Follow-up Live OFF v3.6 Fixture Check & Stage 1 Review Revisions):** Performed the `2026-12-13` live OFF v3.6 `product_type == "food"` fixture check explaining why v3.6 `product.nutrition` cannot pass M1 `nutriments` normalization, keeping beverage eligibility explicitly unvalidated (`0` of `4` qualified pending accepted provenance + `"100ml"` fixtures), authorizing synthetic normalized/`raw_payload` fixtures for Stage 2 tests while live OFF integration remains blocked, and separating Stage 2 vs. Stage 3+ dependencies in Section 9 (`v3.6` integration/pinning blocked on a `product.nutrition` normalization layer preserving non-declarative `source: "estimate"`, `"manufacturer"`/`"packaging"` provenance with neither auto-allowed, beverage `"100ml"` + accepted-provenance fixtures, and older stored revisions); also refined Gate 1(v) split into raw `nutriments` `Mapping` `(v-a)` vs. normalized duplicate-slot `(v-b)` preserving evaluated Gate 1(iii)–(iv) `categories_tags_state`, strict exact lowercase `source_key` matching failing closed on unknown/whitespace-padded/case-variant keys + deterministic absent/empty-recognized `{"user": {"tags": []}}`/unknown/populated `tags_sources.categories` rules, Gate 3 zero-rows-on-basis vs. Gate 4e individual missing required nutrients distinction, 9-step ordered derived-upstream checks, ordered Gate 1–5 precedence with structural Gate 1(i)–(v) before `EXCLUSION_TAGS` (Gate 1(ii) derived strictly from hashed `raw_schema_version` + `source_schema_version` under a unified `Mapping` contract, never consulting mutable `data_quality_warnings`; readable exclusion `out_of_profile_coverage` vs. unreadable-malformed `ambiguous_category` distinction), `_encode_raw_schema_version()` detecting `Enum` (`IntEnum`/`StrEnum`) before `int`/`str` with JSON API vs. defensive non-JSON input distinction and bounded `MAX_RAW_SCHEMA_SANITIZE_DEPTH = 4` + recursive `_canonicalize_for_hash()` explicitly excluding `data_quality_warnings` without losing scoring-relevant state, pinned Section 6.2 `taxonomy_hash`/`tag_source_rule_hash` SHA-256 digests, target-contract Cases `1–4`, `5A–5D`, and `6A–6E` serialized JSON payloads, and **planned Stage 2** `_canonicalize_for_hash()`/Gate 1/empty-bucket/exact-key test matrix (not yet implemented/executed).
- **2026-12-14 (Initial Stage 1 Acceptance Bookkeeping):** Recorded acceptance of the initial M3 Stage 1 documentation baseline in `D-015` and tracking documentation.

### Resulting decisions or actions

- **Status:** **M3 Stage 1 (Documentation Only) accepted `2026-12-14`** (methodology remains **provisional, unvalidated, non-official, and non-clinical**); **Stage 2+ implementation remains unauthorized** pending separate explicit approval.
- Recorded provisional `v1.0.0` specification, Stage 1 review revisions, and `2026-12-14` Stage 1 acceptance in `D-015`, `docs/SCORING_METHODOLOGY_V1.md`, `AI_CONTEXT.md`, `docs/PROJECT_STATUS.md`, `docs/WORK_LOG.md`, and `docs/ROADMAP.md` (marking the Stage 1 documentation acceptance checkbox `[x]` while keeping deferred Stage 2 / Stage 3+ decisions `[ ]` unchecked, keeping FSSAI Version IX effective `1 Jul 2027`, ICMR-NIN `25–30 g/day` practical sugar intake restriction & separate `< 5%` daily-energy added-sugar contextual reference, OFF v3.6 integration / real-world category-qualification / beverage-coverage / scientific-validation limitations explicit, and stopping without implementation, staging, or committing).

---

## 2026-12-14 — PL-009 — Milestone 3 Stage 2 Planning Review & Option B Stage 1 Documentation Addendum (Documentation Only)

### Prompt summary

Planned **M3 Stage 2** (`services/scoring/`) across three planning-review rounds without writing code, culminating in explicit authorization to apply the **Option B Stage 1 Documentation Addendum only** (plus final `backend/tests/test_scoring_adapter.py` addition):
- Added `raw_product_type` (`{"present": ..., "type": ..., "value": ...}`) as the `19`th canonical key in `docs/SCORING_METHODOLOGY_V1.md` Section 6.2 with exact built-in `type(v) is str and v == "food"` (Gate 1(i)) and `type(v) is int and v == 1004` (Gate 1(ii)) checks, generalized `_encode_raw_product_field()` + bounded depth-4 `_sanitize_non_json_schema_value()` distinguishing exact `str`/`int` built-ins, `CustomStr`/`CustomInt` subclasses, and `Enum` (`StrEnum`/`IntEnum`) both top-level and nested.
- Defined scalar-preserving invalid numeric-value hash semantics (`_encode_nutrient_slot_value` emitting `__invalid_scalar__:*` for invalid scalar types vs. intentional type-only equivalence `__invalid_type__:<module>.<qualname>` strictly for unsupported non-scalar objects).
- Documented the Stage 2 acyclic `Level 0–5` module DAG (`types.py` → `hashing.py` [pure] → `taxonomy.py` → `{adapter.py, v1.py}` → `registry.py` [`get_scoring_engine` common dispatch for `evaluate_score`, `compute_input_hash`, `serialize_scoring_input`] → `__init__.py`), verbatim `source_api_version` & field-provenance preservation in `adapter.py`, recalculated all `14` Section 8.1 SHA-256 vectors + added `Case 7A` & `Case 7B` (`16` total vectors; verifying `Case 5A != Case 7A` collision resolution while preserving `taxonomy_hash` and `tag_source_rule_hash`), and added dedicated `backend/tests/test_scoring_adapter.py` + `uv run pytest -v --cov=app/services/scoring --cov-branch --cov-report=term-missing tests/test_scoring_adapter.py tests/test_scoring_hashing.py tests/test_scoring_taxonomy.py tests/test_scoring_v1.py` (`>= 95%` statements, `>= 92%` branches, `100%` on `hashing.py` & `registry.py`) to the **planned Stage 2** verification plan.

### Resulting decisions or actions

- **Status:** **Option B Stage 1 Documentation Addendum applied `2026-12-14`** (independent addendum review pending; initial Stage 1 baseline accepted `2026-12-14`; **Stage 2+ implementation remains NOT authorized**).
- Updated `docs/SCORING_METHODOLOGY_V1.md`, `docs/DECISIONS.md` (`D-015`), `docs/ROADMAP.md`, `docs/PROJECT_STATUS.md`, `docs/WORK_LOG.md`, `AI_CONTEXT.md`, and `docs/PROMPT_LOG.md` with zero code, test, migration, dependency, or config changes and `HEAD` preserved at `8ca805a`.

---

## 2026-12-14 — PL-010 — Option B Addendum Clarification: Mandatory `raw_payload` Adapter Contract & Stage 2/Stage 3 Boundary (Documentation Only)

### Prompt summary

Following a read-only boundary trace across M1 `schemas.py`, `mapper.py`, `normalisation.py`, `normalization_types.py`, `product_lookup.py`, and ORM models confirming that existing `NormalizedProduct` / `ProductLookupResult` discard non-food / subclass / `Enum` raw types, flatten `raw_payload_json`, and omit `raw_payload`, applied a narrow documentation-only clarification to the Option B Stage 1 addendum without altering the scoring formula, taxonomy, both rule hashes, or the `19`-key / `16`-vector payload contract:
- **Mandatory adapter contract:** Specified `build_scoring_input(normalized_product, *, raw_payload: Mapping[str, Any], ...)` where `raw_payload` is mandatory (no default and zero silent fallback), Gate 1(i), Gate 1(ii), and canonical hashing derive raw fields exclusively from this supplied `raw_payload`, reconstruction from `NormalizedProduct.product_type`, `NormalizedProduct.source_schema_version`, `raw_payload_dict()`, or `OFFProductRaw.model_dump()` is prohibited, envelope missing/malformed behavior (`"missing_or_invalid_envelope"` / `"missing_or_invalid_product"`) is pinned deterministically, and raw vs. normalized separation is preserved.
- **Stage 2 vs. Stage 3 boundary:** Restricted Stage 2 to pure `adapter.py` / engine execution with explicit `raw_payload` fixtures and adversarial raw-type tests in `test_scoring_adapter.py` (zero M1/cache-hit/DB changes and no production integration claim); required Stage 3 to propagate `OFFFetchedProduct.raw_payload` (live fetch) and `ProductSourceRecord.raw_payload` (cache hit/recalculation), verify PostgreSQL `JSONB` round-trip behavior for relevant raw `schema_version` values, and verify live-fetch vs. cache-hit scoring parity.

### Resulting decisions or actions

- **Status:** **Option B Stage 1 addendum + mandatory adapter-contract clarification accepted `2026-12-14`** (methodology remains **provisional, unvalidated, non-official, and non-clinical**; initial Stage 1 baseline accepted `2026-12-14`; **Stage 2+ implementation remains Not Started — Not Authorized**).
- Recorded acceptance bookkeeping across `docs/SCORING_METHODOLOGY_V1.md`, `docs/DECISIONS.md` (`D-015`), `docs/ROADMAP.md` (marking Option B addendum acceptance `[x]` while keeping explicit Stage 2 authorization `[ ]` and Stages 2–5 `[ ]` unchecked), `docs/PROJECT_STATUS.md`, `docs/WORK_LOG.md`, `AI_CONTEXT.md`, and `docs/PROMPT_LOG.md`, recording the two nested-subclass encoder clarifications (`__float_subclass__` wrapper key and nested `list`/`dict`/`Mapping` subclass checks) as mandatory Stage 2 implementation/test details while preserving all `16` Section 8.1 SHA-256 reference vectors and both rule hashes (`taxonomy_hash`, `tag_source_rule_hash`), zero code/test/migration/dependency changes, and `HEAD` at `8ca805a`.

---

## 2026-12-14 — PL-011 — Gate 1(v) Canonical Hash-Completeness Addendum (21-Key Contract, Documentation Only)

### Prompt summary

Following a pre-Stage-2 review identifying Gate 1(v-a)/(v-b) canonical-hash collisions under the 19-key payload (`nutrients = []`), prepared and received explicit approval to apply the **Gate 1(v) Canonical Hash-Completeness Addendum** as a documentation-only Stage 1 update:
- Expanded `ScoringInput` / Section 6.2 from `19` to `21` canonical keys by adding `raw_nutriments_state` (`"not_evaluated"` | `"missing"` | `"null"` | `"present_mapping"` | `"invalid_type:..."`) and `duplicate_nutrition_rows` (carrying both duplicate-row evidence and unsupported-slot evidence under strict Gate 1 precedence: Gates 1(i)–(iv) pass first, Gate 1(v-a) confirms `raw_nutriments_state == "present_mapping"`, and only then Gate 1(v-b) inspects `nutrition_items`).
- Defined strict `type(v) is str | None` grouping via `_slot_group_key(..., row_index=idx)` with `("unsupported", row_index)` fail-closed positional sentinels, frozen 8-key `ScoringDuplicateRowSnapshot`, type-safe `resolve_derivation_rule_version` (`Literal["m1c-v1"] | None`), deterministic canonical-JSON row sorting (`sort_dups`), and recalculation of all `16` Section 8.1 vectors plus `7` regression cases (`Cases 6F–6J`, `6H_alt`, `6I_mult3`; `23/23` pairwise distinct) while preserving formulas, taxonomy, Gates 2–5, both pinned rule hashes, and the mandatory `raw_payload` adapter contract.

### Resulting decisions or actions

- **Status:** **Gate 1(v) Canonical Hash-Completeness Addendum accepted `2026-12-14`** (documentation only; **Stage 2+ implementation remains Not Started — Not Authorized**).
- Applied updates across `docs/SCORING_METHODOLOGY_V1.md`, `docs/DECISIONS.md` (`D-015`), `docs/ROADMAP.md`, `docs/PROJECT_STATUS.md`, `AI_CONTEXT.md`, `docs/WORK_LOG.md`, and `docs/PROMPT_LOG.md` with zero code/test/migration/dependency changes and `HEAD` at `8ca805a`.
