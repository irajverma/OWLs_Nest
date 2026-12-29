# OWL's Nest Available-Data Nutrition Scoring Methodology (`v3.0.0`)

**Status:** Provisional OWL Engineering Baseline (independent nutrition-expert review deferred post-launch)  
**Predecessors Preserved Immutably:** `v1.0.0`, `v1.1.0`, `v2.0.0` (never overwritten; stored append-only in `scoring_results`)

---

## 1. Purpose & Core Principles

1. **Maximize Defensible Coverage Using Valid Open Food Facts Data:** Score packaged foods and drinks whenever reliable Open Food Facts (`v3.6` primary, guarded `v3` fallback) nutrition facts exist for a supported category—without fabricating data or requiring manual entry.
2. **Preserve One Universal `0–100` Formula & `0–10` Display Scale:**
   $$\text{Score} = \operatorname{clamp}\!\left(\frac{100 \times (40 - (N_{\text{eff}} - P_{\text{eff}}))}{50},\; 0,\; 100\right)$$
3. **Unknown Is Never Zero (`D-013`):** Missing negative nutrients never receive `0 g`. Unverified positive nutrients (`fiber`, `proteins`) remain `unknown` on the nutrition panel and earn `0` unearned bonus credit.
4. **Prevent Systematic Partial-Label Inflation:** Uses conservative missing-risk shrinkage (`alpha = 0.30`, `r_anchor = 0.90`), protein-cap evaluation on observed negative risk density (`r_avail >= 11/40`, preventing cliff artifacts), category-mandatory anchor nutrients, and a strict policy ceiling prohibiting Grade `A` (`>= 80.00`) whenever category negative nutrient coverage is incomplete (`W_avail < W_cat_max`) or plain-dairy lactose is proxy-derived from carbohydrates (`plain_dairy_lactose_proxy_derived`).

---

## 2. Mathematical Model & Pluggable Engine Families (`v3.0.0` Stage 2B)

`ScoreEngineV3` routes all `human_edible` products across **8 category-aware engine families** (`EngineFamilyV3`), evaluating on the product's declared measurement basis (`100g` or `100ml`) without fabricating values or guessing g↔ml oil/ice-cream densities:

