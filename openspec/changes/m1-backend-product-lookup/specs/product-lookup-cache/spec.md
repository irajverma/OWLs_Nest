# product-lookup-cache Specification

## Purpose

Defines Milestone 1 single-process concurrency control, PostgreSQL atomic lease fencing, freshness TTL, failure cooldown, and stale-if-error lookup fallback (`D-M1-04`).

## ADDED Requirements

### Requirement: Single-process bounded lock paired with PostgreSQL fenced refresh lease

Product refreshes MUST coordinate concurrent in-process lookups via bounded process-local locks and coordinate durable refresh ownership via an atomic PostgreSQL claim (`refresh_claim_id` fencing token) with a `45`-second lease duration, rejecting cache/product state commits whose fencing token no longer matches the active database claim.

#### Scenario: Concurrent cache-miss requests coalesce and stale late writers are fenced
- **WHEN** multiple requests miss or refresh the same `gtin14` simultaneously, or a slow refresh completes after its `45`-second lease has expired and another worker claimed a new `refresh_claim_id`
- **THEN** in-flight local requests share work under bounded locking and any write carrying the superseded `refresh_claim_id` fails to overwrite newer state

### Requirement: Freshness TTL, upstream failure cooldown, and stale fallback

Cached products MUST use a `30`-day freshness TTL, enforce a `15`-minute cooldown after upstream refresh failure before re-attempting Open Food Facts, and serve stale cached product data with staleness/provenance indicators when upstream refresh fails and cached data exists.

#### Scenario: Upstream error during stale refresh serves stale data and enters cooldown
- **WHEN** a stale cached product triggers an Open Food Facts refresh that fails upstream
- **THEN** a `15`-minute failure cooldown is recorded and the API returns the stale cached product marked accordingly rather than discarding existing data
