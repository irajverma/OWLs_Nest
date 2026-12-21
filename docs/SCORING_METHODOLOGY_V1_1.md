# SCORING_METHODOLOGY_V1_1.md — OWL's Nest Stage 3B (`v1.1.0`) Methodology Addendum

> **Document status:** Formally **APPROVED (`2026-12-22`)** as the authoritative Stage 3B (`v1.1.0`) methodology addendum and design baseline (recorded alongside **`D-021`** in [`DECISIONS.md`](DECISIONS.md)).
> **Implementation status:** **Not Started — Not Authorized.** This document specifies future Stage 3B requirements only; no Stage 3B code, migration `0004`, config changes (`scoring_compute_enabled`), or runtime scoring behavior exists yet.
> **Frozen Baseline Preservation:** [`SCORING_METHODOLOGY_V1.md`](SCORING_METHODOLOGY_V1.md) (`v1.0.0`) and the committed Stage 2 engine (`f9657a6`: `TAXONOMY_HASH = 7c2bc4e5a2324f03bfc3f316bc9a019db3b949d336d008d8ddce4132cdb2dd81`, `TAG_SOURCE_RULE_HASH = 256b38ae05b644aaf063c8b8b4abcc0e2f19360755354587ddbfae5f6774ced4`, 23 reference vectors) remain untouched and immutable.

---

## 1. Purpose, Scope & Source-Version Routing

`v1.1.0` connects verified Open Food Facts API `/api/v3.6/` observations (`obs-v2`, Phase 1A–1C / Proposal B) to OWL's Nest's conservative nutrition scoring pipeline without altering legacy OFF `/api/v3/` semantics or weakening any `D-020` provenance/safety rule.

### 1.1 Strict Source-Version Dispatch
Every persisted or freshly fetched source snapshot routes deterministically by `source_api_version`:

| `source_api_version` | Target Scoring Engine | Legacy `nutriments` Fallback? | Behavior |
|---|---|---|---|
| `"v3"` | Frozen `ScoreEngineV1` (`"v1.0.0"`) | Uses legacy `v3` path only | Preserves frozen `v1.0.0` behavior unchanged |
| `"v3.6"` | `ScoreEngineV1_1` (`"v1.1.0"`) | **Zero `v1.1.0` legacy `v3` compatibility branch** | Reads verified `obs-v2` observations, reconciled canonical `ProductNutrition` projections, and `raw_payload` category/envelope metadata |
| Any other / unknown value | Rejected | Forbidden | Fails closed before scoring |

---

## 2. Provenance & Nutrition Eligibility Policy (`D-020` Preserved)

### 2.1 Approved `v3.6` Nutrition Observation Eligibility (Gate 4)
Aligned with [`backend/app/services/nutrition_v36.py`](../backend/app/services/nutrition_v36.py) (`_KNOWN_SOURCE_CLASSES`, `_ELIGIBLE_SOURCE_CLASSES`, `_value_origin_for_source`):
- **Eligible nutrition observation source classes:** `packaging` and `manufacturer` (`_ELIGIBLE_SOURCE_CLASSES = {"packaging", "manufacturer"}`).
  - `packaging` → canonical `value_origin = "declared"`
  - `manufacturer` → canonical `value_origin = "inferred"`
- **Independent observation eligibility checks:** Both `packaging` and `manufacturer` observations remain independently subject to `preparation == "as_sold"`, canonical nutrient slot mapping, `basis == active_basis` (`"100g"` or `"100ml"`), canonical unit normalization (`kg -> g` via exact `Decimal`, per-nutrient `source_per`), `modifier is None`, finite non-negative `Decimal` validation, and canonical conflict precedence (`packaging` priority `0`, `manufacturer` priority `1`; intra-class divergence or cross-key mismatches still become `conflicting`).
- **Policy-excluded nutrition observation classes (preserved for audit only; never scoreable):** `estimate`, `rules`, `ml`, `absent`, `malformed`, `unknown`, any modified observation (`~`, `<`, `>`), `data_state in ("conflicting", "invalid", "unknown", "not_declared", "not_applicable")`, and non-matching basis (`"serving"`, `"unsupported"`).

