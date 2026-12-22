# PROJECT_STATUS.md — OWL's Nest

> **This file is updated at the end of every development session.**
> It reflects the actual verified state of the project, not planned or assumed state.
> Never update this file with unverified or assumed progress.

---

## Current State (as of 2026-12-22)

| Item | Value |
|---|---|
| **Phase** | **M4 Stage A — Pre-Deployment Hardening, Backfill Tooling & Metadata COMPLETED (`2026-12-22`; uncommitted; rollout flags remain `False`; live backfill NOT executed)** |
| **Active milestone** | M4 — Polish & Public MVP (**Stage A Complete — Uncommitted**, `D-023`; M3 Stage 4 `a4919a7`, M3 Stage 3B `b0680c9`, Stage 3B Addendum `39f8141`, Proposal B `d46dfed`) |
| **Last session date** | 2026-12-22 |
| **Last verified Git commit** | `a4919a7` (`feat(stage4): expose gated nutrition scoring, comparison UI, and methodology page` — `main` == `origin/main` at `a4919a7`; local PG `owls_nest_db` at Alembic `0004 (head)`) |
| **Branch** | `main` |
| **Uncommitted changes** | `12` modified tracked files (`5` backend, `3` frontend, `4` docs: `DECISIONS.md`, `PROJECT_STATUS.md`, `ROADMAP.md`, `WORK_LOG.md`); `11` untracked files (`7` backend + `3` frontend + `1` OpenSpec); `0` staged changes |

---

## Completed Work

