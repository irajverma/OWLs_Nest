# operational-hardening-and-backfill Specification

## Purpose

Defines M4 Stage A HTTP ingress rate limiting, production CORS validation, sanitized operational logging, Stage 5-gated offline scoring backfill tooling, and frontend metadata, JSON-LD, and global error boundaries for OWL's Nest.

## Requirements

### Requirement: Public API routes enforce bounded per-IP rate limiting with trusted-proxy isolation

The backend MUST enforce process-local sliding-window per-IP rate limiting on `/api/v1/*` routes while keeping `GET /health` exempt. Requests exceeding the limit MUST return HTTP `429` with `ErrorResponse` (`code="HTTP_RATE_LIMITED"`) and `Retry-After`. Proxy forwarding headers MUST be ignored unless the direct peer matches `trusted_proxy_networks`.

#### Scenario: Rate-limited API requests return 429 while /health remains available
- **WHEN** a client exceeds `http_rate_limit_per_minute` on `/api/v1/products/{barcode}` (with single or duplicate `X-Forwarded-For` header lines resolved via rightmost untrusted hop only when direct peer matches `trusted_proxy_networks`)
- **THEN** the API returns HTTP `429` with `code="HTTP_RATE_LIMITED"` and `Retry-After >= 1`, another client IP retains its quota within the `10000`-bucket LRU store, and `GET /health` continues returning HTTP `200`

### Requirement: Production configuration requires explicit HTTPS CORS origins

When `Settings.app_env` is `"production"`, `Settings` MUST reject empty, wildcard (`*`), `null`, or non-`https://` CORS origins at settings construction time.

#### Scenario: Insecure or wildcard production CORS configuration fails validation
- **WHEN** `app_env="production"` is configured with `*`, `null`, empty, or `http://` CORS origins
- **THEN** `Settings` raises `ValueError` before serving requests

### Requirement: Offline scoring backfill defaults to dry-run and fails closed without explicit launch or Stage 5 authorization

`ScoringBackfillService` and `python -m app.cli.scoring_backfill` MUST default to read-only `--dry-run` with zero database writes. Write execution (`--execute`) with `--confirm-stage5-approved` MUST fail closed while `STAGE5_SCIENTIFIC_APPROVAL_GRANTED` is `False`, while Wave-1 provisional launch backfill requires explicit `--execute --confirm-provisional-launch` (and optional rate-limited `--upgrade-v3-from-off`).

#### Scenario: Backfill execution fails closed unless authorized and acknowledged
- **WHEN** `run_cli_async(["--execute", "--confirm-stage5-approved"])` runs while `STAGE5_SCIENTIFIC_APPROVAL_GRANTED` is `False`, or `run_cli_async(["--execute"])` runs without confirmation
- **THEN** it exits with status `2` and persists zero `scoring_results` rows, whereas authorized runs use `Product.id` keyset pagination, skip already-scored rows, isolate `ObservationIntegrityError` failures, and follow global lock order

### Requirement: Product and comparison pages expose shareable metadata, safe JSON-LD, and root error recovery

The `/product/[barcode]` route MUST deduplicate metadata and page lookup per request with React `cache()`, filter images with `isSafeHttpUrl`, apply `robots: noindex` only on `404`/`422` lookups, and emit conservative script-escaped Schema.org `Product` / `NutritionInformation` JSON-LD. `/compare` MUST expose OpenGraph metadata and `app/global-error.tsx` MUST provide root recovery.

#### Scenario: Unsafe script content and unknown nutrients are handled safely in metadata and JSON-LD
- **WHEN** `buildProductJsonLd` and `serializeJsonLdSafe` render a product containing `"0.0000"` sodium, `"unknown"` sugars, and `</script>` in its name
- **THEN** `sodiumContent` preserves `"0.0000 g"`, `sugarContent` is omitted (never coerced to zero), and `serializeJsonLdSafe` escapes `<` and `>` as `\u003c` and `\u003e`
