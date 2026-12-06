# Proposal

## Why

OWL's Nest has completed Milestone 0 (M0) and approved the Milestone 1 backend architecture (`D-M1-01` through `D-M1-05` in `docs/DECISIONS.md`, detailed in `docs/ARCHITECTURE.md` and `docs/PROJECT_STATUS.md`). Separating `M1-Backend` into an OpenSpec change establishes verifiable behavioural requirements and phase-aligned implementation tasks before any backend implementation starts (`D-M1-05`).

## What Changes

Implement the `M1-Backend` product lookup pipeline as defined in the approved project documentation:
- Strict GS1 barcode validation, GTIN-14 internal canonicalization, and original barcode preservation (`D-M1-03`).
- Hardened Open Food Facts (OFF) API v3 client with manual per-hop redirect validation and SSRF safeguards (`D-M1-01`).
- Normalized six-table PostgreSQL product schema with source/origin/data-state separation and conflict preservation (`D-M1-02`).
- Single-process bounded locking combined with PostgreSQL `refresh_claim_id` lease fencing, TTL caching, failure cooldowns, and stale fallback (`D-M1-04`).
- Backend product lookup endpoints and verification tests aligned with `docs/ROADMAP.md` phases `M1-A` through `M1-E`.

## Capabilities

### New Capabilities
- `barcode-validation`: Validates GS1 check digits for 8, 12, 13, and 14 digit barcodes (interpreting 8-digit inputs as EAN-8 with UPC-E unsupported in M1), canonicalizes internally to GTIN-14, and preserves original submitted identifiers for external lookups.
- `open-food-facts-client`: Fetches product data from Open Food Facts API v3 with explicit timeouts, body-size limits, rate-limit rules, and per-hop manual redirect and network destination validation.
- `product-normalization`: Persists products, nutrition facts, ingredients, allergens, source records, and provenance logs across the six normalized tables while preserving conflicting and source-provided values and conservative `data_state` defaults.
- `product-lookup-cache`: Coordinates single-process locks and PostgreSQL `refresh_claim_id` lease claims (`45s` lease, `30-day` freshness TTL, `15-minute` failure cooldown, stale fallback).

### Modified Capabilities

<!-- None: Milestone 0 system-health behaviour remains unchanged. -->

## Impact

- **In Scope (`M1-Backend`):** `backend/app/`, `backend/alembic/`, and `backend/tests/` for phases `M1-A` through `M1-E` in `docs/ROADMAP.md`, incorporating the five `IMPORTANT` safeguards documented in `docs/PROJECT_STATUS.md`.
- **Out of Scope:** `M1-Frontend` (`frontend/` UI work, deferred to the follow-up `M1-Frontend` deliverable per `D-M1-05`), UPC-E recognition/expansion (`D-M1-03`), `not_applicable` nutrition classification unless backed by an explicitly approved rule (`D-M1-02`), and modifications to existing `GET /health` behaviour (`openspec/specs/system-health/spec.md`).
- **Authoritative References:** Architecture, ADR rationale, and milestone status remain governed by `AI_CONTEXT.md`, `docs/DECISIONS.md`, `docs/ARCHITECTURE.md`, `docs/PROJECT_STATUS.md`, and `docs/ROADMAP.md`.