| Date | Work completed | Verification |
|---|---|---|
| 2026-11-26 | Architecture evaluated, revised, and approved (`docs/ARCHITECTURE.md`, `docs/DECISIONS.md`) | Approved by developer |
| 2026-11-26 | Repository documentation and AI memory system created | Files present in `docs/` and root |
| 2026-11-26 – 2026-12-03 | Milestone 0 foundation implemented and locally committed (`0196d36`): FastAPI + `/health`, Next.js 16.4.6 + React 19.3.0, SQLAlchemy 2.1.9 (`>=2.1.0,<2.2.0`), Alembic 1.20.1 (0 migrations), Docker Compose PostgreSQL 16, CI | Backend: Ruff (`check` + `format --check`) passed, `pytest -v` **12/12 passed** (incl. live PostgreSQL 16). Frontend: ESLint, `tsc --noEmit`, `7/7` `node:test`, `next build` passed; browser `Connected (200 OK)` verified |
| 2026-12-05 – 2026-12-06 | Milestone 1 technical research, architecture review (0 blockers, 5 important safeguards), and decisions `D-M1-01`–`D-M1-05` approved & documented (`23ab08a`); OpenSpec integrated (`60af228`) | Docs aligned; `openspec validate --all` passing |
| 2026-12-06 | Phase M1-A implemented and locally committed (`8eb07b8`): 6 SQLAlchemy async ORM models, `0001_m1_product_foundation` Alembic migration, schema/constraint tests | Live PostgreSQL 16 schema, constraint, upgrade/downgrade tests & Ruff passed |
| 2026-12-07 | Phase M1-B implemented and locally committed (`a5c2a87`): GS1 barcode validator (`services/barcode.py`), hardened async OFF API v3 client, schemas/mapper/exceptions, unit & `MockTransport` tests | Full suite (117 tests incl. 13 live PostgreSQL), Ruff, OpenSpec, `git diff --check` passed |
| 2026-12-08 | Phase M1-C normalization decisions `D-M1-06` finalized (`1c3d89c`); Stage 1 nutrition normalizer (`3ecaac9`) and Stage 2 ingredient/allergen normalizers (`056ed62`) implemented, reviewed, and committed | Offline + PostgreSQL tests, Ruff, OpenSpec, `git diff --check` passed |
| 2026-12-09 | Phase M1-C Stage 3 (`normalisation.py`, `NormalizedProduct`, `test_normalisation.py`) completed, independently reviewed, and committed (`2a1a264`) | Independent review: **PASS**. Full verification: **179 passed, 0 skipped, 0 failed** (incl. **13** live PostgreSQL tests); Ruff, OpenSpec, `git diff --check` passed |
| 2026-12-10 | Phase M1-D implemented and locally committed (`f586456` / docs `d14b3f9`): `KeyedLockRegistry`, atomic `UPDATE ... RETURNING` `45s` lease + `refresh_claim_id` fencing, `15`-min transient failure cooldown, Option B2 local rate-limit persistence (`failed_rate_limit`), stale fallback, `404`/`non_food` invalidation + recovery, transactional child-row replacement, `DataProvenanceLog` | Independent review: **PASS**. Live DB subset: **25/25 passed** (`0` skipped). Full suite: **194 passed, 0 skipped, 0 failed** (**97%** coverage; `product_lookup.py` **99%**); Ruff, `openspec validate --all`, `git diff --check` passed |
| 2026-12-11 | Phase M1-E Stages 1–3 completed and locally committed (`cfa70e6`): strict Pydantic v2 `schemas/` (`ProductResponse`, `ErrorResponse`), `GET /api/v1/products/{barcode}` with `422`/`404`/`502`/`503` sanitization & `Retry-After` preservation, FastAPI `lifespan` shared `OFFClient`/`ProductLookupService` + resilient cleanup, unit/API/PostgreSQL integration tests | Independent review: **PASS**. Full suite: **220 passed, 0 failed, 0 skipped** (incl. **28** live PostgreSQL tests; **97%** total coverage, **100%** on `schemas/*`, `products.py`, `router.py`, `main.py`); Ruff (`check` + `format --check`), OpenAPI inspection, `openspec validate --all`, `git diff --check` passed |
| 2026-12-11 | Phase M1-Frontend Stages 1–4 completed and locally committed (`0b37086`): strict TypeScript API contracts & parser (`lib/types.ts`, `lib/api.ts`), GS1 validator (`lib/barcode.ts`), pure formatters (`lib/formatters.ts`), client-safe URL helper (`lib/urls.ts`), route helpers (`lib/product-view.ts`), light-theme app shell & `/` lookup UI, `/product/[barcode]` SSR + `<Suspense>` product page, `app/not-found.tsx`, `app/product/[barcode]/error.tsx` | `npm test` (**32 passed, 0 failed**), ESLint (`0` errors, `0` warnings), `tsc --noEmit`, `next build` (`/` static `○`, `/product/[barcode]` partial prerender `◐`), client bundle `INTERNAL_API_URL` scan (`0` matches), `NotFound`/`ProductRouteError` render test, and isolated live FastAPI + PostgreSQL 16 E2E HTTP checks (mocked OFF transport) passed |
| 2026-12-12 | Phase M2 (Camera Barcode Scanning) Stages 1–3 completed and locally committed (`8ca805a`): `@zxing/browser@0.2.1` + CI Node `24` update, pure `lib/scanner.ts` (mandatory format metadata, `UPC-E` exclusion), session-scoped `lib/scanner-controller.ts`, `useBarcodeDetector.ts` + `BarcodeScanner.tsx` (`BarcodeDetector` primary + same-stream dynamic `@zxing/browser` fallback, explicit `"Start camera"`, `visibilitychange`/`pagehide`/unmount cleanup, manual `BarcodeEntryForm` fallback), `/scan` route, and `Header.tsx` + `app/page.tsx` navigation links | `npm test` (**53 passed, 0 failed** incl. `21` new M2 scanner/controller tests), `tsc --noEmit`, ESLint (`0` errors, `0` warnings), `next build` (`/` & `/scan` static `○`, `/product/[barcode]` partial `◐`), `/scan` HTTP & chunk-isolation scan passed (`0` `INTERNAL_API_URL` or ZXing leaks on `/`). Real-device camera/browser verification remains outstanding |
| 2026-12-12 – 2026-12-14 | M3 Stage 1 documentation completed & pushed (`8f57027`), plus CI reliability fix (`462ed9f`: PostgreSQL migrations, `next typegen && tsc --noEmit`, `next build`, OpenSpec `@fission-ai/openspec@2.3.0`) | CI Run #2 (`49267014376`) **PASSED**; `openspec validate --all` & Ruff passed |
| 2026-12-14 | M3 Stage 2 pure scoring engine (`v1.0.0`, `f9657a6`) implemented & pushed: `services/scoring/` (7 files) and 4 test suites reproducing all `23` reference vectors | CI Run #3 (`49382986798`) **PASSED** |
| 2026-12-15 | **M3 Phase 3A OFF v3.6 Evidence Collection ACCEPTED** (`backend/tests/fixtures/off_v3_6/` — `20` sanitized fixtures, `phase3a-manifest-v2`, `collection_log.json` SHA-256 `326c1e7c...`, `COLLECTION_REPORT.md`) | `20/20` SHA-256 verified; uncovered `0/20` Stage 2 eligibility, empty `nutriments: {}`, trace `<50 µg` precision risk |
| 2026-12-15 | **Proposal A (`56a9cff`)**: End-to-end tuple-based Decimal precision (`<=24` sig frac digits, `<10^8`), Alembic `0002`, bounded Pydantic serializer, legacy v3 & `m1c-v1` parity preserved (`owls_nest` dev DB untouched on `0001`) | Isolated `0002` DB pytest: **334/334 passed** (`97%` coverage); dev `0001` DB: **332 passed, 2 skipped**; frontend: **55/55 passed**, lint/typecheck/build passed; CI Run #4 (`49609587711`) **PASSED** (`45s`, all 3 jobs) |
| 2026-12-15 – 2026-12-16 | **Overall Project Review & Stage 3A.1 (`D-020`, docs only) ACCEPTED**: Accepted `D-020` recognizing `"manufacturer"` as distinct non-allowlisted provenance source (unresolved upstream semantics), keeping `"packaging"`/`"rules"`/`"ml"` non-allowlisted, preserving unknown provenance keys (deterministic fail-closed scoring eligibility whenever unknown provenance source keys participate; independent tag exclusions), isolating Proposal B provenance metadata from frozen `v1.0.0` scoring rules until separate `v1.1.0` addendum approval & Stage 3B authorization, excluding `source == "estimate"` from scoring, and defining bounded streaming/token-level JSON parsing + OFF v3.6 ingestion contract (`Proposal B`) and planned config flags | Independent review **ACCEPTED (`2026-12-16`)**; verified CI Run #4 (`49609587711`), `backend/app/config.py`, & `openfoodfacts-server` `ref-api-and-product-schema-change-log.md`; zero code/test/DB/Phase 3A changes |
| 2026-12-17 – 2026-12-21 | **Stage A Commits (`e16afac`, `2e5700f`), Stage B/B2 DB Upgrade (`0002`), & Proposal B Phase 1A ACCEPTED**: Committed Stage 3A.1 docs (`e16afac`) and scoped `.gitattributes` + `23` Phase 3A artifacts (`2e5700f`); upgraded `owls_nest_db` from `0001` to Alembic `0002`; accepted Proposal B Rev11 + 5 clarifications design; implemented & accepted **Phase 1A** (`bounded_json.py`, `test_bounded_json.py`, `test_bounded_json_bench.py`, untracked): bounded iterative RFC 8259 parser, exact `Decimal` parsing with M-01 `abs(exp)` / nonzero `abs(adjusted())` parity, fixed canonical serializer & deterministic SHA-256 snapshot/observation-set hashers, `BoundedJsonLimits` capped at canonical ceilings (`depth <= 32`, `number_chars <= 128`, `abs_exponent <= 1000`), and legacy v3 mode | Ruff (`check` + `format --check`): **passed**; `pytest tests/test_bounded_json.py tests/test_off_mapper.py -v`: **62 passed** (`96%` coverage on `bounded_json.py`); benchmarks: **4/4 passed** (`0.5544s` / `8.23 MiB`, `0.1228s` / `1.75 MiB`, `0.0079s` / `8.68 MiB`, `0.1564s` / `2.82 MiB`); M-01 & custom-limit probes passed; `20/20` Phase 3A SHA-256 & `collection_log.json` (`326c1e7c...`) verified; Alembic `0002 (head)` |
| 2026-12-21 – 2026-12-22 | **Proposal B Phases 1B & 1C ACCEPTED & Committed (`81a3333`–`d6569e8`)**: **Phase 1B** implemented `/api/v3.6/` 32-field client/mapper/schemas (`config.py`, `client.py`, `mapper.py`, `schemas.py`), `nutrition_v36.py` + `normalisation.py` + `normalization_types.py` (exact `Decimal` v3.6 ingestion, per-nutrient `source_per`, estimate/modifier isolation, distinct `"manufacturer"` & unknown `tags_sources` preservation, frozen `v1.0.0` scoring untouched); **Phase 1C** implemented `ProductNutritionObservation`, `ProductSourceRecord` 0003 fields/constraints (`write_version`, `source_revision`, `refresh_lease_expires_at`, `cooldown_until`, hashes, generation), Alembic `0003` upgrade/fail-closed downgrade, and `product_lookup.py` Rev19 persistence/fencing | Independent Phase 1B & 1C audits: **ACCEPT**. Phase 1B: `141` focused, `374 passed / 25 skipped`. Phase 1C (live PostgreSQL 16 at `0003 (head)`): Ruff (`format --check` `71` files & `check`) **passed**; `alembic check` **No new upgrade operations detected**; focused suite **49 passed**; full suite **411 passed, 0 failed, 0 skipped**; locally committed as `81a3333` (`1A`), `ff2691c` (`1B`), `f391ef9` (`1C`), `d6569e8` (`1D`) |
| 2026-12-22 | **Phase 1C Follow-Up PostgreSQL Concurrency & Fault-Injection Hardening Tests + Audit (`test_proposal_b_db.py`, uncommitted)**: Added & audited 6 live PG 16 tests: (1) split-registry concurrent cold-cache `lookup()` `P2a`+`P2b`/`P2d` (single event loop, two independent `KeyedLockRegistry` instances), (2) lease expiry *during* `product_source_records FOR UPDATE` row-lock wait observed via `pg_blocking_pids()`, (3) live PG `v3.6` `lookup()` `A-Renewal` Step 8 rollback on corrupted observation row, (4) `P3` active worker interleaved with `P4` `-1ms` claim rotation, (5) Step 7 fault-injected post-flush corruption rollback across `P2a`/`P2c`/`P3`/`P4`, (6) live PG server-injected `ERRCODE '40001'` retry + concurrent MVCC check in `verify_committed_observations_readonly` | Independent read-only test audit: **PASS** (zero concrete test defects). `test_proposal_b_db.py`: **11/11 passed**. Full backend suite (live PG 16 at `0003`): **417 passed, 0 failed, 0 skipped**; Ruff (`format --check` `71` files & `check`) **passed**; `alembic check` **clean**; `20/20` Phase 3A hashes intact |

