# OWL's Nest Available-Data Nutrition Scoring Methodology (`v3.0.0`)

**Status:** Provisional OWL Engineering Baseline (independent nutrition-expert review deferred post-launch)  
**Predecessors Preserved Immutably:** `v1.0.0`, `v1.1.0`, `v2.0.0` (never overwritten; stored append-only in `scoring_results`)

---

## 1. Purpose & Core Principles

1. **Maximize Defensible Coverage Using Valid Open Food Facts Data:** Score packaged foods and drinks whenever reliable Open Food Facts (`v3.6` primary, guarded `v3` fallback) nutrition facts exist for a supported category—without fabricating data or requiring manual entry.
2. **Preserve One Universal `0–100` Formula & `0–10` Display Scale:**
   $$\text{Score} = \operatorname{clamp}\!\left(\frac{100 \times (40 - (N_{\text{eff}} - P_{\text{eff}}))}{50},\; 0,\; 100\right)$$
3. **Unknown Is Never Zero (`D-013`):** Missing negative nutrients never receive `0 g`. Unverified positive nutrients (`fiber`, `proteins`) remain `unknown` on the nutrition panel and earn `0` unearned bonus credit.
4. **Prevent Systematic Partial-Label Inflation:** Uses conservative missing-risk shrinkage (`alpha = 0.30`, `r_anchor = 0.90`), protein-cap evaluation on observed negative risk density (`r_avail >= 11/40`, preventing cliff artifacts), category-mandatory anchor nutrients, and a strict policy ceiling prohibiting Grade `A` (`>= 80.00`) whenever category negative nutrient coverage is incomplete (`W_avail < W_cat_max`).

---

## 2. Mathematical Model (`v3.0.0`)

For solid foods (`general_solid_foods_100g`) and beverages (`non_dairy_beverages_100ml`, `fruit_juices_100ml`), there are **4 negative dimensions** (`energy_kj`, `saturated_fat`, `sugars_metric`, `sodium`, weight `10` pts each; `W_cat_max = 40`) and **2 positive dimensions** (`fiber`, `proteins`, max `5` pts each; total `10`).

For intrinsic-fruit solids (`produce_fruit_solids_100g` with `distinguishes_intrinsic_fruit_sugars = True` and `sugar_basis == "intrinsic_fruit_sugars"`), **3 negative dimensions** apply (`energy_kj`, `saturated_fat`, `sodium`; `W_cat_max = 30`) and `N_eff`, `N_worst`, and `N_best` are rescaled by $40 / W_{\text{cat\_max}} = 40 / 30$ onto the canonical `0–40` scale.

- Let $A_N$ be the valid available applicable negative dimensions with weight sum $W_{\text{avail}}$ and point sum $N_{\text{avail}}$.
- Observed negative risk ratio: $r_{\text{avail}} = \frac{N_{\text{avail}}}{W_{\text{avail}}}$.
- Missing applicable negative weight $W_{\text{miss}} = W_{\text{cat\_max}} - W_{\text{avail}}$ contributes at conservative blended rate:
  $$r_{\text{miss}} = \alpha \cdot r_{\text{avail}} + (1 - \alpha) \cdot r_{\text{anchor}}, \qquad \alpha = 0.30,\; r_{\text{anchor}} = 0.90$$
  $$N_{\text{eff}} = (N_{\text{avail}} + W_{\text{miss}} \cdot r_{\text{miss}}) \cdot \frac{40}{W_{\text{cat\_max}}}$$
  $$N_{\text{worst}} = (N_{\text{avail}} + W_{\text{miss}}) \cdot \frac{40}{W_{\text{cat\_max}}}, \qquad N_{\text{best}} = N_{\text{avail}} \cdot \frac{40}{W_{\text{cat\_max}}}$$
