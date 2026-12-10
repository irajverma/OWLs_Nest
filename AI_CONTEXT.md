# AI_CONTEXT.md — OWL's Nest

> **Read this file first at the start of every new AI development session.**
> Then read the linked documents relevant to the requested task.
> Then inspect the actual repository state and Git log before making any changes.

---

## 1. What Is This Project?

**OWL's Nest** is a global nutrition intelligence web application being built by a solo developer. The initial product is a barcode-based packaged food scanner that retrieves product data from Open Food Facts, assesses nutrition transparently, and displays ingredient and allergen information.

This is a **long-term product**. Development happens across multiple AI sessions. This file is the single source of truth for session handoff.

---

## 2. Current Project State

| Item | Value |
|---|---|
| **Current phase** | M1-Backend Phases `M1-A`, `M1-B`, `M1-C`, and `M1-D` Complete (`M1-D` Committed Locally as `f586456`; `M1-E` Pending) |
| **Last updated** | 2026-12-10 |
| **Architecture status** | M0 & M1-Backend approved (`D-M1-01`–`D-M1-06`) |
| **Implementation status** | M0 (`0196d36`), `M1-A` (`8eb07b8`), `M1-B` (`a5c2a87`), `M1-C` docs (`1c3d89c`), Stage 1 nutrition (`3ecaac9`), Stage 2 ingredients/allergens (`056ed62`), Stage 3 normalization composition (`2a1a264`), and `M1-D` lookup/concurrency orchestration (`f586456`) committed locally. `M1-D` verification passed (**194/194** backend pytest incl. **25/25** live PostgreSQL tests, **97%** coverage, Ruff, OpenSpec, `git diff --check`; independent review `PASS`). **`M1-E` has NOT started.** |
| **Active milestone** | M1-Backend (`M1-A`–`M1-D` complete; `M1-E` is the next pending phase and has not started) |
| **Next approved task** | Await explicit developer authorization to begin Phase `M1-E` (FastAPI dependency/lifespan wiring, Pydantic response schemas, and `GET /api/v1/products/{barcode}`) |

---

## 3. Repository State

| Item | Value |
|---|---|
| Local path | `A:\Money\OWL's Nest\OWLs_Nest` |
| Remote | `https://github.com/irajverma/OWLs_Nest.git` |
| Branch | `main` |
| Commits at last session | `f586456` (`feat: implement milestone 1D product lookup service` — local only, not pushed); earlier local commits: `2a1a264`, `056ed62`, `3ecaac9`, `1c3d89c`, `a5c2a87`, `153efe5`, `8eb07b8`, `60af228`, `23ab08a`, `0196d36`, `275d486` |
| Application code | M0 scaffold (`frontend/` & `backend/`), M1-A schema/migration, M1-B barcode & OFF v3 integration, M1-C product normalization, and M1-D `ProductLookupService` committed locally (no `M1-E` routes, schemas, or lifespan wiring yet) |

**Always verify the actual Git state at session start:**
```bash
git log --oneline --all
git status
```

---

## 4. Documents to Read Before Each Task Type

| Task type | Documents to read |
|---|---|
| Any implementation work | This file → `PROJECT_STATUS.md` → `ARCHITECTURE.md` → `ROADMAP.md` |
| Architecture or design decisions | This file → `ARCHITECTURE.md` → `DECISIONS.md` |
| Adding or changing a feature | This file → `PROJECT_BRIEF.md` → `ROADMAP.md` → `DECISIONS.md` |
| Reviewing progress | This file → `PROJECT_STATUS.md` → `WORK_LOG.md` |
| Debugging or fixing issues | This file → `WORK_LOG.md` → relevant architecture sections |

All documents are in `docs/`.

---

## 5. Absolute Rules — Enforce In Every Session

These rules are **non-negotiable**. They must be enforced in code, documentation, and AI behaviour:

1. **Missing nutrition data is never treated as zero.** NULL means unknown (`not_declared` requires explicit verified evidence; `not_applicable` is deferred in M1 ingestion).
2. **Nutrition values from Open Food Facts are not automatically label-verified.** Separate `source_name`, `value_origin` (`declared`, `inferred`, `derived`, `none`), `data_state` (`known`, `unknown`, `not_declared`, `not_applicable`, `invalid`, `conflicting`), and `source_completeness_score`; preserve conflicting values in DB without exposing them as trustworthy `known` API `value`s.
3. **AI must never invent nutrition facts.** AI may summarise, explain, or contextualise but must never generate or fill in nutrition numbers.
4. **Scoring results are immutable and fully reproducible.** Every `scoring_result` row stores both `engine_version` and `input_hash` (SHA-256 of the normalised nutrition input). Old rows are never overwritten or deleted.
5. **Missing allergen information is never interpreted as allergen-free.** Absent allergen info must be stored and surfaced as `unknown`, never `free_from`; `free_from` requires explicit supporting declaration.
6. **M1 scope boundaries are strict.** Product health scoring, ratings, ingredient health assessments, recommendations, camera scanning, and AI evaluation remain outside M1 (`M1-Backend` precedes `M1-Frontend`).
7. **No major decision proceeds without developer approval.** Present options, reasoning, and trade-offs. Wait for explicit approval before implementing.
8. **Never mark a task complete unless implementation and verification have actually succeeded.** Do not invent test results, deployment confirmations, or Git commits.
9. **Record failed approaches.** If an approach fails, document it in `WORK_LOG.md` before trying alternatives.

