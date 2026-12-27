# OWL's Nest 🦉

> **Global nutrition intelligence — starting with a barcode scanner.**

OWL's Nest helps consumers understand packaged foods and make informed food choices. The initial product is a web-based barcode-scanning application that retrieves product data from Open Food Facts, assesses nutrition transparently, and surfaces ingredient and allergen information.

---

## Project Status

| Item | Status |
|---|---|
| Phase | Milestone 0 — Implementation Complete (Final Sign-Off Pending) |
| Architecture approval | ✅ Approved |
| Implementation started | ✅ Milestone 0 implemented and verified locally (sign-off pending) |
| Public release | ❌ Not yet |

See [`docs/PROJECT_STATUS.md`](docs/PROJECT_STATUS.md) for detailed status and verification results.

---

## Documentation

| File | Purpose |
|---|---|
| [`AI_CONTEXT.md`](AI_CONTEXT.md) | **Start here for every new AI session.** Master context file. |
| [`docs/PROJECT_BRIEF.md`](docs/PROJECT_BRIEF.md) | Product vision, objectives, scope and MVP boundaries |
| [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) | Technology stack, system design, DB schema, API structure |
| [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md) | Production deployment checklist, PostgreSQL SSL, Alembic, smoke tests & rollback |
| [`docs/ROADMAP.md`](docs/ROADMAP.md) | Milestones, tasks, dependencies and completion criteria |
| [`docs/PROJECT_STATUS.md`](docs/PROJECT_STATUS.md) | Current phase, completed work, blockers, next task |
| [`docs/DECISIONS.md`](docs/DECISIONS.md) | Technical and product decisions with reasoning |
| [`docs/WORK_LOG.md`](docs/WORK_LOG.md) | Chronological record of implementation work |
| [`docs/PROMPT_LOG.md`](docs/PROMPT_LOG.md) | Important AI prompts, outcomes and resulting decisions |

---

## Repository Structure

```
OWLs_Nest/
├── frontend/              ← Next.js 16.4.6 App Router application (M0 implemented)
├── backend/               ← FastAPI application, Dockerised (M0 implemented)
├── docs/                  ← Project documentation
├── .github/workflows/     ← CI lint & test workflow
├── docker-compose.yml     ← Local PostgreSQL 16 + FastAPI
├── AI_CONTEXT.md          ← AI session entry point
└── README.md
```

---

## Core Principles

1. Missing nutrition data is **never treated as zero**.
2. AI **never invents** nutrition facts.
3. Scoring algorithms are **versioned and reproducible**.
4. Consumer trust and **data transparency** are non-negotiable.
5. No major decision proceeds without **developer review and approval**.

---

## Technology Stack

| Layer | Technology |
|---|---|
| Frontend | Next.js 16.4.6 + React 19.3.0 + TypeScript + Tailwind CSS v4 + shadcn/ui |
| Frontend testing | `node:test` (with `tsc`, ESLint, `next build`) |
| Backend | Python 3.12 + FastAPI + Pydantic v2 |
| Database | PostgreSQL 16 (Docker Compose locally; Supabase planned for production) |
| ORM & migrations | SQLAlchemy 2.1.9 async (`>=2.1.0,<2.2.0`) + Alembic (initialised, zero migrations) |
| Product data | Open Food Facts API v2 *(M1 planned)* |
| Barcode scanning | BarcodeDetector API + `@zxing/browser` fallback *(M2 planned)* |
| Frontend deploy | Vercel *(deferred until deployment)* |
| Backend deploy | TBD — Dockerised *(provider compared at deployment time)* |

Full evaluation in [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

---

## Attribution

Product data sourced from [Open Food Facts](https://world.openfoodfacts.org/), licensed under [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/).