- When all applicable negative dimensions are present ($W_{\text{avail}} = W_{\text{cat\_max}}$), $W_{\text{miss}} = 0$; for standard 4-dimension categories, $N_{\text{eff}} = N_{\text{avail}}$ identically to `v2.0.0`.
- **Protein-Cap Handling (`cap_cutoff = 11`, `cap_on_observed = True`):**
  - Point score: protein bonus is capped (`0`) when observed negative risk density meets or exceeds the threshold ($r_{\text{avail}} \ge 11/40$, equivalent to $\ge 11$ points per `40` negative weight):
    $$P_{\text{eff}} = p_{\text{fiber, avail}} + \mathbb{I}\!\left(r_{\text{avail}} < \frac{11}{40}\right) \cdot p_{\text{protein, avail}}$$
  - Worst-case floor bound: uses $N_{\text{worst}}$ against `cap_cutoff` (`0` missing positives added):
    $$p_{\text{floor\_max}} = p_{\text{fiber, avail}} + \mathbb{I}(N_{\text{worst}} < 11) \cdot p_{\text{protein, avail}}$$
  - Best-case ceiling bound: uses $N_{\text{best}}$ against `cap_cutoff` and grants `5` max points for any missing positive dimension:
    $$p_{\text{ceil}} = p_{\text{fiber, best}} + \mathbb{I}(N_{\text{best}} < 11) \cdot p_{\text{protein, best}}, \qquad p_{\text{missing, best}} = 5$$
- **Raw Mathematical Bounds vs. Policy-Constrained Bounds:**
  1. Underlying mathematical scores (`raw_score`, `raw_score_floor`, `raw_score_ceiling`) are evaluated cleanly from `(N_eff, P_eff)`, `(N_worst, p_floor_max)`, and `(N_best, p_ceil)`, preserving `raw_score_floor <= raw_score <= raw_score_ceiling`.
  2. When `forbid_grade_a_when_partial_negative` is enabled and negative coverage is incomplete ($W_{\text{avail}} < W_{\text{cat\_max}}$), `partial_negative_max_score` (`79.99`, Grade `B`) is applied **uniformly** across all three displayed fields (`score`, `score_floor`, `score_ceiling`):
     $$\text{score}_{\text{displayed}} = \min(\text{raw\_score},\; 79.99)$$
     $$\text{score\_floor}_{\text{displayed}} = \min(\text{raw\_score\_floor},\; 79.99), \qquad \text{score\_ceiling}_{\text{displayed}} = \min(\text{raw\_score\_ceiling},\; 79.99)$$
     If `raw_score > 79.99`, `"grade_capped_to_b_partial_negative_coverage"` is recorded in `warnings`. Applying `partial_negative_max_score` consistently guarantees the displayed invariant $\text{score\_floor} \le \text{score} \le \text{score\_ceiling}$ in all cases.

---

## 3. Direct vs. Proxy vs. Missing vs. Conflicting Metadata

Each scored dimension (`energy`, `saturated_fat`, `sugars_metric`, `sodium`, `fiber`, `proteins`) carries an explicit `DimensionEvidenceStatus`:
- `direct_label`: Eligible `packaging` / `manufacturer` value on canonical basis (`100g`/`100ml`), `modifier is None`.
- `derived_from_label`: Exact deterministic derivation from a valid pack value (`kcal -> kJ`, `salt -> sodium`, serving-to-100g/ml scaling).
- `proxy_substituted`: `total_sugars` substituted when `added_sugars` is absent (`total_sugars_fallback`), or guarded legacy `v3` record (`inferred_v3_fallback`). Never counted toward `direct_coverage_percent`.
- `missing`: Not declared (`unknown`/`not_declared`).
- `excluded_unreliable`: Present upstream only as `estimate`, `rules`, `ml`, or `modifier in {"~", "<", ">"}`.
- `rejected_conflicting`: Failed internal cross-check (`energy_kcal_kj_mismatch`, `salt_sodium_mismatch`, `added_sugars > total_sugars + 0.5`, physical `>100g/100g`, negative value, or Atwater lower-bound macro-energy mismatch where `declared_kcal < 0.50 * (9*fat + 4*carbs + 4*protein)` when `expected_kcal > 50`). Any `rejected_conflicting` negative dimension fails closed (`withheld`).

---

## 4. Category Governance & Minimum Evidence (`DEFAULT_CATEGORY_REGISTRY_V3`)

