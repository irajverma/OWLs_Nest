# Design

## Context

This change translates the already-approved `M1-Backend` architecture (`D-M1-01` through `D-M1-05` in `docs/DECISIONS.md`) into OpenSpec specs and tasks. Full schema table definitions, OFF v3 settings, concurrency mechanisms, and implementation safeguards live authoritatively in `docs/ARCHITECTURE.md` and `docs/PROJECT_STATUS.md` and are intentionally referenced here rather than duplicated.

## Goals / Non-Goals

**Goals:**
- Deliver `M1-Backend` incrementally across `docs/ROADMAP.md` phases `M1-A` through `M1-E` while preserving all M0 behaviour.
- Enforce every approved invariant across GS1 validation, OFF redirect/DNS/socket safety, nutrition provenance (`value_origin`, `data_state`, conflict preservation), and PostgreSQL lease fencing (`refresh_claim_id`).
- Satisfy all five `IMPORTANT` safeguards listed in `docs/PROJECT_STATUS.md`.

**Non-Goals:**
- Any `M1-Frontend` pages, UI components, or browser workflows (`D-M1-05`).
- UPC-E expansion or heuristic guessing of 8-digit inputs (`D-M1-03`).
- General `not_applicable` classification heuristics for nutrition metrics in M1 (`D-M1-02`).
- Multi-worker external coordination or Redis caching (single-process concurrency model in `D-M1-04`).

## Decisions

Implementation follows the decisions already recorded in `docs/DECISIONS.md`:
- **D-M1-01:** Open Food Facts API v3 client (approved `3s` connect timeout, `8s` read timeout, `10s` overall request deadline enforced separately via `asyncio.timeout(10.0)`, and `2 MB` body cap; `max 2` manually validated HTTPS redirect hops per request attempt; `off_allow_staging=False` default gating `world.openfoodfacts.net`; process-local `15 req/min` read sliding-window fail-fast limiter raising `OFFRateLimitError` without sleeping; no search limiter in M1; `Retry-After` preserved and HTTP `429` never auto-retried).
- **D-M1-02:** Six-table schema (`products`, `product_nutrition`, `product_ingredients`, `product_allergens`, `product_source_records`, `data_provenance_log`) with separated `source`, `value_origin`, `data_state`, `value_origin = 'none'` DB constraint when `value_numeric IS NULL`, conflict preservation, and `source_completeness_score`.
- **D-M1-03:** Strict `{8, 12, 13, 14}` GS1 validation (rejecting all-zero barcodes even if Mod-10 mathematically valid), EAN-8 for 8-digit inputs, `gtin14` internal canonical key, and preserved original barcode for OFF lookups.
- **D-M1-04:** Bounded process-local locks + PostgreSQL atomic refresh claim with `refresh_claim_id` fencing (`45s` lease, `30-day` TTL, `15-minute` failure cooldown, stale fallback).
- **D-M1-05:** Backend-first M1 scope split (`M1-Backend` before `M1-Frontend`).

See `docs/ARCHITECTURE.md` and `docs/PROJECT_STATUS.md` for structural and safeguard details.

## Risks / Trade-offs

- **Unapproved numeric tolerances (Open Item for Approval):** `docs/DECISIONS.md` and `docs/ARCHITECTURE.md` approve detecting and preserving conflicting `energy` (`kcal` vs `kJ`) and `salt`/`sodium` values without overwriting source values, but exact numeric consistency tolerance thresholds are not yet recorded as an approved ADR. Those specific thresholds MUST be confirmed with the user and added to `docs/DECISIONS.md` before finalizing conversion/conflict tests in `M1-C`.
- **Approved timeout configuration (`M1-B`):** Enforce `3s` connect and `8s` read socket timeouts together with a separate `10s` overall per-attempt deadline via `asyncio.timeout(10.0)` (keeping `1` retry + `0.5s` jitter within `D-M1-04`'s `20.5s` HTTP budget). Record this explicit `3s`/`8s`/`asyncio.timeout(10.0)` note when syncing `docs/DECISIONS.md` in `M1-E`.
- **Rate-limiter lifecycle (`M1-D`):** Each independently constructed `OFFClient()` creates its own `SlidingWindowRateLimiter` unless `rate_limiter=` is injected. `M1-D` application wiring must share one process-wide `SlidingWindowRateLimiter` (or one shared `OFFClient` instance) across all incoming API requests to enforce the `15 req/min` Open Food Facts read budget.
- **DNS validation vs HTTP-client resolution gap (TOCTOU):** Pre-request async `loop.getaddrinfo(...)` checks serve strictly as defense-in-depth alongside exact/label-bounded HTTPS hostname allow-listing (`follow_redirects=False`, no IP literals/credentials, port `443`). Because `httpx`/`httpcore` performs its own TCP socket resolution afterward, pre-request DNS inspection does **not** eliminate DNS rebinding (TOCTOU) or alternate-record selection without custom `httpcore` socket/IP pinning (deferred unless explicitly required).
- **Lease expiry under slow IO:** A refresh whose processing exceeds the `45s` lease can race with a subsequent claimant unless all durable cache/product state writes verify the matching `refresh_claim_id` fencing token.
- **Contradictory allergen claims (`M1-C`):** `product_allergens` retains `UNIQUE (product_id, allergen_tag, status)` alongside `status <> 'free_from' OR source = 'declared'` so conflicting source claims are preserved rather than discarded. `M1-C` must implement explicit conflict representation and disclosure without silently resolving contradictions or presenting them as unqualified conclusions; no precedence policy is defined yet.
- **Core SQL `updated_at` (`M1-D`):** `updated_at` relies on Python ORM `onupdate=func.now()`, so every Core SQL `UPDATE` and `INSERT ... ON CONFLICT DO UPDATE` statement in `M1-C`/`M1-D` must explicitly set `updated_at = NOW()`.
- **Provenance log immutability (`Future Hardening`):** `data_provenance_log` enforces append-only behaviour by application/test discipline in MVP (`ON DELETE SET NULL` preserves rows on product deletion); database-level triggers or restricted DB role permissions remain deferred as future hardening.