### 2.2 Strict Category Provenance Allowlist (Gate 3)
Aligned with [`D-020`](DECISIONS.md):
- **Allowlisted category source classes:** `{"user", "packager", "category_properties"}` ONLY.
- **Recognized non-allowlisted category source classes:** `{"manufacturer", "packaging", "rules", "ml"}`.
- **Non-equivalence invariant:** Neither recognition of `"manufacturer"` in `tags_sources.categories` nor `value_origin` (`"declared"` vs `"inferred"`) on nutrition rows grants category scoring eligibility.
- **Unknown category source key invariant:** Any key outside the 7 recognized classes is never silently discarded and triggers deterministic Gate 3 withholding (`unknown_category_provenance_source`), after Gate 2 universal exclusions execute independently.

---

## 3. Exact Five-Gate Evaluation Precedence & Withholding Reasons

### 3.1 `v1.1.0` `WithholdingReason` Vocabulary
All 21 frozen `v1.0.0` `WithholdingReason` literals remain unchanged (`unsupported_product_type`, `unsupported_source_schema_version`, `malformed_categories_tags`, `missing_categories_tags`, `missing_or_invalid_nutriments`, `out_of_profile_coverage`, `ambiguous_category`, `invalid_or_conflicting_required_nutrient`, `not_applicable_required_nutrient`, `conflicting_or_invalid_total_sugars`, `invalid_or_conflicting_positive_nutrient`, `not_applicable_positive_nutrient`, `ineligible_value_origin`, `mismatched_nutrient_basis`, `unsupported_nutrient_unit`, `ineligible_numeric_value`, `ineligible_derived_nutrient`, `missing_required_negative_nutrient`, `missing_or_ineligible_added_sugars`, `added_sugars_exceeds_total_sugars`, `withheld_insufficient_positive_data`), with three `v1.1.0` additions:
1. `missing_or_invalid_v36_nutrition`
2. `unsupported_nutrition_preparation`
3. `unknown_category_provenance_source`

### 3.2 Ordered Gate 1 → Gate 2 → Gate 3 → Gate 4 → Gate 5 Evaluation
Evaluation executes strictly in order and stops at the first failing gate/step:

1. **Gate 1 — Pre-Gate Observation Integrity, Structural, Schema, `v3.6` Nutrition Container & Preparation Validation:**
   - **Pre-Gate Observation Integrity Verification (Raises `ObservationIntegrityError` BEFORE scoring persistence; never converted into a withholding row):** Enforces the 5-case integrity contract in Section 4.1.
   - `(1a)` **Product Type:** `raw_payload` and `raw_payload["product"]` are `Mapping`s and exact built-in string `type(raw_pt) is str and raw_pt == "food"` → else `unsupported_product_type`.
   - `(1b)` **Strict Schema Version:** Exact built-in integer `type(raw_sv) is int and raw_sv == 1004` (rejecting `bool`, `str`, `float`, `Enum`/subclasses, `None`, missing key, `!= 1004`) → else `unsupported_source_schema_version`.
   - `(1c)` **Structural `categories_tags` Check:** Must be `list`/`tuple` of non-empty trimmed strings → non-sequence/bad item withholds `malformed_categories_tags`; empty/missing withholds `missing_categories_tags`.
   - `(1d)` **`v3.6` Nutrition Container Structure:** `raw_payload["product"]["nutrition"]` must be a `Mapping` with a well-formed `aggregated_set` `Mapping` containing a `nutrients` `Mapping` without aggregate-container corruption → else `missing_or_invalid_v36_nutrition`.
   - `(1e)` **Nutrition Preparation:** `aggregated_set.preparation` must equal `"as_sold"` → `"prepared"`, `"unknown"`, or unsupported/missing values withhold `unsupported_nutrition_preparation` (checked **before** Gate 2 exclusions).

2. **Gate 2 — Universal Category Exclusion Checks ONLY:**
   - Collects canonicalized tags from `normalized_categories_tags` and every parseable `tags_sources.categories` bucket (allowlisted, non-allowlisted, and unknown).
   - Evaluates **only** exact membership in `EXCLUSION_TAGS` → any match withholds `out_of_profile_coverage`.
   - **Prohibition:** Gate 2 does **not** perform profile mapping, profile ambiguity checks, or category-provenance allowlist checks.

3. **Gate 3 — Category Provenance Classification, Unknown-Source Rejection, Allowlist & Profile/Basis Resolution:**
   - Inspects `tags_sources.categories`:
     - Any unrecognized key outside `{"user", "packager", "category_properties", "manufacturer", "packaging", "rules", "ml"}` → fails closed immediately with `unknown_category_provenance_source`.
     - Malformed/absent/empty `tags_sources`, non-allowlisted-only provenance, zero allowlist matches against `SOLID_ALLOWLIST_TAGS` / `BEVERAGE_ALLOWLIST_TAGS`, solid + beverage dual conflict, OR zero canonical `product_nutrition` rows on resolved `active_basis` (`"100g"` or `"100ml"`) → withholds `ambiguous_category`.
     - Clean single-profile allowlist resolution with `>= 1` nutrition row on `active_basis` advances to Gate 4.

