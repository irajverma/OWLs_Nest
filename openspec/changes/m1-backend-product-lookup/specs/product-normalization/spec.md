# product-normalization Specification

## Purpose

Defines Milestone 1 deterministic product normalization across six tables, three-axis nutrition provenance, conversion tolerances, physical limits, and allergen conflict disclosure (`D-M1-02`, `D-M1-06`).

## ADDED Requirements

### Requirement: Normalized six-table persistence and provenance separation

Product normalization MUST be deterministic, MUST separate `source_name`, `value_origin`, and `data_state`, MUST classify unverified Open Food Facts nutrition values as `value_origin = 'inferred'` (`declared` reserved for verified manufacturer/packaging evidence, `derived` for deterministic derivation, `none` only when `value_numeric IS NULL`), and MUST retain raw OFF payloads and original source values.

#### Scenario: Unverified OFF nutrient is classified as inferred
- **WHEN** Open Food Facts supplies a valid nutrient without verified manufacturer or packaging declaration evidence
- **THEN** normalization records the source number with `data_state = 'known'`, `value_origin = 'inferred'`, preserved source metadata, and isolated `source_completeness_score`

### Requirement: Conservative missing-data defaults and informational state tags

Missing nutrition measurements and missing allergen tags MUST default to `data_state = 'unknown'` (`value_origin = 'none'`, `value_numeric = NULL`); `not_declared` requires explicit verified omission evidence; `not_applicable` remains deferred in M1; and OFF `states_tags` MUST only produce informational `data_quality_warnings`.

#### Scenario: Missing nutrition or incomplete OFF states_tags remain unknown
- **WHEN** an OFF product omits core nutrients, omits allergen tags, or carries `en:nutrition-facts-to-be-completed` in `states_tags`
- **THEN** omitted nutrients remain `unknown` (`value_numeric = NULL`), omitted allergens emit `('__all__', 'unknown', 'off_tag')`, and `states_tags` surface only in `data_quality_warnings`

### Requirement: Basis resolution and explicit serving boundary

Normalization MUST resolve OFF `*_100g` keys via `nutrition_data_per` (`'100ml'` → `basis = '100ml'`; `'100g'` → `basis = '100g'`), never reinterpret `*_100g` as `'serving'`, normalize actual `*_serving` keys as `'serving'` only when present, and emit a quality warning without creating assumed `100g`/`serving` rows from ambiguous `*_100g` fields when `nutrition_data_per` is `'serving'` or unrecognized.

#### Scenario: Liquid nutrition_data_per resolves to 100ml and absent serving omits serving rows
- **WHEN** `nutrition_data_per` is `'100ml'` and no `*_serving` values exist in OFF `nutriments`
- **THEN** OFF `*_100g` keys map to `basis = '100ml'` and zero `'serving'` nutrition rows are fabricated from per-`100g` values

#### Scenario: Serving nutrition_data_per with populated _100g keys avoids assumed basis
- **WHEN** `nutrition_data_per` is `'serving'` while `*_100g` fields are also populated alongside `*_serving` fields
- **THEN** only actual `*_serving` fields emit `'serving'` rows, raw `*_100g` values remain preserved in `raw_payload` without creating assumed `100g`/`100ml`/`serving` rows, and a `data_quality_warnings` entry is emitted

### Requirement: Canonical units, physical bounds, and non-negative numeric limits

Normalization MUST store `sodium` canonically in `'g'`, apply the `100 g` mass bound strictly to `'100g'` (never to `'100ml'` without density evidence), apply `1,000 kcal` / `4,184 kJ` per-`100g` as a suspicious-value warning threshold without invalidating values above it, omit universal energy ceilings on `'100ml'`/`'serving'`, and store `< 0`, unparseable, bad-unit, or `NUMERIC(12,4)`-overflow inputs as `'invalid'` with raw text preserved.

#### Scenario: Suspicious per-100g energy is preserved with a warning while negative or overflow is invalid
- **WHEN** per-`100g` energy exceeds `1,000 kcal` (`4,184 kJ`) within `NUMERIC(12,4)` bounds, OR an input is negative, unparseable, bad-unit, or exceeds `100 g` on `'100g'`
- **THEN** suspicious per-`100g` energy stays preserved with a `data_quality_warnings` entry (not marked `'invalid'`), whereas negative, unparseable, bad-unit, overflow, or `> 100 g` per-`100g` mass values emit `data_state = 'invalid'` and `value_numeric = NULL`

### Requirement: Energy and salt/sodium conversions and conflict preservation

Normalization MUST convert energy using `1 kcal = 4.184 kJ` (accepting un-suffixed `energy` only when `energy_unit` explicitly states `'kcal'` or `'kJ'`), compute `salt = sodium * 2.5` in grams, mark pairs `data_state = 'conflicting'` when differences exceed `max(41.84 kJ, 15% of larger)` or `max(0.05 g, 15% of larger)`, and derive missing counterparts only when the target key is absent without overwriting source values.

#### Scenario: Energy or salt/sodium mismatch beyond tolerance preserves conflicting source values
- **WHEN** both `energy-kcal` and `energy-kj` exist in the same basis and `|kj - kcal * 4.184| > max(41.84 kJ, 15% of larger)` (or `|salt_g - sodium_g * 2.5| > max(0.05 g, 15% of larger)`)
- **THEN** both parsed source numbers and their `'inferred'` origins are preserved with `data_state = 'conflicting'` and surfaced by downstream APIs with `value: null` and `reported_value`

### Requirement: Macro consistency tolerance

Normalization MUST enforce a `0.5 g` consistency tolerance on `sugars <= carbohydrates` and `saturated_fat <= fat` within the same basis, preserving conflicting source numbers with `data_state = 'conflicting'` when exceeded.

#### Scenario: Sugars exceeding carbohydrates beyond 0.5 g marks both conflicting
- **WHEN** `sugars` exceeds `carbohydrates` (or `saturated_fat` exceeds `fat`) by more than `0.5 g` in the same basis
- **THEN** both parsed source numbers and their origins remain preserved with `data_state = 'conflicting'`

### Requirement: Conservative allergen provenance mapping

Normalization MUST map `allergens_tags` to `contains` (`source = 'off_tag'`), `traces_tags` to `may_contain` (`source = 'off_tag'`), and `allergens_from_ingredients` to `contains` (`source = 'inferred'`), MUST keep the verified manufacturer/packaging declaration contract deferred so OFF data alone NEVER emits `declared` or `free_from`, and MUST emit `('__all__', 'unknown', 'off_tag')` when tags are absent.

#### Scenario: Missing or crowd-sourced allergen tags remain conservative
- **WHEN** OFF omits allergen tags or provides only `allergens_tags`, `allergens_from_user`, or `allergens_from_ingredients`
- **THEN** absent tags emit `('__all__', 'unknown', 'off_tag')`, ingredients emit `'inferred'`, `allergens_tags` emit `'off_tag'`, and `free_from` is never emitted without verified manufacturer evidence

### Requirement: Contradictory allergen claims preserved and explicitly disclosed

Normalization MUST retain distinct statuses in `product_allergens` (`UNIQUE (product_id, allergen_tag, status)`) and emit structured `AllergenConflict` disclosures whenever contradictory claims exist for the same `allergen_tag`, without silent precedence resolution.

#### Scenario: Contradictory allergen statuses for same tag are preserved and disclosed
- **WHEN** distinct statuses exist for the same `allergen_tag` (such as verified `declared` `free_from` alongside `contains` or `may_contain`)
- **THEN** all distinct rows remain preserved in `product_allergens` and normalization emits structured `AllergenConflict` metadata without assuming an undocumented precedence rule
