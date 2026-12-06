# Tasks

Alignment note: Organized by `docs/ROADMAP.md` phases `M1-A` through `M1-E` and anchored to approved decisions `D-M1-01` through `D-M1-05` and the five `IMPORTANT` safeguards in `docs/PROJECT_STATUS.md`. `M1-Frontend` is out of scope for this change (`D-M1-05`).

## 1. M1-A: Database Schema & Migration Foundation

- [x] 1.1 Define SQLAlchemy 2 async ORM models for the six normalized tables (`products`, `product_nutrition`, `product_ingredients`, `product_allergens`, `product_source_records`, `data_provenance_log`) including `gtin14`, `refresh_claim_id`, `value_origin`, `data_state`, and DB check constraints (`value_origin = 'none'` only when `value_numeric IS NULL`, nutrition `value_numeric >= 0` for `known`/`conflicting`, `free_from` requiring `declared`, and `'in_progress'` requiring lease token + timestamp).
- [x] 1.2 Create the initial Alembic migration for the M1 schema and verify upgrade/downgrade paths against PostgreSQL.
- [x] 1.3 Add schema and constraint tests covering provenance invariants, conflict storage, and source-record preservation.

## 2. M1-B: GS1 Barcode Validation & Canonical Identity

- [ ] 2.1 Implement strict GS1 validation accepting only `8`, `12`, `13`, and `14` digit inputs with valid check digits, rejecting `9`–`11` digit and malformed inputs.
- [ ] 2.2 Interpret `8`-digit inputs strictly as EAN-8 (with UPC-E unsupported in M1), derive canonical internal `gtin14`, and preserve the original lookup barcode separately for provenance and OFF queries.
- [ ] 2.3 Add unit tests verifying valid lengths, check-digit failures, EAN-8 handling, and original-vs-GTIN-14 separation.

## 3. M1-C: Open Food Facts Client & Product Normalization

- [ ] 3.1 Implement the hardened OFF API v3 HTTP client with `10s` total (`3s` connect / `8s` read) timeouts, `2 MB` body cap, `User-Agent`, rate-limit budgeting (`15 req/min` read / `10 req/min` search), and automatic redirects disabled.
- [ ] 3.2 Implement manual per-hop redirect validation (`<= 2` hops, HTTPS, exact allowed host/bounded subdomain, expected path/port, no embedded credentials, DNS/IP-literal/private-CIDR protections enforced at transport/connection level).
- [ ] 3.3 Confirm exact numeric consistency tolerances for `energy` (`kcal`/`kJ`) and `salt`/`sodium` conflict detection with the user in `docs/DECISIONS.md` prior to finalizing normalization conflict rules.
- [ ] 3.4 Implement product, nutrition, ingredient, and allergen normalizers separating `source`, `value_origin`, and `data_state`, preserving source/conflicting numeric values, explicitly disclosing contradictory allergen claims without silent precedence resolution, computing `source_completeness_score`, and defaulting missing fields to `unknown`.
- [ ] 3.5 Add unit/mocked-HTTP tests covering redirect blocking, private-network protection, body-size overflow, provenance classification, and conflict preservation.

## 4. M1-D: Concurrency Locks, Lease Fencing & Lookup Service

- [ ] 4.1 Implement bounded process-local locking paired with PostgreSQL atomic refresh claim (`refresh_claim_id`, `45`-second lease, `30`-day TTL, `15`-minute failure cooldown).
- [ ] 4.2 Enforce fencing-token verification on every durable refresh write, explicitly set `updated_at = NOW()` on Core SQL `UPDATE` / `INSERT ... ON CONFLICT DO UPDATE` statements, and implement stale-if-error fallback response metadata.
- [ ] 4.3 Add concurrency and lease-expiry tests verifying coalesced requests, cooldown enforcement, stale fallback, and rejection of late writes with expired `refresh_claim_id`.

## 5. M1-E: Backend API Endpoints & Integration Verification

- [ ] 5.1 Expose `/api/v1` product lookup/search endpoints with Pydantic schemas surfacing provenance, `data_state`, `conflicting` value disclosure, and staleness metadata without breaking `GET /health`.
- [ ] 5.2 Run end-to-end backend test suite (`pytest`) and live PostgreSQL migration/integration verification checks across all `IMPORTANT` safeguards before syncing specs or archiving this change.
