# Tasks

Alignment note: Organized by `docs/ROADMAP.md` phases `M1-A` through `M1-E` and anchored to approved decisions `D-M1-01` through `D-M1-05` and the five `IMPORTANT` safeguards in `docs/PROJECT_STATUS.md`. `M1-Frontend` is out of scope for this change (`D-M1-05`).

## 1. M1-A: Database Schema & Migration Foundation

- [x] 1.1 Define SQLAlchemy 2 async ORM models for the six normalized tables (`products`, `product_nutrition`, `product_ingredients`, `product_allergens`, `product_source_records`, `data_provenance_log`) including `gtin14`, `refresh_claim_id`, `value_origin`, `data_state`, and DB check constraints (`value_origin = 'none'` only when `value_numeric IS NULL`, nutrition `value_numeric >= 0` for `known`/`conflicting`, `free_from` requiring `declared`, and `'in_progress'` requiring lease token + timestamp).
- [x] 1.2 Create the initial Alembic migration for the M1 schema and verify upgrade/downgrade paths against PostgreSQL.
- [x] 1.3 Add schema and constraint tests covering provenance invariants, conflict storage, and source-record preservation.

## 2. M1-B: Barcode Validation & Open Food Facts API v3 Integration

- [x] 2.1 Implement strict GS1 barcode validation (`services/barcode.py`) accepting only `8`, `12`, `13`, and `14` digit numeric inputs with valid Mod-10 check digits, rejecting `9`–`11` digit inputs, malformed inputs, and all-zero barcodes even when mathematically check-digit valid.
- [x] 2.2 Interpret `8`-digit inputs strictly as `EAN_8` (with UPC-E unsupported in M1), derive canonical internal `gtin14`, and preserve the original unpadded lookup barcode separately for provenance and OFF requests.
- [x] 2.3 Implement the hardened OFF API v3 HTTP client (`integrations/open_food_facts/client.py`) enforcing `3s` connect timeout, `8s` read timeout, and a separate `10s` overall request deadline via `asyncio.timeout(10.0)`, `2 MB` streaming response body cap, `User-Agent`, `off_allow_staging: bool = False` gating for `world.openfoodfacts.net`, a process-local `15 req/min` read sliding-window limiter failing fast with `OFFRateLimitError` (no search limiter in M1), `Retry-After` preservation without retrying `HTTP 429`, max `1` retry on timeout/`502`/`503`/`504` only, and `follow_redirects=False` (`<= 2` hops per attempt, HTTPS, port `443`, exact/bounded host allow-list, expected `/api/v3` product path, no URL credentials, IP-literal rejection, and non-blocking `loop.getaddrinfo` defense-in-depth check).
- [x] 2.4 Implement isolated OFF API v3 response schemas, envelope mapper, and explicit exception hierarchy (`integrations/open_food_facts/{schemas,mapper,exceptions}.py`) handling `success`/`success_with_warnings`/`success_with_errors`/`failure`, `to_gtin14(product.code) == expected_gtin14` verification, and non-food separation.
- [x] 2.5 Add offline unit and `httpx.MockTransport` tests covering valid GS1 lengths, check-digit and all-zero rejections, EAN-8 and GTIN-14 separation, OFF envelopes, `Retry-After` / `429` no-retry / sliding-window fail-fast rate limiting, transient-only retry, redirect blocking (`<= 2` hops per attempt), `2 MB` body cap, and mocked DNS private-IP defense-in-depth checks.

## 3. M1-C: Product Normalization & Domain Processors

- [x] 3.1 Confirm exact numeric consistency tolerances for `energy` (`kcal`/`kJ`) and `salt`/`sodium` conflict detection with the user in `docs/DECISIONS.md` (`D-M1-06`) prior to finalizing normalization conflict rules.
- [x] 3.2 Implement pure deterministic product, nutrition, ingredient, and allergen normalizers (`nutrition_processor.py`, `ingredient_processor.py`, `allergen_processor.py`, `normalisation.py`) enforcing `D-M1-06` (`inferred` default and never emitting `declared` or `free_from` solely from OFF data, `1 kcal = 4.184 kJ` / `max(41.84 kJ, 15%)`, `sodium` in `g` / `salt = sodium * 2.5` / `max(0.05 g, 15%)`, `0.5 g` macro tolerance, `100g`-only mass cap, `1,000 kcal` / `4,184 kJ` per-`100g` suspicious-energy warning without auto-invalidating and no universal energy ceiling on `100ml`/`serving`, `nutrition_data_per` resolution avoiding assumed `100g`/`serving` rows when `"serving"` also has `*_100g`, `states_tags` warnings only, `AllergenConflict` disclosures without silent precedence resolution, isolated `source_completeness_score`, and `unknown` defaults).
- [x] 3.3 Add parameterized offline unit tests verifying provenance classification, guarded energy and salt/sodium conversions, tolerance boundaries, `100g`/`100ml`/`serving` basis handling, suspicious per-`100g` energy warnings, nutrition conflict preservation, raw/parsed ingredient handling, and conservative allergen `unknown`/`AllergenConflict` behaviour (including zero `declared`/`free_from` emission from OFF data).

## 4. M1-D: Concurrency Locks, Lease Fencing & Lookup Service

- [x] 4.1 Implement bounded process-local locking paired with PostgreSQL atomic refresh claim (`refresh_claim_id`, `45`-second lease, `30`-day TTL, `15`-minute failure cooldown), accepting an injected shared `OFFClient` (and shared `SlidingWindowRateLimiter`) in `ProductLookupService` to enforce the `15 req/min` OFF read budget (FastAPI `app/dependencies.py` and `app/main.py` lifespan request wiring belongs to `5.1` M1-E).
- [x] 4.2 Enforce fencing-token verification on every durable refresh write, explicitly set `updated_at = NOW()` on Core SQL `UPDATE` / `INSERT ... ON CONFLICT DO UPDATE` statements, and implement stale-if-error fallback response metadata.
- [x] 4.3 Add concurrency and lease-expiry tests verifying coalesced requests, cooldown enforcement, stale fallback, and rejection of late writes with expired `refresh_claim_id`.

## 5. M1-E: Backend API Endpoints & Integration Verification

- [x] 5.1 Expose `GET /api/v1/products/{barcode}` barcode lookup endpoint (no search endpoint in M1) wired through app-scoped FastAPI lifespan (`OFFClient`, `SlidingWindowRateLimiter`, `KeyedLockRegistry`, `ProductLookupService` with fault-tolerant shutdown disposal) and strict Pydantic v2 schemas surfacing provenance, `data_state`, `conflicting` value disclosure, basis-qualified `missing_fields`, `Decimal` JSON strings, sanitized `ErrorResponse` mapping (`422`/`404`/`502`/`503`/`500`), and staleness metadata without breaking `GET /health` or exposing raw OFF payloads/internal IDs.
- [x] 5.2 Run end-to-end backend test suite (`pytest`) and live PostgreSQL migration/integration verification checks across all `IMPORTANT` safeguards (`220/220` passing incl. `28` live PostgreSQL tests), record final decisions in `docs/DECISIONS.md`, and synchronize tracking documentation before archival.