| 2026-12-22 | **Phase 1C Hardening Tests Committed & Pushed (`d46dfed`) + Stage 3B (`v1.1.0`) Methodology Addendum & Architecture Baseline APPROVED (`SCORING_METHODOLOGY_V1_1.md`, `D-021`, docs only)**: Pushed Commits `0A`–`1E` (`d46dfed`) to `origin/main`; GitHub Actions Run `50901870983` passed; verified all 20 Phase 3A fixtures cleanly (`exit 0`: `14` `ambiguous_category`, `5` `out_of_profile_coverage`, `1` `unsupported_nutrition_preparation`); formally recorded `v1.1.0` methodology addendum (`D-021`), strict `v3`/`v1.0.0` vs `v3.6`/`v1.1.0` routing, `packaging`/`manufacturer` nutrition eligibility, Gate 1–5 precedence, `ObservationIntegrityError` vs canonical early-withholding hashes + JSONB canonical re-serialization rule, `products.current_scoring_result_id` pointer (`0004`), `scoring_compute_enabled=False`, and mandatory synthetic Gate 4–5 tests | CI Run `50901870983` **PASSED** (`d46dfed`); 20-fixture verification exited `0`; docs & `openspec validate --all` validated |

| 2026-12-22 | **M3 Stage 3B (`v1.1.0`) Backend Implementation Committed & Pushed (`b0680c9`)** | Commit `b0680c9` (`19` files) pushed to `origin/main`; frozen `v1.0.0` (`23` reference vectors) untouched; Alembic `0004 (head)` verified |
| 2026-12-22 | **M3 Stage 4 Product Integration & Residual Stage 3B Hardening Tests (`a4919a7`, `D-022`)**: Added `scoring_public_exposure_enabled = False` default with fail-closed enforcement (`effective_scoring_public_exposure` & `ProductLookupService`), additive nullable `ProductResponse.scoring` (`ProductScoringResponse` isolating internal hashes/UUIDs/snapshots), zero-write `P2b` replay preservation for legacy unscored rows (`current_scoring_result_id IS NULL`), remaining Stage 3B PG tests (`P2c` CAS overwrite, `Branch C` fenced claim loss, `Branch D` `invalidated_non_food`), frontend strict TS/parser scoring contracts, `NutritionScoreSection` (all `24` withholding explanations, intervals, `D-015` disclaimer, non-misleading `null` state), static `/about/scoring` page, two-product `/compare` route & helpers (`100g`/`100ml` mismatch warning, single-side errors, responsive mobile layout), and `openspec/specs/public-product-scoring/spec.md` | Committed & pushed (`a4919a7`). Backend (`PG 16` at `0004`): **439 passed, 0 failed, 0 skipped** (`94%` cov); Ruff & `alembic check` clean. Frontend: `eslint`, `tsc --noEmit`, `npm test` (**59 passed**), `next build`, live SSR E2E (`6/6` `200 OK`), `openspec validate --all` **3/3 passed**. Chrome interactive visual QA & physical camera QA remain pending (`DevToolsActivePort` ENOENT) |
| 2026-12-22 | **M4 Stage A Pre-Deployment Hardening, Offline Scoring Backfill & Shareable Metadata (`D-023`, uncommitted)**: Added dependency-free per-IP sliding-window ingress rate limiter (`http_rate_limit.py`, `/api/v1/*` `429` + `Retry-After` + `HTTP_RATE_LIMITED`, `/health` exempt, explicit `trusted_proxy_cidrs_raw` CIDR boundary + multi-header `X-Forwarded-For` handling via `getlist`, single-process worker scope documented), production HTTPS non-wildcard `cors_origins` validator (`config.py`), sanitized operational JSON telemetry (`observability.py`, integrated across lookup/refresh/cooldown/suppression/429 paths), Stage 5-gated offline scoring backfill service & CLI (`scoring_backfill.py` + `app.cli.scoring_backfill`: `--dry-run` default, hard `STAGE5_SCIENTIFIC_APPROVAL_GRANTED = False` write gate + `--confirm-stage5-approved` operator acknowledgement, global Rev19 lock order, keyset pagination, idempotency, integrity isolation, JSON/text reports), React `cache()` single-fetch `/product/[barcode]` metadata + OG + script-escaped JSON-LD (`metadata.ts`), dynamic `/compare` metadata, root `global-error.tsx`, and `openspec/specs/operational-hardening-and-backfill/spec.md` | **Complete & Verified (uncommitted)**: Backend (`PG 16` at `0004`): **450 passed, 0 failed, 0 skipped** (`94%` cov); Ruff (`check` & `format` `85` files) & `alembic check` clean. Frontend: `eslint`, `next typegen && tsc --noEmit`, `npm test` (**63 passed, 0 failed**), `next build`, client `INTERNAL_API_URL` scan (`0` matches). `openspec validate --all`: **4 passed, 0 failed** |

