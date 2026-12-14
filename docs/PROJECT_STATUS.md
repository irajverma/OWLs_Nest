# PROJECT_STATUS.md — OWL's Nest

> **This file is updated at the end of every development session.**
> It reflects the actual verified state of the project, not planned or assumed state.
> Never update this file with unverified or assumed progress.

---

## Current State (as of 2026-12-14)

| Item | Value |
|---|---|
| **Phase** | M3 Stage 1 Accepted (`2026-12-14`: initial baseline + Option B addendum & adapter-contract clarification + Gate 1(v) 21-key addendum — docs only, provisional & unvalidated); Stage 2+ **Not Started — Not Authorized** |
| **Active milestone** | M3 — Nutrition Intelligence (Stage 1 baseline + Option B addendum & Gate 1(v) 21-key addendum accepted `2026-12-14`; provisional & unvalidated; Stage 2+ **Not Started — Not Authorized**) |
| **Last session date** | 2026-12-14 |
| **Last verified Git commit** | `8ca805a` (`feat(scanner): complete M2 camera barcode scanning` — local only, not pushed, `15` ahead of `origin/main`) |
| **Branch** | `main` |
| **Uncommitted changes** | M3 Stage 1 documentation only (`docs/SCORING_METHODOLOGY_V1.md`, updated `D-015` in `docs/DECISIONS.md`, and synchronized tracking docs; initial Stage 1 baseline + Option B addendum & adapter-contract clarification + Gate 1(v) 21-key addendum accepted `2026-12-14` as provisional/unvalidated baseline; zero code/test/migration/dependency changes; Stage 2+ **Not Started — Not Authorized**; `HEAD` remains `8ca805a`) |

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
| 2026-12-12 – 2026-12-14 | M3 Stage 1 documentation completed & baseline **accepted `2026-12-14`**, plus **Option B Stage 1 addendum & mandatory adapter-contract clarification (`2026-12-14`)** and **Gate 1(v) Canonical Hash-Completeness Addendum (`2026-12-14`)** (`HEAD` remains `8ca805a`, uncommitted; documentation only): updated `docs/SCORING_METHODOLOGY_V1.md`, `D-015` in `docs/DECISIONS.md`, `docs/ROADMAP.md`, and tracking docs for the **provisional, unvalidated, non-official, non-clinical `v1.0.0` methodology** (`21`-key canonical `ScoringInput` adding `raw_product_type`, `raw_nutriments_state`, and `duplicate_nutrition_rows` [capturing both duplicate-row & unsupported-slot evidence under strict Gate 1 precedence, strict `type(v) is str \| None` grouping, type-safe `resolve_derivation_rule_version`], mandatory keyword-only `build_scoring_input(..., *, raw_payload: Mapping[str, Any])` contract with zero fallback + clear Stage 2/Stage 3 boundary, mandatory Stage 2 nested `float`/`list`/`dict`-subclass encoder details, scalar-preserving invalid numeric hashing, acyclic Stage 2 `Level 0–5` module DAG with `adapter.py` + common `registry.py` dispatch, `23` Section 8.1 SHA-256 vectors [`Cases 1–4`, `5A–5D`, `6A–6J`, `6H_alt`, `6I_mult3`, `7A–7B`] & unchanged rule hashes, and planned Stage 2 suite across `test_scoring_adapter.py`, `test_scoring_hashing.py`, `test_scoring_taxonomy.py`, `test_scoring_v1.py` with `--cov-branch` targets `>= 95%` stmt / `>= 92%` branch / `100%` on `hashing.py` & `registry.py`; Stage 2+ **Not Started — Not Authorized**) | Independent review & acceptance (`2026-12-14`), read-only M1 boundary audit, recomputed rule hashes (`taxonomy_hash`, `tag_source_rule_hash`) & all `23` 21-key payload SHA-256 vectors (`23/23` unique, `Case 5A != Case 7A`), live OFF v3.6 checks (`2026-12-13`), `git diff --check`, and `openspec validate --all`; zero code, tests, migrations, or dependencies modified |

---

## In-Progress Work

| Item | Status | Notes |
|---|---|---|
| M3 — Nutrition Intelligence (`Stage 1`: `SCORING_METHODOLOGY_V1.md` + `D-015`) | 🟡 Stage 1 baseline + Option B addendum & adapter-contract clarification accepted (`2026-12-14`, docs only) — Stage 2+ **Not Started — Not Authorized** | Provisional, unvalidated, non-official/non-clinical baseline documented; separate explicit developer authorization required before Stage 2 starts |

---

## Blocked / Pending Authorization

| Item | Blocked task | Resolution needed |
|---|---|---|
| M3 Stage 2+ authorization & unresolved Stage 1–3 / post-M3 gates | M3 Stage 2+ implementation, live OFF v3.6 integration & scientific claims | Stage 1 baseline + Option B addendum & mandatory adapter-contract clarification accepted `2026-12-14`; separate explicit authorization required before Stage 2 starts; unresolved items remain open: Stage 3 raw-payload propagation (`OFFFetchedProduct.raw_payload` / `ProductSourceRecord.raw_payload`) + PostgreSQL `JSONB` round-trip & live/cache parity, OFF v3.6 endpoint integration + validated `product.nutrition` normalization (`source: "estimate"` non-declarative), real-world `"manufacturer"`/`"packaging"` category qualification, `"100ml"` + accepted-provenance beverage fixtures, `total_sugars_proxy` parser completeness, older stored schema fixtures, and post-M3 nutrition-expert/scientific validation before reliability claims |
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
| M2 — Camera Scanning | ✅ Committed (`8ca805a`; real-device camera check outstanding) | 100% code / ⏳ device camera |
| M3 — Scoring Engine v1 | 🟡 Stage 1 accepted (`2026-12-14`, docs only; provisional/unvalidated; Stage 2+ not authorized) | Stage 1 Accepted (Docs) |
| M4 — Public MVP | ⏳ Not started | 0% |
| M5 — Post-MVP | 🔮 Deferred | N/A |