---

## 6. Technology Stack

| Layer | Technology | Status |
|---|---|---|
| Frontend framework | Next.js 16.4.6 (App Router) + React 19.3.0 + TypeScript | Approved & implemented (M0) |
| UI | Tailwind CSS v4 + shadcn/ui | Approved & implemented (M0) |
| Barcode scanning | BarcodeDetector API + `@zxing/browser` fallback | Approved (M2 planned) |
| Backend | Python 3.12 + FastAPI (0.165.0) | Approved & implemented (M0) |
| Data validation | Pydantic v2 (2.14.4) | Approved & implemented (M0) |
| ORM | SQLAlchemy 2.1.9 async (`>=2.1.0,<2.2.0`) | Approved & implemented (M0) |
| Migrations | Alembic (1.20.1 — initialised, zero migrations) | Approved & implemented (M0) |
| Database (local dev) | PostgreSQL 16 via Docker Compose (`owls_nest_db`) | Approved & verified (M0) |
| Database (production) | PostgreSQL 16 via Supabase | Approved — provisioned at deployment time |
| Product data | Open Food Facts API v3 (`/api/v3/product/{code}`) | Approved (`D-M1-01`; M1-Backend planned) |
| HTTP client | httpx (async) | Approved & installed (M0) |
| Frontend deploy | Vercel (Hobby) | Approved — deferred until deployment milestone |
| Backend deploy | TBD (Docker-based; provider compared at deployment time) | Approved — see D-010 |
| Containers | Docker + Docker Compose | Approved & implemented (M0) |
| Python linting | Ruff | Approved & passing (M0) |
| TS linting | ESLint | Approved & passing (M0) |
| Backend testing | pytest + httpx | Approved & passing (`12/12`, M0) |
| Frontend testing | `node:test` (via `frontend/scripts/run-tests.mjs` + `tsc`) | Implemented & passing (`7/7`, M0) |

Full evaluation and reasoning: [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

**Technologies explicitly excluded from initial release:** Redis, FAISS, LangChain, GraphQL, Celery, microservices, vector databases.

---

## 7. Repository Folder Structure

```
OWLs_Nest/
├── frontend/              ← Next.js 16.4.6 App Router application (M0 implemented)
├── backend/               ← FastAPI application, Dockerised (M0 implemented)
├── docs/                  ← Project documentation
├── .github/workflows/     ← CI lint & test workflow
├── docker-compose.yml     ← Local PostgreSQL 16 + FastAPI
├── AI_CONTEXT.md          ← This file
└── README.md
```

Detailed sub-structures: see `docs/ARCHITECTURE.md` sections 5 and 6.

---

## 8. Development Milestones (Summary)

| Milestone | Scope | Est. duration | Status |
|---|---|---|---|
| M0 — Foundation | Dev environment, scaffold, CI/CD | Week 1–2 | ✅ Complete (`0196d36`) |
| M1-Backend | Product data foundation, OFF v3, DB schema & API | Week 3–4 | 🟡 In Progress (`M1-A`–`M1-D` complete and committed locally; `M1-E` pending / not started) |
| M1-Frontend | Manual barcode & SSR product UI | Week 5 | ⏳ Not started (depends on M1-Backend) |
| M2 — Camera Scanning | Live barcode detection | Week 6–7 | ⏳ Not started |
| M3 — Scoring Engine v1 | Nutrition scoring + UI | Week 8–10 | ⏳ Not started |
| M4 — Public MVP | Polish, security, SEO, deploy | Week 11–14 | ⏳ Not started |
| M5 — Post-MVP | Accounts, history, personalisation | Unscheduled | 🔮 Deferred |

Full milestone details with task lists: [`docs/ROADMAP.md`](docs/ROADMAP.md).

---

## 9. Key Open Questions (Pending Developer Decision)

| # | Question | Blocking |
|---|---|---|
| Q2 | What is the first launch market? | Scoring localisation decisions |
| Q3 | What is the scoring algorithm formula for M3? | M3 implementation |
| Q4 | What is the scoring grade scale (A–E, 1–10, etc.)? | M3 implementation |
| Q5 | Will the app be a PWA from day one, or a standard web app first? | M2 scope |
| Q6 | Which backend host (Render / Railway / Fly.io) for deployment? | M4 infrastructure |

---

## 10. Session Handoff Protocol

### At the end of every meaningful session:
1. Update `docs/PROJECT_STATUS.md` — current phase, completed tasks, blockers, next task.
2. Append to `docs/WORK_LOG.md` — what was done, files changed, test results, Git commits.
3. Update `docs/ROADMAP.md` if milestone tasks changed.
4. Update this file (`AI_CONTEXT.md`) with the latest verified state (section 2).
5. Record significant prompts and outcomes in `docs/PROMPT_LOG.md`.

### At the start of every session:
1. Read this file.
2. Read the documents listed in section 4 for the task type.
3. Run `git log --oneline` and `git status`.
4. Compare docs with actual codebase.
5. Identify and report any discrepancies before proceeding.
6. Ask for clarification if a critical decision (see section 9) is unresolved and blocks the task.