---

## In-Progress Work

| Item | Status | Notes |
|---|---|---|
| M4 — Public MVP (Stage A Hardening, Backfill Tooling & Metadata COMPLETED; **Stage B Hosting & Rollout Pending**) | ✅ **M4 Stage A Complete (`2026-12-22`)**; **Uncommitted** | All three flags (`off_v36_enabled`, `scoring_compute_enabled`, `scoring_public_exposure_enabled`) remain `False` by default; live backfill NOT executed; `12` modified + `11` untracked files awaiting commit authorization |

---

## Blocked / Pending Authorization

| Item | Blocked task | Resolution needed |
|---|---|---|
| **M4 Stage A local commit** | Staging & committing M4 Stage A implementation, tests, OpenSpec, and doc closure (`12` modified + `11` untracked files) | Explicit developer commit authorization |
| **Interactive Chrome visual QA & M2 camera check** | Live browser layout verification (`375px` mobile + `/scan` camera) | Run with active Chrome remote debugging / hardware camera (`DevToolsActivePort` was unavailable locally) |
| **M4 Stage B — Hosting & Controlled Flag Activation** | Cloud hosting (`D-010`/`D-019`: Render/Railway/Fly + Vercel + Supabase), M3 Stage 5 scientific validation, optional approved backfill (`--execute --confirm-stage5-approved`), and conscious feature-flag activation | Hosting selection, secrets configuration, and post-M3 Stage 5 scientific gate approval |
| **OFF `"manufacturer"` semantics** | Potential promotion/refinement of `"manufacturer"` in `tags_sources.categories` | No authoritative OFF verification guarantee in `ref-api-and-product-schema-change-log.md`; remains non-allowlisted (`D-020`) |
| Launch market undecided | Localisation decisions | Developer decides initial target market |