4. **Gate 4 — Nutrient Eligibility, Normalization, Conflicts, Units & Completeness (`active_basis`):**
   - Evaluates canonical `ProductNutrition` rows backed by verified `obs-v2` observations on `active_basis`, admitting both eligible `packaging` (`value_origin="declared"`) and `manufacturer` (`value_origin="inferred"`) rows while preserving all `estimate`/`rules`/`ml`/modifier/conflict/basis exclusions from Section 2.1:
     - **4a:** Required negative nutrients (`added_sugars`, `energy_kj`, `saturated_fat`, `sodium`) `invalid`/`conflicting` → `invalid_or_conflicting_required_nutrient`; `not_applicable` → `not_applicable_required_nutrient`.
     - **4b:** `sugars` validation strictly before unit/comparability checks (`invalid`/`conflicting` or bad `known` origin/`Decimal` → `conflicting_or_invalid_total_sugars`).
     - **4c:** Optional positive nutrients (`fiber`, `proteins`) `invalid`/`conflicting` → `invalid_or_conflicting_positive_nutrient`; `not_applicable` → `not_applicable_positive_nutrient`.
     - **4d:** Origin/basis/unit/numeric/derived validation (`ineligible_value_origin`, `mismatched_nutrient_basis`, `unsupported_nutrient_unit`, `ineligible_numeric_value`, `ineligible_derived_nutrient`).
     - **4e:** Missing/unresolved required negative nutrients (`absent`, `unknown`, `not_declared` on `active_basis`) → populate `missing_inputs` across all 6 profile nutrients and withhold (`missing_required_negative_nutrient` or `missing_or_ineligible_added_sugars`).
     - **4f:** Same-basis `added_sugars <= sugars + Decimal("0.5")` check → `added_sugars_exceeds_total_sugars` if violated; unavailable/non-`"g"` `sugars` skips cross-check with warnings matching `v1.0.0`.

5. **Gate 5 — Positive Interval Enumeration & Score/Grade Computation:**
   - Reuses frozen `v1.0.0` point bands, `N >= 11` protein cap, `{0, 5}` unknown/not_declared/absent positive bounds, `<= Decimal("10.00")` max interval width (`withheld_insufficient_positive_data`), zero-width collapse (`score_min == score_max`), and `Decimal` `0.00`–`100.00` / `A`–`E` mapping.

---

## 4. Integrity Failure Boundary, Early-Withholding Hashing & Unified Snapshot Contract

### 4.1 Five-Case Integrity vs. Early-Withholding Matrix

| Case | Condition | Handling | Persisted in `scoring_results`? |
|---|---|---|---|
| **1. Missing / malformed upstream nutrition container** | `raw_payload["product"]["nutrition"]` or `aggregated_set` absent, null, wrong type, empty `{}` without `nutrients`, or `malformed` aggregate structure, while internal DB/observation hashes are consistent (either 0 observations with `(None, None)` hash pair or valid `obs-v2` hash covering parsed `input_sets`). | **Gate 1(1d) withholding:** `scoreable=False`, `withholding_reason="missing_or_invalid_v36_nutrition"`, deterministic `input_hash` (`withheld_gate1`). | Yes (when `scoring_compute_enabled=True`). |
| **2. Missing observation hash metadata** | `ProductSourceRecord` has observation rows (or `v3.6` normalization produced observations) while `observation_hash_version is None` or `observation_set_hash is None`, OR only one of the pair is present. | **Raises `ObservationIntegrityError`** in pre-gate verification before scoring serialization/persistence. | **NO.** Transaction aborts & rolls back. |
| **3. Unsupported observation hash version** | `observation_hash_version is not None` and `observation_hash_version != "obs-v2"`. | **Raises `ObservationIntegrityError`** in pre-gate verification. | **NO.** Fails closed before persistence. |
| **4. Invalid `observation_set_hash`** | Non-64-hex format or 3-way mismatch between `expected_hash`, `ProductSourceRecord.observation_set_hash`, and `compute_observation_set_hash(observations_or_db_rows)`. | **Raises `ObservationIntegrityError`** (matching `verify_committed_observations()` in [`product_lookup.py`](../backend/app/services/product_lookup.py)). | **NO.** Fails closed before persistence. |
| **5. Valid `obs-v2` hash with incomplete or ineligible nutrient data** | `observation_hash_version == "obs-v2"` passes 3-way verification; product fails Gate 1(1e), Gate 2, Gate 3, Gate 4, or Gate 5. | Normal deterministic withholding (`ScoringResult(scoreable=False, input_hash=...)`). | Yes (when `scoring_compute_enabled=True`). |