- **`solid_core`**: Packaged solids, noodles, snacks, biscuits, confectionery, sweet spreads, cereals, produce fruit solids (3-negative-dim intrinsic-sugar mode), plant yogurts, **dairy yogurts** (5 applicable dims, non-applicable fiber + conditional plain-dairy lactose attenuation), and **ice cream & frozen desserts** (strictly `100g`).
- **`beverage`**: Soft drinks, iced teas, flavored waters, 100% fruit/vegetable juices (scored on free/total sugars), coconut water, and plain drinking water (`80.00`, Grade `A` baseline with sodium deduction). **Non-nutritive sweetener (NNS) beverages** apply a dedicated `+12` penalty points on `N` capped below Grade `A` (`<= 79.99`, warning `nns_penalty_applied`), ensuring diet beverages always score below plain water.
- **`dairy_plant_milk`**: Liquid dairy milks & plant-based milk alternatives on declared `100ml` or `100g` label basis without density conversion. **Plain, unsweetened dairy** (positively confirmed via explicit plain/unsweetened milk or yogurt taxonomy tags such as `en:plain-milks`, `en:whole-milks`, `en:semi-skimmed-milks`, `en:skimmed-milks`, `en:plain-yogurts`, `en:plain-greek-yogurts`, `en:unsweetened-yogurts`, and `en:plain-cow-milk-yogurts` — shared with `dairy_yogurts_100g` under `solid_core` while rejecting flavoured/sweetened tags, sweetened `ingredients_text`, or declared `added_sugars`) applies bounded intrinsic lactose attenuation up to `4.8 g/100g|100ml` **only when evidenced**: (1) explicit measured `lactose` on the label (`plain_dairy_lactose_attenuation_applied`, uncapped when negative coverage is complete), or (2) a carbohydrate-derived proxy (`plain_dairy_lactose_proxy_derived`, forcing `scoreability_tier="partial"` and applying the `<= 79.99` Grade `B` cap with warning `grade_capped_to_b_partial_negative_coverage` even when all 4 negative dimensions are usable) allowed solely when verified plain-dairy `ingredients_text` has no added sugars/sweeteners/flavorings/fruit and `carbohydrates <= 5.5 g` within `1.0 g` of total `sugars`. When neither explicit `lactose` nor verified plain-dairy carbohydrate evidence exists, **zero lactose is subtracted** (`4.8 g` is never assumed), and `added_sugars` or `total_sugars_fallback` alone never trigger this proxy cap. Plant milks/yogurts and flavoured/sweetened dairy never receive lactose attenuation.
- **`cheese`**: Hard/soft cheeses, cottage cheese, quark, skyr, and cheese substitutes per `100g` (`non_applicable_fiber=True`, 5 applicable dimensions; standard `r_avail >= 11/40` protein cap preserved).
- **`fats_nuts_seeds`**:
  - **Oils & solid fats** (`oils_and_fats_100g`): Strictly `100g` (never `100ml`-only without conversion), `non_applicable_fiber=True`, `excludes_protein_bonus=True`, and lipid-specific negative scale (`_OWL_FATS_OILS_SCALE_V3`: `n_max=24`, `p_max=0`, `span=30`, yielding a **maximum possible score of `80.00` (`8.0 / 10`)** at `N = 0, P = 0` and preserving OWL's canonical `4/5 = 80.00` Grade A threshold and 20-point grade bands). Rationale & limitation: pure oils typically declare `0 g` sugars/sodium so 20 points of the 40-point food budget are structurally inactive; `n_max=24, span=30` spreads `saturated_fat` energy (`sat_fat * 37 kJ/g`) and saturates-to-total-fat ratio across realistic `B/C/D/E` bands (ranking rapeseed `B` > sunflower/olive `B` > palm/butter/ghee `D` > coconut/salted butter `E`), while acknowledging that provisional lipid thresholds await post-launch independent validation and do not evaluate unsaturated fatty-acid subtypes (`PUFA`/`MUFA`) or culinary serving sizes.
  - **Nuts, seeds & nut/seed butters** (`nuts_seeds_and_butters_100g`, `provisional_seeds_100g`): Evaluated via the 6-dimension solid matrix preserving unsaturated-fat nuts/seeds and fiber/protein benefits.
- **`protein_mains`**: Unprocessed animal meats, fish, seafood, eggs (`animal_protein_mains_100g`, `non_applicable_fiber=True`), **processed meats** (`processed_meat_100g`, excluding protein bonus via `processed_meat_protein_cap_applied`), and plant meat alternatives (`plant_protein_mains_100g`, 6 dimensions).
- **`prepared_composite`**: Prepared meals, sandwiches, pizzas (`prepared_meals_100g`), ready-to-eat soups, sauces, and savory condiments (`soups_sauces_condiments_100g`/`100ml`), and **dehydrated mixes / bouillons / drink powders** (`rehydrated_mixes_100ml`/`100g`, strictly scored **only** from verified OFF `v3.6` `as_prepared` nutrient input sets with `scored_as_prepared_per_label`; dry-only products stay withheld with `unsupported_nutrition_preparation`).
- **`sweetener_ref`**: Pure sugars, honey, syrups, and molasses (`culinary_sweeteners_100g`/`100ml`); earns zero positive points, requires `energy_kj` + `sugars_metric`, and enforces a hard `D`/`E` culinary reference ceiling (`<= 39.99`, warning `culinary_sweetener_reference_cap_d_e`) across `[score_floor, score, score_ceiling]`.

For intrinsic-fruit solids (`produce_fruit_solids_100g` with `distinguishes_intrinsic_fruit_sugars = True` and `sugar_basis == "intrinsic_fruit_sugars"`), **3 negative dimensions** apply (`energy_kj`, `saturated_fat`, `sodium`; `W_cat_max = 30`) and `N_eff`, `N_worst`, and `N_best` are rescaled by $40 / W_{\text{cat\_max}} = 40 / 30$ onto the canonical `0–40` scale.

- Let $A_N$ be the valid available applicable negative dimensions with weight sum $W_{\text{avail}}$ and point sum $N_{\text{avail}}$.
- Observed negative risk ratio: $r_{\text{avail}} = \frac{N_{\text{avail}}}{W_{\text{avail}}}$.
- Missing applicable negative weight $W_{\text{miss}} = W_{\text{cat\_max}} - W_{\text{avail}}$ contributes at conservative blended rate:
  $$r_{\text{miss}} = \alpha \cdot r_{\text{avail}} + (1 - \alpha) \cdot r_{\text{anchor}}, \qquad \alpha = 0.30,\; r_{\text{anchor}} = 0.90$$
  $$N_{\text{eff}} = \min\!\left(40,\; (N_{\text{avail}} + W_{\text{miss}} \cdot r_{\text{miss}}) \cdot \frac{40}{W_{\text{cat\_max}}} + N_{\text{nns}}\right)$$
  $$N_{\text{worst}} = \min\!\left(40,\; (N_{\text{avail}} + W_{\text{miss}}) \cdot \frac{40}{W_{\text{cat\_max}}} + N_{\text{nns}}\right), \qquad N_{\text{best}} = \min\!\left(40,\; N_{\text{avail}} \cdot \frac{40}{W_{\text{cat\_max}}} + N_{\text{nns}}\right)$$
- When all applicable negative dimensions are present ($W_{\text{avail}} = W_{\text{cat\_max}}$), $W_{\text{miss}} = 0$.
- **Protein-Cap Handling (`cap_cutoff = 11`, `cap_on_observed = True`):**
  - Point score: protein bonus is capped (`0`) when observed negative risk density meets or exceeds the threshold ($r_{\text{avail}} + N_{\text{nns}}/40 \ge 11/40$), or when `excludes_protein_bonus` / `zero_positive_points` applies:
    $$P_{\text{eff}} = p_{\text{fiber, avail}} + \mathbb{I}\!\left(r_{\text{avail}} + \frac{N_{\text{nns}}}{40} < \frac{11}{40}\right) \cdot p_{\text{protein, avail}}$$
  - Worst-case floor bound: uses $N_{\text{worst}}$ against `cap_cutoff` (`0` missing positives added).
  - Best-case ceiling bound: uses $N_{\text{best}}$ against `cap_cutoff` and grants `5` max points for any *applicable* missing positive dimension (`0` when `non_applicable_fiber=True` or `excludes_protein_bonus=True` / `zero_positive_points=True`).
- **Raw Mathematical Bounds vs. Policy-Constrained Bounds:**
  1. Underlying mathematical scores (`raw_score`, `raw_score_floor`, `raw_score_ceiling`) are evaluated cleanly from `(N_eff, P_eff)`, `(N_worst, p_floor_max)`, and `(N_best, p_ceil)`, preserving `raw_score_floor <= raw_score <= raw_score_ceiling`.
  2. Active policy caps (`79.99` when negative coverage is incomplete, `plain_dairy_lactose_proxy_derived` applies, or NNS penalty applies; `39.99` for culinary sweeteners) are combined cleanly (`effective_cap = min(active_caps)`) and applied **uniformly** across all three displayed fields (`score`, `score_floor`, `score_ceiling`):
     $$\text{score}_{\text{displayed}} = \min(\text{raw\_score},\; \text{effective\_cap})$$
     $$\text{score\_floor}_{\text{displayed}} = \min(\text{raw\_score\_floor},\; \text{effective\_cap}), \qquad \text{score\_ceiling}_{\text{displayed}} = \min(\text{raw\_score\_ceiling},\; \text{effective\_cap})$$
     Applying `effective_cap` uniformly guarantees the invariant $\text{score\_floor} \le \text{score} \le \text{score\_ceiling}$ in all cases.

---

## 3. Direct vs. Proxy vs. Missing vs. Conflicting Metadata

Each **applicable** scored dimension for the selected profile (omitting structurally non-applicable nutrients such as `fiber` on oils/cheeses/meats/dairy or excluded `proteins` on cured meats/oils/water so `"Missing"` never appears beside full coverage) carries an explicit `DimensionEvidenceStatus`:
- `direct_label`: Eligible `packaging` / `manufacturer` value on canonical basis (`100g`/`100ml`), `modifier is None`.
- `derived_from_label`: Exact deterministic derivation from a valid pack value (`kcal -> kJ`, `salt -> sodium`, serving-to-100g/ml scaling).
- `proxy_substituted`: `total_sugars` substituted when `added_sugars` is absent (`total_sugars_fallback`), or guarded legacy `v3` record (`inferred_v3_fallback`). Never counted toward `direct_coverage_percent`.
- `missing`: Not declared (`unknown`/`not_declared`).
- `excluded_unreliable`: Present upstream only as `estimate`, `rules`, `ml`, or `modifier in {"~", "<", ">"}`.
- `rejected_conflicting`: Failed internal cross-check (`energy_kcal_kj_mismatch`, `salt_sodium_mismatch`, `added_sugars > total_sugars + 0.5`, physical `>100g/100g`, negative value, or Atwater lower-bound macro-energy mismatch where `declared_kcal < 0.50 * (9*fat + 4*avail_carbs + 2.4*other_polyols + 0.2*erythritol + 4*protein + 7*alcohol)` when `expected_kcal > 50`). Any `rejected_conflicting` negative dimension fails closed (`withheld`).

---

## 4. Category Governance & Minimum Evidence (`DEFAULT_CATEGORY_REGISTRY_V3`)

All human-edible packaged-food and beverage categories now resolve deterministically across **29 active provisional categories (`provisional_launch`)** spanning all **8 engine families** (keeping `approved_categories() == ()` until post-launch independent expert review):

- **Solid Core:** `provisional_noodles_and_pasta_100g`, `provisional_savory_snacks_100g`, `provisional_biscuits_and_cookies_100g`, `provisional_snack_bars_100g`, `provisional_chocolates_and_confectionery_100g`, `provisional_sweet_spreads_100g`, `provisional_cereals_100g`, `provisional_yogurts_100g`, `provisional_dairy_yogurts_100g`, `provisional_dairy_desserts_100g`, `provisional_ice_cream_and_frozen_desserts_100g`, `provisional_fruit_solids_100g`, `provisional_staple_solids_100g`.
- **Beverages:** `provisional_non_dairy_beverages_100ml` (and `100g` declared fallback; NNS penalized), `provisional_fruit_juices_100ml` (`100g` fallback), `provisional_plain_drinking_waters_100ml` (`100g` fallback).
- **Dairy & Plant Milks:** `provisional_dairy_milks_100ml` (`100g` fallback), `provisional_plant_milks_100ml` (`100g` fallback).
- **Cheese:** `provisional_cheeses_100g`.
- **Fats, Oils, Nuts & Seeds:** `provisional_oils_and_fats_100g` (strict `100g`), `provisional_nuts_seeds_and_butters_100g`, `provisional_seeds_100g`.
- **Protein Mains:** `provisional_animal_protein_mains_100g`, `provisional_processed_meats_100g` (protein bonus excluded), `provisional_plant_protein_mains_100g`.
- **Prepared & Composite:** `provisional_prepared_meals_100g`, `provisional_soups_sauces_condiments_100g` (`100ml` fallback), `provisional_rehydrated_mixes_100ml` (`100g` fallback; verified `as_prepared` `v3.6` input set mandatory).
- **Culinary Sweeteners:** `provisional_culinary_sweeteners_100g` (`100ml` fallback; `D`/`E` reference cap `<= 39.99`).

### 5 Policy-Excluded Categories (`policy_excluded`, Always Withheld)
1. **`policy_excluded_infant_baby_foods`**
2. **`policy_excluded_medical_foods`**
3. **`policy_excluded_alcoholic_beverages`**
4. **`policy_excluded_spices_herbs`** (culinary single spices, herbs, seasonings, salt)
5. **`policy_excluded_meal_kits`**

Uncategorized (`categories_tags=None`) products stay safely `uncertain_unclassified` and unrated (`insufficient_classification_evidence` — zero ML or product-name guessing). Dry-only unprepared mixes stay `unsupported_nutrition_preparation`.

---

## 5. Coverage Evaluation (`coverage_v3.py`) & Guarded OFF `v3` Fallback Rules

`app.services.scoring.coverage_v3` reports both `overall_coverage_percent` (`scoreable / total`) and `nutrition_eligible_coverage_percent` (`scoreable / eligible`), family/tier counts, and withholding breakdowns across real OFF datasets (`122/160 = 76.25%` overall, `100.00%` nutrition-eligible on `corpus_160.json`; `715/1009 = 70.86%` overall, `99.72%` nutrition-eligible on `off_discovery_1000.json`).

When `OFFClient.fetch_product(..., allow_v3_fallback=True)` queries OFF `v3.6` (only enabled under `v3.0.0`) and finds both `product.nutriments` and `product.nutrition` (`aggregated_set` & `input_sets`) empty, a secondary OFF `v3` read is permitted **only** if:
1. Normalized `gtin14` matches and `product_type == "food"`.
2. `v3` contains non-empty `nutriments` and its `last_modified_t` is not strictly older than the `v3.6` envelope.
3. The record retains `source_api_version="v3"` with warning `"off_v3_fallback_used"`, and every nutrition value is tagged `proxy_substituted` (`inferred_v3_fallback`). Non-empty `v3.6` payloads containing `estimate` or `~` modifiers never fall back to `v3`.
