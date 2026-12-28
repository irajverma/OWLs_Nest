# public-product-scoring Specification

## Purpose

Defines public API scoring projection (`v1.0.0`, `v1.1.0`, and Wave-1 provisional `v2.0.0`), fail-closed exposure gating, frontend provisional scoring display, static methodology documentation, and side-by-side product comparison for OWL's Nest.

## Requirements

### Requirement: Public scoring exposure fails closed without computation

`Settings` enables Wave-1 provisional launch scoring by default (`off_v36_enabled=True`, `scoring_compute_enabled=True`, `scoring_public_exposure_enabled=True`, `scoring_v36_engine_version="v2.0.0"`). Whenever `scoring_compute_enabled` is `False`, public scoring exposure MUST fail closed (`effective_scoring_public_exposure == False`), `ProductLookupService` MUST return `scoring=None`, and `GET /api/v1/products/{barcode}` MUST serialize `"scoring": null` without persisting or returning computed scores.

#### Scenario: Exposure enabled while computation disabled fails closed
- **WHEN** `scoring_public_exposure_enabled` is `True` and `scoring_compute_enabled` is `False`
- **THEN** `ProductLookupService` emits `scoring=None`, persists zero `scoring_results` rows, and `GET /api/v1/products/{barcode}` returns `"scoring": null`

### Requirement: Additive nullable scoring projection isolates internal hashes and snapshots

`ProductResponse` MUST include an additive nullable `scoring` (`ProductScoringResponse | None`) field defaulted to `None`. When both `scoring_compute_enabled` and `scoring_public_exposure_enabled` are `True` and a persisted `current_scoring_result` exists, `ProductResponse.scoring` MUST expose exact score strings, grades, points, warnings, withholding reason, `missing_inputs`, `computed_at`, and the `D-015` disclaimer while excluding internal hashes, `input_snapshot`, and UUIDs.

#### Scenario: Public endpoint exposes point, interval, or withheld score without internal hashes
- **WHEN** `scoring_compute_enabled=True` and `scoring_public_exposure_enabled=True` for a scored product
- **THEN** `GET /api/v1/products/{barcode}` returns `scoring` matching `scoring_results` invariants with `Decimal` values serialized as strings and zero internal hashes or JSONB snapshots present

### Requirement: Cache-hit replay preserves zero-write guarantees for legacy unscored records

When an active cached record has `current_scoring_result_id IS NULL`, a `P2b` cache-hit lookup MUST return `"scoring": null` and MUST NOT trigger lazy scoring computation or database writes even when both `scoring_compute_enabled` and `scoring_public_exposure_enabled` are `True`.

#### Scenario: Legacy cached product without pointer returns null without lazy write
- **WHEN** an active cached record with `current_scoring_result_id IS NULL` receives a `fresh_hit` lookup under `True`/`True`
- **THEN** `GET /api/v1/products/{barcode}` returns `"scoring": null` and zero rows are inserted or updated

### Requirement: Frontend distinguishes unavailable scores, withheld gates, and intervals accurately

The product lookup UI MUST render `scoring === null` as an unavailable score without asserting that scoring is globally disabled, MUST display plain-language explanations for all `v1.x` and `v2.0.0` withholding codes (including NNS exclusion and Gate 0 classification blocks) alongside the exact machine code when `scoreable === false`, MUST present intervals transparently when `is_interval === true` (including `bounded_total_sugars_interval` and `water_zero_declared`), and MUST display the provisional non-clinical OWL disclaimer alongside a link to `/about/scoring`.

#### Scenario: Frontend renders withheld, interval, and unavailable states honestly
- **WHEN** the frontend receives `scoring === null`, a `scoreable === false` withholding code, or an `is_interval === true` range
- **THEN** `formatScoringSummary` and `NutritionScoreSection` present distinct unavailable, withheld (including explanation), or bounded interval states without extrapolating missing values

### Requirement: Side-by-side product comparison warns on basis mismatch and tolerates single-side errors

The `/compare` route MUST load both barcodes independently, preserve single-side lookup error cards when one product fails to load, and detect `100g` vs `100ml` measurement or scoring basis mismatches rather than declaring cross-basis scores directly comparable.

#### Scenario: Comparing a solid food per 100 g against a beverage per 100 ml
- **WHEN** `/compare` receives two valid products using `100g` and `100ml` primary nutrition or scoring bases
- **THEN** `buildPairwiseComparison` sets `hasBasisMismatch=true` and `scoresDirectlyComparable=false` and the UI displays an explicit measurement basis mismatch warning
