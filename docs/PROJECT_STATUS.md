# PROJECT_STATUS.md — OWL's Nest

> **This file is updated at the end of every development session.**
> It reflects the actual verified state of the project, not planned or assumed state.
> Never update this file with unverified or assumed progress.

---

## Current State (as of 2026-12-11)

| Item | Value |
|---|---|
| **Phase** | M1-Backend Complete (`M1-A`–`M1-E` implemented & verified; `M1-E` pending commit) |
| **Active milestone** | M1-Backend complete pending `M1-E` commit (`M1-Frontend` NOT started) |
| **Last session date** | 2026-12-11 |
| **Last verified Git commit** | `d14b3f9` (`docs: record milestone 1D completion and verification` — local only, not pushed) |
| **Branch** | `main` |
| **Uncommitted changes** | Approved `M1-E` implementation, schemas, tests (`schemas/`, `api/v1/products.py`, `api/v1/router.py`, `dependencies.py`, `main.py`, `tests/test_product_schemas.py`, `tests/test_products_api.py`, `tests/test_products_integration_db.py`), and synchronized documentation/OpenSpec tasks (`HEAD` remains `d14b3f9`) |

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
| 2026-12-11 | Phase M1-E Stages 1–3 completed (`HEAD` remains `d14b3f9`, pending commit): strict Pydantic v2 `schemas/` (`ProductResponse`, `ErrorResponse`), `GET /api/v1/products/{barcode}` with `422`/`404`/`502`/`503` sanitization & `Retry-After` preservation, FastAPI `lifespan` shared `OFFClient`/`ProductLookupService` + resilient cleanup, unit/API/PostgreSQL integration tests | Independent review: **PASS**. Full suite: **220 passed, 0 failed, 0 skipped** (incl. **28** live PostgreSQL tests; **97%** total coverage, **100%** on `schemas/*`, `products.py`, `router.py`, `main.py`); Ruff (`check` + `format --check`), OpenAPI inspection, `openspec validate --all`, `git diff --check` passed |

---

## In-Progress Work

| Item | Status | Notes |
|---|---|---|
| M1-E Commit & Verification Wrap-Up | ✅ Verified (`PASS`) — awaiting commit | `M1-E` implementation, PostgreSQL integration tests, independent review, and docs sync complete locally; awaiting explicit commit approval |
| M1-Frontend Manual Barcode & Product UI | ⏳ Not started | Next milestone after `M1-E` commit; depends on finalized `GET /api/v1/products/{barcode}` contract |

---

## Blocked / Pending Authorization

| Item | Blocked task | Resolution needed |
|---|---|---|
| M1-E commit & M1-Frontend authorization | Commit `M1-E` locally (`HEAD` at `d14b3f9`) and start `M1-Frontend` | Developer approval to commit `M1-E` and authorize `M1-Frontend` |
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
| M1-Backend — `M1-E` API & Integration | ✅ Complete (verified, pending commit) | 100% |
| M1-Frontend — Manual Barcode & Product UI | ⏳ Not started (depends on M1-Backend) | 0% |
| M2 — Camera Scanning | ⏳ Not started | 0% |
| M3 — Scoring Engine v1 | ⏳ Not started | 0% |
| M4 — Public MVP | ⏳ Not started | 0% |
| M5 — Post-MVP | 🔮 Deferred | N/A |