### 4.2 Unified `ScoringInputV1_1` <-> `input_snapshot` (`JSONB`) <-> `input_hash` Contract

Every evaluated or withheld `ScoringResult` receives a deterministic non-null `CHAR(64)` `input_hash` so `UNIQUE (product_id, engine_version, input_hash)` works cleanly without `NULL` uniqueness loopholes.

1. **Single Canonical Payload & JSONB Verification Rule (Implementation Requirement 1):**
   - `ScoringInputV1_1.to_canonical_payload()` returns one pure JSON-safe dictionary (`Decimal` already encoded via stripped fixed-point strings, zero Python `float`s, sorted keys, ASCII-clean).
   - That exact dictionary is stored verbatim in `scoring_results.input_snapshot` (`JSONB`) and hashed verbatim via SHA-256 over `json.dumps(canonical_payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False).encode("utf-8")` into `scoring_results.input_hash`.
   - **Mandatory JSONB Re-Serialization Rule:** Because PostgreSQL `JSONB` does not preserve original serialized bytes or object key ordering, any hash verification against stored database snapshots **must re-serialize the hydrated `input_snapshot` using the exact canonical serialization function** before comparing SHA-256 digests against `scoring_results.input_hash`.

2. **Per-Stage Canonical Field Population (`withheld_gate1` .. `evaluated_gate4_or_5`):**
   - Top-level header keys always included: `input_schema_version = "scoring-input-v1.1.0"`, `engine_version = "v1.1.0"`, `source_api_version = "v3.6"`, `taxonomy_hash`, `tag_source_rule_hash`, `input_completeness_stage` (`"withheld_gate1" | "withheld_gate2" | "withheld_gate3" | "evaluated_gate4_or_5"`), `gate1_substage_stopped` (`"none" | "product_type" | "schema_version" | "categories_tags_malformed" | "categories_tags_missing" | "nutrition_container" | "nutrition_preparation"`).
   - Early-stop isolation & anti-collision fields:
     - `raw_product_type`, `raw_schema_version` use lossless un-coerced type/value envelopes (`_encode_raw_product_field`).
     - `categories_tags_state` (`"not_evaluated" | "malformed" | "missing" | "valid"`), `raw_categories_tags_snapshot` (losslessly preserving `absent` vs `null` vs `[]` vs `[""]` vs `"en:breads"` when `"malformed"`/`"missing"`), `normalized_categories_tags`.
     - `raw_v36_nutrition_state` (`"not_evaluated"` or specific container/preparation state) and `raw_aggregated_preparation` (lossless type/value envelope).
     - `observation_hash_version` (`"obs-v2"` | `None` only when 0 valid/parsed observations exist) and `observation_set_hash`.
     - `tags_sources_state` (`"not_evaluated" | "partial_for_exclusions" | "present" | "absent" | "null" | "malformed"`), `tags_sources_canonical` (sorted `{tag: sorted_classes}` preserving verbatim `"unknown_source:<key>"`), `tags_sources_error_detail`, `category_provenance`.
     - `profile`, `basis`, `sugar_basis` (`None` until Gate 3/4 resolve them) and `nutrients` (`[]` on Gate 1–3 stops; sorted 7-key canonical `ScoringNutrientSnapshot` list on `"evaluated_gate4_or_5"`).

---

## Section 5 — Stage 3B Database Schema (`0004`), Pointer Ownership & Lock Order

