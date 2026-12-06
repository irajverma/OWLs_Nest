# PROJECT_STATUS.md — OWL's Nest

> **This file is updated at the end of every development session.**
> It reflects the actual verified state of the project, not planned or assumed state.
> Never update this file with unverified or assumed progress.

---

## Current State (as of 2026-12-05)

| Item | Value |
|---|---|
| **Phase** | Milestone 0 Complete (`0196d36`) — M1-Backend Architecture Approved (Docs Aligned) |
| **Active milestone** | M1-Backend (`⏳ Approved for planning & docs — implementation NOT started`) |
| **Last session date** | 2026-12-05 |
| **Last verified Git commit** | `0196d36` (`chore: complete milestone 0 foundation` — local only, not pushed) |
| **Branch** | `main` |
| **Uncommitted changes** | Documentation-only alignment for approved M1 decisions (`D-M1-01`–`D-M1-05`) |

---

## Completed Work

| Date | Work completed | Verification |
|---|---|---|
| 2026-11-26 | Architecture evaluated, revised, and approved (`docs/ARCHITECTURE.md`, `docs/DECISIONS.md`) | Approved by developer |
| 2026-11-26 | Repository documentation and AI memory system created | Files present in `docs/` and root |
| 2026-11-26 – 2026-12-03 | Milestone 0 foundation implemented and locally committed (`0196d36`): FastAPI + `/health`, Next.js 16.4.6 + React 19.3.0, SQLAlchemy 2.1.9 (`>=2.1.0,<2.2.0`), Alembic 1.20.1 (0 migrations), Docker Compose PostgreSQL 16, CI | Backend: Ruff (`check` + `format --check`) passed, `pytest -v` **12/12 passed** (incl. live PostgreSQL 16). Frontend: ESLint, `tsc --noEmit`, `7/7` `node:test`, `next build` passed; browser `Connected (200 OK)` verified |
| 2026-12-05 | Milestone 1 technical research, architecture review (0 blockers, 5 important safeguards), and decisions `D-M1-01`–`D-M1-05` approved & documented | Docs aligned across `DECISIONS.md`, `ARCHITECTURE.md`, `ROADMAP.md`, `AI_CONTEXT.md`, `PROJECT_STATUS.md`, `WORK_LOG.md`, `PROMPT_LOG.md`; zero code/migrations modified |

---

## In-Progress Work

| Item | Status | Notes |
|---|---|---|
| Milestone 1 Documentation Alignment | ✅ Complete | Approved decisions `D-M1-01`–`D-M1-05` recorded |
| M1-Backend Implementation (`M1-A`–`M1-E`) | ⏳ Not started | Awaiting explicit developer authorization to begin `M1-A` |

---

## Blocked / Pending Authorization

| Item | Blocked task | Resolution needed |
|---|---|---|
| Explicit M1-A authorization | Phase M1-A (ORM models + `0001_m1_product_foundation` migration) | Developer reviews updated docs and authorizes starting `M1-A` |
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
| M1-Backend — Product Data Foundation | ⏳ Approved (not started) | 0% |
| M1-Frontend — Manual Barcode & Product UI | ⏳ Not started (depends on M1-Backend) | 0% |
| M2 — Camera Scanning | ⏳ Not started | 0% |
| M3 — Scoring Engine v1 | ⏳ Not started | 0% |
| M4 — Public MVP | ⏳ Not started | 0% |
| M5 — Post-MVP | 🔮 Deferred | N/A |
