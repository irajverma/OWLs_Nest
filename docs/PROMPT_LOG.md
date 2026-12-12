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
