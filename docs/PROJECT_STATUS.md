# PROJECT_STATUS.md — OWL's Nest

> **This file is updated at the end of every development session.**
> It reflects the actual verified state of the project, not planned or assumed state.
> Never update this file with unverified or assumed progress.

---

## Current State (as of 2026-12-12)

| Item | Value |
|---|---|
| **Phase** | M2 — Camera Barcode Scanning Implemented & Verified (Pending Commit) |
| **Active milestone** | M2 Stages 1–3 Verified (pending local commit; M3 Scoring Engine next, blocked on scoring formula approval) |
| **Last session date** | 2026-12-12 |
| **Last verified Git commit** | `0b37086` (`feat(frontend): complete M1-Frontend barcode lookup and product UI` — local only, not pushed, `14` ahead of `origin/main`) |
| **Branch** | `main` |
| **Uncommitted changes** | M2 Stages 1–3 (`frontend/lib/scanner*.ts`, `frontend/components/scanner/*`, `frontend/app/scan/page.tsx`, `Header.tsx`, `app/page.tsx`, `frontend/tests/scanner*.test.ts`, `frontend/scripts/run-tests.mjs`, `frontend/package*.json`, `.github/workflows/ci.yml`) and synchronized documentation (`HEAD` remains `0b37086`) |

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
| 2026-12-12 | Phase M2 (Camera Barcode Scanning) Stages 1–3 completed (`HEAD` remains `0b37086`, pending commit): `@zxing/browser@0.2.1` + CI Node `24` update, pure `lib/scanner.ts` (mandatory format metadata, `UPC-E` exclusion), session-scoped `lib/scanner-controller.ts`, `useBarcodeDetector.ts` + `BarcodeScanner.tsx` (`BarcodeDetector` primary + same-stream dynamic `@zxing/browser` fallback, explicit `"Start camera"`, `visibilitychange`/`pagehide`/unmount cleanup, manual `BarcodeEntryForm` fallback), `/scan` route, and `Header.tsx` + `app/page.tsx` navigation links | `npm test` (**53 passed, 0 failed** incl. `21` new M2 scanner/controller tests), `tsc --noEmit`, ESLint (`0` errors, `0` warnings), `next build` (`/` & `/scan` static `○`, `/product/[barcode]` partial `◐`), `/scan` HTTP & chunk-isolation scan passed (`0` `INTERNAL_API_URL` or ZXing leaks on `/`). Real-device camera/browser verification remains outstanding |

---

## In-Progress Work

| Item | Status | Notes |
|---|---|---|
| M2 — Camera Barcode Scanning (Stages 1–3) | 🟡 Implemented & verified — awaiting commit | Core scanner, lifecycle/cancellation controller, `/scan` route, navigation links, `53/53` tests, build, and bundle isolation passed; physical camera/browser testing outstanding |
| M3 — Scoring Engine v1 | ⏳ Not started | Blocked on scoring formula design & approval |

---

## Blocked / Pending Authorization

| Item | Blocked task | Resolution needed |
|---|---|---|
| M2 commit & real-device camera spot-check | Commit M2 Stages 1–3 (`HEAD` at `0b37086`) and optionally run manual camera/browser checklist | Developer review and explicit commit approval |
| Scoring algorithm formula undefined | Milestone 3 | Developer designs and approves scoring formula before M3 begins |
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
| M2 — Camera Scanning | 🟡 Implemented & verified (pending commit; device camera check outstanding) | 100% code / ⏳ device camera |
| M3 — Scoring Engine v1 | ⏳ Not started | 0% |
| M4 — Public MVP | ⏳ Not started | 0% |
| M5 — Post-MVP | 🔮 Deferred | N/A |