---

## Five IMPORTANT Implementation Safeguards (Required in M1-Backend)

1. Replace `product_nutrition`, `product_ingredients`, and `product_allergens` child rows atomically inside the same DB transaction on refresh (`__all__` unknown allergens must be removed when real tags arrive).
2. Guard energy (`kcal` ↔ `kJ`) and salt/sodium derivations so they run **only** when the target key is absent (`unknown`), never masking `invalid` or `conflicting` source entries.
3. Validate OFF `product.code` against canonical `gtin14` (`to_gtin14(product.code) == expected_gtin14`), not naive raw string equality.
4. Evict idle entries in the in-process `asyncio.Lock` registry so lock memory stays bounded.
5. Use non-blocking `asyncio.get_running_loop().getaddrinfo(...)` if adding defense-in-depth DNS IP checks alongside the strict OFF domain allow-list.

---

## Milestone Progress Summary

| Milestone | Status | % complete |
|---|---|---|
| M0 — Foundation | ✅ Complete (`0196d36`) | 100% |
| M1-Backend — `M1-A` Schema & Migrations | ✅ Complete (`8eb07b8`) | 100% |
| M1-Backend — `M1-B` Barcode & OFF v3 Client | ✅ Complete (`a5c2a87`) | 100% |
| M1-Backend — `M1-C` Product Normalization | ✅ Complete (`3ecaac9`, `056ed62`, `2a1a264`) | 100% |
| M1-Backend — `M1-D` Lookup & Concurrency | ✅ Complete (`f586456`, docs `d14b3f9`) | 100% |
| M1-Backend — `M1-E` API & Integration | ✅ Complete (`cfa70e6`) | 100% |
| M1-Frontend — Manual Barcode & Product UI | ✅ Complete (`0b37086`) | 100% |
| M2 — Camera Scanning | ✅ Pushed (`8ca805a`; real-device camera check outstanding) | 100% code / ⏳ device camera |
| M3 Stage 1 — Methodology `v1.0.0` | ✅ Pushed (`8f57027`, docs) | Complete (Provisional Docs) |
| M3 Stage 2 — Pure Scoring Engine `v1.0.0` | ✅ Pushed (`f9657a6`, unwired) | 100% offline/synthetic (23 vectors) |
| M3 Phase 3A — OFF v3.6 Evidence | ✅ Committed locally (`2e5700f`) | 20 sanitized fixtures verified |
| Proposal A — Nutrition Precision | ✅ Pushed (`56a9cff`; dev DB at Alembic `0002`) | 334/334 isolated Postgres; CI #4 PASS; dev DB upgraded in Stage B2 |
| Stage 3A.1 — Provenance & v3.6 Decision | ✅ Committed locally (`e16afac`, `D-020`) | Approved `2026-12-16` baseline |
| Proposal B Phase 1A — Bounded JSON Parser | ✅ Complete (`81a3333`) | 62/62 tests (96% cov), 4/4 benchmarks, 20/20 hashes |
| Proposal B Phase 1B — OFF v3.6 Ingestion & Provenance | ✅ Complete (`ff2691c`) | 141 focused, 374/374 offline+PG; `off_v36_enabled=False` |
| Proposal B Phase 1C — Persistence, `0003` & Concurrency Fencing | ✅ Pushed & CI Verified (`f391ef9`, `d6569e8`, `d46dfed`) | 417/417 full suite (PG 16 at `0003 (head)`); CI Run `50901870983` PASS |
| Stage 3B (`v1.1.0`) Methodology Addendum & Design Baseline | ✅ Approved & Committed (`39f8141`, `D-021`, `SCORING_METHODOLOGY_V1_1.md`) | Methodology addendum pushed to `origin/main` |
| Stage 3B (`v1.1.0`) Backend Implementation (`0004`, Wiring & Tests) | ✅ Committed & Pushed (`b0680c9`) | 432/432 initial backend suite; PG 16 at `0004 (head)` |
| Stage 4 — Public API Scoring, UI, `/about/scoring` & `/compare` | ✅ Committed & Pushed (`a4919a7`, `D-022`) | 439/439 backend (`PG 16`), 59/59 frontend, build & SSR E2E pass; flags `False`; browser visual check pending (`DevToolsActivePort` ENOENT) |
| M4 Stage A — Hardening, Backfill Tooling & Metadata | ✅ Implemented & Verified (`2026-12-22`, `D-023`, uncommitted) | 450/450 backend (`PG 16`), 63/63 frontend, build & OpenSpec `4/4` pass; flags `False`; live backfill gated & not run |
| M4 Stage B — Hosting, Hardware QA & Controlled Release | ⏳ Pending | Depends on M3 Stage 5 scientific gate, cloud hosting setup, and browser/camera QA |
| M5 — Post-MVP | 🔮 Deferred | N/A |
