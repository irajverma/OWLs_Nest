# PROJECT_STATUS.md — OWL's Nest

> **This file is updated at the end of every development session.**
> It reflects the actual verified state of the project, not planned or assumed state.
> Never update this file with unverified or assumed progress.

---

## Current State (as of 2026-12-16)

| Item | Value |
|---|---|
| **Phase** | Stage 3A.1 Provenance & OFF v3.6 Decision Baseline **ACCEPTED** (`2026-12-16`, `D-020` docs only; Proposal B / Stage 3B-Pre & Stage 3B / `v1.1.0` **Not Started — Not Authorized**) |
| **Active milestone** | M3 — Nutrition Intelligence (Stage 1 `v1.0.0` docs `8f57027`, Stage 2 pure engine `f9657a6`, Phase 3A 20-fixture collection **ACCEPTED**, Proposal A precision fix `56a9cff`, Stage 3A.1 / `D-020` **ACCEPTED**) |
| **Last session date** | 2026-12-16 |
| **Last verified Git commit** | `56a9cff` (`fix(nutrition): preserve source decimal precision` — synced with `origin/main`; GitHub Actions Run #4 `49609587711` **PASSED** across Backend, Frontend, OpenSpec) |
| **Branch** | `main` |
| **Uncommitted changes** | Stage 3A.1 accepted documentation updates (`docs/DECISIONS.md`, `docs/PROJECT_STATUS.md`, `docs/ROADMAP.md`, `docs/WORK_LOG.md`) + `23` preserved untracked Phase 3A artifacts under `backend/tests/fixtures/off_v3_6/` |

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

---

## In-Progress Work

| Item | Status | Notes |
|---|---|---|
| M3 — Nutrition Intelligence (Stage 1–2 `v1.0.0` + Phase 3A + Proposal A + accepted Stage 3A.1 `D-020`) | ✅ Stage 3A.1 / `D-020` **ACCEPTED** (`2026-12-16`, docs only); Proposal B (`Stage 3B-Pre`) & Stage 3B (`v1.1.0`) **Not Started — Not Authorized** | Provisional/unvalidated; scoring is currently unwired from lookup/API/UI, and planned default-disabled config flags (`scoring_compute_enabled`, `scoring_public_exposure_enabled`) do not yet exist in `backend/app/config.py` |

---

## Blocked / Pending Authorization

| Item | Blocked task | Resolution needed |
|---|---|---|
| **Proposal B (Stage 3B-Pre) authorization** | Bounded streaming/token-level JSON parser (`MAX_BYTES` pre-parse; `MAX_DEPTH`/`MAX_CONTAINER_ELEMENTS`/`MAX_TOTAL_NODES` during parsing before tree allocation; bounded numeric tokens; exact `Decimal`), `/api/v3.6/` `nutrition.aggregated_set.nutrients` normalizer, recognition/parsing/preservation of `"manufacturer"` & mixed/unknown `tags_sources` (never silently discarding unknown source keys, without modifying frozen `v1.0.0` scoring rules or taxonomy), nutrient-specific unit conversions, `source == "estimate"` isolation, `source_snapshot_hash`/`normalization_generation`, Alembic `0003` | Separate explicit developer authorization required before Proposal B starts |
| **M3 Stage 3B (`v1.1.0`) authorization** | Separate approval of `v1.1.0` methodology addendum and implementation of `v1.1.0` engine (`taxonomy.py`, updated `TAG_SOURCE_RULE_HASH`, `adapter.py`/`v1.py` `"manufacturer"` & v3.6 rules + deterministic fail-closed unknown provenance handling + independent exclusions, while preserving frozen `v1.0.0`), immutable `scoring_results` + pointer (`0004`), `ProductLookupService` wiring, and introducing + verifying planned `scoring_compute_enabled = False` default flag in `config.py` | Proposal B complete + separately approved `v1.1.0` addendum & explicit Stage 3B authorization |
| **Stage 4, M4 & post-M3 validation** | Public score API/UI (`ProductResponse` + `NutritionScore`, introducing & verifying planned `scoring_public_exposure_enabled = False` default flag in `config.py`), `/about/scoring`, **two-product comparison UI**, real-device camera QA (`/scan`), HTTP `slowapi` rate limiting, deployment & post-M3 scientific validation | Stage 3B complete, explicit provisional score release decision & deployment targets (`D-010`, `D-019`) |
| **OFF `"manufacturer"` semantics** | Potential promotion/refinement of `"manufacturer"` in `tags_sources.categories` | No authoritative OFF verification guarantee in `ref-api-and-product-schema-change-log.md`; remains non-allowlisted (`D-020`) |
| M2 real-device camera spot-check | Optional manual verification checklist | Hardware camera/browser testing outstanding |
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
| M3 Phase 3A — OFF v3.6 Evidence | ✅ Accepted (`off_v3_6/`, untracked) | 20 sanitized fixtures verified |
| Proposal A — Nutrition Precision | ✅ Pushed (`56a9cff`, Alembic `0002`) | 334/334 isolated Postgres; CI #4 PASS |
| Stage 3A.1 — Provenance & v3.6 Decision | ✅ Accepted (`D-020`, docs only) | Approved `2026-12-16` baseline |
| Proposal B (`Stage 3B-Pre`) & Stage 3B (`v1.1.0`) | ⏳ Not Started — Not Authorized | Prerequisite v3.6 ingestion → scoring wiring |
| M4 — Public MVP (incl. Compare UI & Deploy) | ⏳ Not started | 0% |
| M5 — Post-MVP | 🔮 Deferred | N/A |