1. **Sole Current-Score Pointer:** **`products.current_scoring_result_id`** (`UUID NULL REFERENCES scoring_results(id) ON DELETE SET NULL`, indexed `ix_products_current_scoring_result_id`) is the **only** current-score pointer. `product_source_records` carries no score pointer column.
2. **Reconciled `scoring_results` Table (`0004_scoring_results`):**
   - Keys/FKs: `id` (`UUID PK`), `product_id` (`UUID NOT NULL REFERENCES products(id) ON DELETE CASCADE`), `source_record_id` (`UUID NULL REFERENCES product_source_records(id) ON DELETE SET NULL`), `UNIQUE (product_id, engine_version, input_hash)`.
   - Methodology-aligned columns matching [`ScoringResult`](../backend/app/services/scoring/types.py) (omitting superseded `confidence`): `engine_version`, `taxonomy_hash`, `tag_source_rule_hash`, `input_hash`, `profile`, `basis`, `sugar_basis`, `scoreable`, `is_interval`, `score NUMERIC(5, 2)`, `score_min NUMERIC(5, 2)`, `score_max NUMERIC(5, 2)`, `grade CHAR(1)`, `grade_min CHAR(1)`, `grade_max CHAR(1)`, `withholding_reason`, `missing_inputs JSONB`, `warnings JSONB`, `negative_points`, `positive_points_min`, `positive_points_max`, `protein_capped`, `input_snapshot JSONB`, `computed_at TIMESTAMPTZ`.
3. **Global Transaction Lock Order:**
   1. `products FOR NO KEY UPDATE`
   2. `product_source_records FOR UPDATE`
   3. Child rows (`product_nutrition`, `product_nutrition_observations`, `product_ingredients`, `product_allergens`)
   4. Pre-gate observation-integrity verification (`ObservationIntegrityError` aborts & rolls back here)
   5. `scoring_results` `INSERT ... ON CONFLICT (product_id, engine_version, input_hash) DO NOTHING` + `SELECT id`
   6. `products.current_scoring_result_id` `UPDATE` (safe under already-held `products FOR NO KEY UPDATE`)
   7. `data_provenance_log` append-only `INSERT`
4. **Feature Flag & Pointer Transitions:**
   - Default-disabled config flag `settings.scoring_compute_enabled: bool = False` in [`backend/app/config.py`](../backend/app/config.py). When `False`, scoring is skipped and no `scoring_results` rows or pointer updates occur.
   - When `True`: active transitions (`P2a`, `P2c`, `P3 A1/A2a/A2b/A-Renewal`, `P4`) update `products.current_scoring_result_id`; `P2b` replay performs zero writes; `Branch D` transient failures leave `current_scoring_result_id` unchanged; `Branch D` definitive invalidations (`invalidated_not_found`, `invalidated_non_food`) clear `products.current_scoring_result_id = NULL` while preserving historical `scoring_results` rows.
   - **Live/Cache/P4 Parity:** All three paths build `ScoringInputV1_1` strictly from verified persisted `ProductNutrition`, verified `obs-v2` `ProductNutritionObservation` rows, and canonical `raw_payload`/`ProductSourceRecord` fields.

---

## Section 6 — Verification Baseline & Stage 3B Test Scope Requirement

### 6.1 Verified Phase 3A Corpus Baseline (Exit Code 0)
Verification over all 20 committed sanitized Phase 3A fixtures (`schema_version = 1004`, `off_v36_enabled = False` runtime default unchanged) establishes exact deterministic **Gate 1–3** withholding behavior:
- `ambiguous_category`: **`14`** (fail Gate 3 provenance allowlist — `packaging` / `manufacturer` / `rules` only)
- `out_of_profile_coverage`: **`5`** (`p3a-g6-01`, `p3a-g6-02`, `p3a-g6-03`, `p3a-g6-04`, `p3a-g7-03` — fail Gate 2 universal exclusions)
- `unsupported_nutrition_preparation`: **`1`** (`p3a-g4-02-kinder-bueno-no-addsug` — fails Gate 1 `(1e)` `prepared` strictly before Gate 2 exclusions)
- `unknown_category_provenance_source`: **`0`**
- `scoreable`: **`0`**

### 6.2 Mandatory Stage 3B Test Scope (Implementation Requirement 2)
Because the 20 Phase 3A fixtures exercise Gate 1–3 withholding behavior only (`0/20` scoreable), Stage 3B verification **must independently test** Gate 4 (`packaging` `"declared"` and `manufacturer` `"inferred"`, `estimate`/`rules`/`ml`/modifier exclusions, conflicts, basis/unit checks, `missing_inputs`, `sugars` cross-check), Gate 5 (point bands, `N >= 11` protein cap, positive intervals, zero-width collapse, score/grade calculation), `ObservationIntegrityError` vs `missing_or_invalid_v36_nutrition` boundaries, JSONB canonical re-serialization hash verification, live/cache/`P4` parity, `products.current_scoring_result_id` pointer/concurrency behavior, and frozen `v1.0.0` regressions using dedicated synthetic and reference test vectors.
