# SCORING_METHODOLOGY_V2.md — OWL's Nest `v2.0.0` Infrastructure Specification

> **Document Status:** **PROVISIONAL ENGINEERING INFRASTRUCTURE (`Phase 1 + Phase 2A`, `2026-12-28`).**
> **Scientific & Approval Status:** **ZERO ACTIVE APPROVED PROFILES.** Production default constants (`DEFAULT_PROFILE_REGISTRY_V2` and `DEFAULT_CATEGORY_REGISTRY_V2`) contain **no** scientifically approved `v2.0.0` profiles until independent Phase 2B nutrition-expert sign-off (`D-024`).
> **Immutable Baselines Preserved:** [`SCORING_METHODOLOGY_V1.md`](SCORING_METHODOLOGY_V1.md) (`v1.0.0`, OFF `v3`) and [`SCORING_METHODOLOGY_V1_1.md`](SCORING_METHODOLOGY_V1_1.md) (`v1.1.0`, OFF `v3.6`) remain untouched and frozen.

---

## 1. Architecture Separation: Infrastructure vs. Scientific Calibration

1. **Generic `ScoreEngineV2` Mechanics (`v2.py`):** Implements one universal `Decimal` `0–100` formula (`ROUND_HALF_UP`), ordered `Gate 0` $\rightarrow$ `Gate 5` evaluation, parameterized `ProfileThresholdSpec` tiers, protein caps, interval-width limits, and `obs-v2` verification—without hardcoding nutrient thresholds, protein caps, or grade cutoffs inside engine code.
2. **Controlled Category Registry (`registry_v2.py`):** Enforces explicit lifecycle governance (`draft`, `scientific_review`, `policy_excluded`, `approved`, `deprecated`). Only `status == "approved"` human-edible entries referencing an `approved` `ProfileThresholdSpec` can score.
3. **Production Default Safety Invariant:** `DEFAULT_PROFILE_REGISTRY_V2` contains `0` profiles and `DEFAULT_CATEGORY_REGISTRY_V2.approved_categories()` is empty (`()`), ensuring default `ScoreEngineV2` calls always fail closed (`scoreable = False`).
4. **Isolated Synthetic Test Profiles:** Synthetic `ProfileThresholdSpec` and `CategoryRegistrySnapshot` objects are permitted exclusively inside isolated unit tests (`tests/test_scoring_*.py`).

---

## 2. `Gate 0` Product Safety Classifier (`classifier.py`, `taxonomy_v2.py`)

`Gate 0` runs strictly before profile routing and resolves every input to one mutually exclusive domain (`ProductDomain`):
- `"human_edible"`
- `"animal_pet_food"`
- `"non_food"`
- `"uncertain_unclassified"`

### Key Rules
- **Domain Fidelity:** Human-consumable policy exclusions (`en:spices`, `en:herbs`, `en:seasonings`, `en:baby-foods`, `en:infant-formulas`, `en:medical-foods`, `en:alcoholic-beverages`, `en:meal-kits`) classify as `"human_edible"` at `Gate 0` and fail closed inside `registry_v2.py` (`excluded_human_category`), never mislabeled as `"non_food"`.
- **Fail-Closed Specificity:** Clean `product_type == "food"` envelopes with missing, malformed, empty, or broad-root-only (`["en:Food"]`, `["en:foods"]`, `["en:snacks"]`, `["fr:aliments"]`) categories resolve strictly to `"uncertain_unclassified"`.
- **Case & Unicode Normalization + Bounded Text Vetoes:** Tags across `categories_tags` and all `tags_sources.categories` buckets undergo NFKC + `.casefold()` normalization. Phrase checks use bounded multi-word warning/target phrases only, preserving culinary homonyms (`"Hot Dog"`, `"Coconut Milk"`, `"Cat's Tongue"`).
- **Documented Limitation:** Multilingual veto tags and bounded phrase checks do **not** guarantee `100%` recall on crowdsourced records lacking tags or mislabeled under generic food tags; safety rests on fail-closed withholding whenever evidence is missing, broad-only, or contradictory.

---

## 3. Unit-Safe `v3.6` Input Handling (`adapter_v2.py`)

- Enforces pre-gate `obs-v2` 3-way verification (`verify_v36_observation_integrity`).
- Supports explicit unit-safe scaling from raw `packaging`/`manufacturer` serving `input_sets` only when active-basis facts are absent, `per == "serving"`, `preparation == "as_sold"`, `per_unit` dimensionally matches `required_basis` (`g` for `100g`, `ml` for `100ml`), `per_quantity > 0`, modifiers are absent, and scaled nutrients do not conflict internally or with `aggregated_set`.

---

## 4. Pending Scientific & Rollout Gates

All of the following remain **unapproved and inactive** pending Phase 2B independent nutrition-expert review, Phase 3 (`0005` + wiring), and Phase 4 staged rollout:
- Category provenance admission for `"packaging"` and `"manufacturer"`.
- Bounded `[0, total_sugars]` sensitivity intervals (`<= 10.00`-point cap).
- Plain & mineral drinking water scoring (`80.00` vs `100.00`, sodium thresholds).
- Existing `v1` nutrient threshold validation & corpus calibration vectors.
- Seasoning/spice exclusions and future category profile thresholds.