### 13 Active Provisional Categories (`provisional_launch`)
1. **`provisional_noodles_and_pasta_100g`** (`general_solid_foods_100g`; mandatory: `energy_kj`, `saturated_fat`, `sodium`)
2. **`provisional_savory_snacks_100g`** (`general_solid_foods_100g`; mandatory: `energy_kj`, `saturated_fat`, `sodium`)
3. **`provisional_biscuits_and_cookies_100g`** (`general_solid_foods_100g`; mandatory: `energy_kj`, `saturated_fat`, `sugars_metric`)
4. **`provisional_snack_bars_100g`** (`general_solid_foods_100g`; mandatory: `energy_kj`, `saturated_fat`, `sugars_metric`; nut/cereal-nut bars excluded and routed to deferred fats/nuts)
5. **`provisional_chocolates_and_confectionery_100g`** (`general_solid_foods_100g`; mandatory: `energy_kj`, `saturated_fat`, `sugars_metric`)
6. **`provisional_sweet_spreads_100g`** (`general_solid_foods_100g`; mandatory: `energy_kj`, `saturated_fat`, `sugars_metric`; nut/legume/oilseed spreads excluded)
7. **`provisional_cereals_100g`** (`general_solid_foods_100g`; mandatory: `energy_kj`, `sugars_metric`)
8. **`provisional_yogurts_100g`** (`general_solid_foods_100g`; mandatory: `energy_kj`, `saturated_fat`, `sugars_metric`)
9. **`provisional_fruit_solids_100g`** (`produce_fruit_solids_100g`; mandatory: `energy_kj`; intrinsic fruit sugars separated via `solid_core` 3-negative-dimension mode)
10. **`provisional_staple_solids_100g`** (`general_solid_foods_100g`; mandatory: `energy_kj`; breads, crispbreads, rices, flours, culinary legumes)
11. **`provisional_non_dairy_beverages_100ml`** (`non_dairy_beverages_100ml`; mandatory: `energy_kj`, `sugars_metric`; NNS beverages withheld)
12. **`provisional_fruit_juices_100ml`** (`fruit_juices_100ml`; mandatory: `energy_kj`, `sugars_metric`; uses free/total sugars; includes coconut water)
13. **`provisional_plain_drinking_waters_100ml`** (`plain_drinking_water_100ml`; mandatory: `sodium`; requires zero energy/saturated fat/sugars)

All non-water provisional profiles additionally require **$\ge 2$ of applicable negative dimensions** AND **$\ge 3$ core dimensions**.

### 6 Deferred Categories (`scientific_review`, Withheld in Stage 2A)
1. **`deferred_bouillons_and_compound_seasonings`** (bouillons, stocks, seasonings, coffee/tea/cocoa powders, pure sweeteners)
2. **`deferred_sauces_condiments_and_meats`** (sauces, condiments, salted spreads, meats, seafood, prepared meals, soups, sandwiches, pizzas)
3. **`deferred_dairy_milks_and_cheeses`** (dairy milks, plant-based milk alternatives, cheeses, creams, ice creams, sorbets)
4. **`deferred_other_dairy_desserts`** (dairy desserts excluding yogurts)
5. **`deferred_fats_oils_nuts_and_butters`** (fats, vegetable oils, butters, margarines, nuts, nut bars, nut/legume/oilseed butters)
6. **`deferred_oilseeds`** (oilseeds excluding culinary legumes and breads)

### 5 Policy-Excluded Categories (`policy_excluded`, Always Withheld)
1. **`policy_excluded_infant_baby_foods`**
2. **`policy_excluded_medical_foods`**
3. **`policy_excluded_alcoholic_beverages`**
4. **`policy_excluded_spices_herbs`** (culinary single spices, dried herbs, table salt)
5. **`policy_excluded_meal_kits`**

Uncategorized (`categories_tags=None`) products and non-nutritive-sweetener (`excludes_nns_beverages`) beverages also remain withheld (`unsupported_category` / `nns_beverage_policy_withheld`).

---

## 5. Guarded OFF `v3` Fallback Rules

When `OFFClient.fetch_product(..., allow_v3_fallback=True)` queries OFF `v3.6` (only enabled under `v3.0.0`) and finds both `product.nutriments` and `product.nutrition` (`aggregated_set` & `input_sets`) empty, a secondary OFF `v3` read is permitted **only** if:
1. Normalized `gtin14` matches and `product_type == "food"`.
2. `v3` contains non-empty `nutriments` and its `last_modified_t` is not strictly older than the `v3.6` envelope.
3. The record retains `source_api_version="v3"` with warning `"off_v3_fallback_used"`, and every nutrition value is tagged `proxy_substituted` (`inferred_v3_fallback`). Non-empty `v3.6` payloads containing `estimate` or `~` modifiers never fall back to `v3`.
