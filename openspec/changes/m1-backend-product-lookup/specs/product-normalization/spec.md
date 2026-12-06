# product-normalization Specification

## Purpose

Defines Milestone 1 six-table product persistence, separated nutrition provenance and data states, conflict preservation, and conservative missing-data semantics (`D-M1-02`).

## ADDED Requirements

### Requirement: Normalized six-table persistence and provenance separation

Product normalization MUST persist structured records across the six approved tables (`products`, `product_nutrition`, `product_ingredients`, `product_allergens`, `product_source_records`, and `data_provenance_log`) while separating `source`, `value_origin`, and `data_state` and enforcing at the database level that `value_origin = 'none'` is valid only when `value_numeric IS NULL`.

#### Scenario: Unverified OFF nutrient is not mislabeled as package-declared
- **WHEN** Open Food Facts supplies a nutrient value without explicit evidence of on-package label declaration
- **THEN** persistence records the source value without classifying `value_origin` as `declared` (using `inferred` when declaration evidence cannot be established) alongside preserved source metadata and `source_completeness_score`

### Requirement: Conservative missing-data and allergen defaults

Missing nutrition measurements and missing allergen tags MUST default to `data_state = 'unknown'`; `not_declared` MUST be recorded only when explicit non-declaration evidence exists; and `not_applicable` MUST remain deferred in M1 unless an explicitly approved product/basis rule proves the measurement genuinely cannot apply.

#### Scenario: Missing OFF allergen tags or nutrients remain unknown
- **WHEN** an Open Food Facts product record omits allergen tags or a nutrient field
- **THEN** the stored state defaults to `unknown` (with `value_origin = 'none'` when numeric value is null) rather than assuming `not_declared` or `not_applicable`

### Requirement: Conflict preservation for energy and salt/sodium conversions

The normalization pipeline MUST NOT overwrite source-provided numeric values with derived values and MUST preserve conflicting source-provided numeric values and their origins alongside a `conflicting` state rather than nulling them out; downstream API responses MUST surface conflicting values distinctly without presenting them as trustworthy `known` values.

#### Scenario: Conflicting source energy or salt/sodium pair is preserved
- **WHEN** source nutrition records provide both `kcal` and `kJ` (or both `salt` and `sodium`) values whose converted values diverge beyond the approved consistency tolerance (exact numeric tolerance values pending explicit approval in `docs/DECISIONS.md`)
- **THEN** both parsed source numeric values and their origins are preserved, marked with `data_state = 'conflicting'`, and communicated via the API as conflicting rather than trustworthy known data

### Requirement: Contradictory allergen claims preserved and explicitly disclosed

`product_allergens` MUST retain `UNIQUE (product_id, allergen_tag, status)` and enforce `status <> 'free_from' OR source = 'declared'`; when conflicting statuses exist for the same allergen tag, normalization (`M1-C`) MUST preserve them without silently resolving contradictions and MUST disclose the conflict rather than presenting contradictory claims as an unqualified conclusion.

#### Scenario: Contradictory allergen statuses for same tag are preserved and disclosed
- **WHEN** source inputs yield distinct statuses for the same `allergen_tag` (such as a declared `free_from` claim alongside `contains` or `may_contain`)
- **THEN** distinct status rows are preserved rather than silently overwritten, and downstream normalization (`M1-C`) surfaces the conflict explicitly without assuming an undocumented precedence rule
