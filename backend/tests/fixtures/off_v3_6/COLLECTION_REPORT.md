# OWL's Nest — M3 Phase 3A Fixture Collection Report

- **Collection Date (UTC):** `2026-12-15`
- **Manifest Schema:** `phase3a-manifest-v2` ([`manifest.json`](file:///A:/Money/OWL's%20Nest/OWLs_Nest/backend/tests/fixtures/off_v3_6/manifest.json))
- **Repository Baseline Commit:** `f9657a6018f9407e38d418da037cb448189c29f9` (unchanged; zero Stage 2 code, test, schema, migration, or methodology edits)
- **Endpoint Template:** `GET https://world.openfoodfacts.org/api/v3.6/product/{identifier}?fields={32_allowlisted_fields}`

---

## 1. Collection Summary & Audit Outcome

- **Total OFF v3.6 product endpoint probes executed:** `66` (following GS1 local pre-validation filtering; `4.3s` spacing respecting `<= 15 req/min`)
- **HTTP `200` usable envelopes (`status: "success"` or `"success_with_warnings"`):** `54`
- **HTTP `404` rejected/replaced candidates (`status: "failure"`):** `12` (recorded in [`collection_log.json`](file:///A:/Money/OWL's%20Nest/OWLs_Nest/backend/tests/fixtures/off_v3_6/collection_log.json))
- **Pre-sanitization `_PairsWrapper` duplicate-key, `RecursionError`, resource-limit, or unpaired UTF-16 surrogate failures:** `0` across all `54` HTTP `200` payloads
- **Path-aware PII / contributor-key stripping or manual quarantine hits:** `0` (`?fields=` allowlist excluded all contributor/account keys upfront; recursive contact/handle/profile-URL scan returned `clean` across all `54` responses)
- **Saved sanitized fixtures in `fixtures/` & `manifest.json`:** `20` unique fixtures (`13` `complete`, `7` `partial`, `0` `failed`; `+2` secondary `cross_group_observations` excluded from the `20`-fixture sum)
- **Hash & integrity re-verification:** `20/20` fixture files verified byte-for-byte against [`manifest.json`](file:///A:/Money/OWL's%20Nest/OWLs_Nest/backend/tests/fixtures/off_v3_6/manifest.json) `sha256_sanitized_bytes`

---

## 2. Final Manifest v2 Coverage by Evidence Group (G1–G7)

| Group | Complete | Partial | Failed | Cross-Group Obs. | Empirical Coverage, Reclassifications & Key Observations |
| :--- | :---: | :---: | :---: | :---: | :--- |
| **G1 — Accepted-provenance solid products (`"user"` / `"packager"` / `"category_properties"`)** | **0** | **0** | **0** | **0** | **Empirical Gap:** Across all `54` HTTP `200` OFF v3.6 responses, `tags_sources.categories` contained exclusively `"packaging"`, `"manufacturer"`, and `"rules"`. **Zero** products satisfied Stage 1/2 `ALLOWLIST_ELIGIBLE_CLASSES`; `0/20` resolve an accepted solid or beverage profile (`profile_basis_aligned = false` for all `20`). |
| **G2 — Genuine non-dairy beverages (`per-100ml` nutrition)** | **0** | **3** | **0** | **0** | `p3a-g2-01-la-salvetat-100ml` (`3068320115160`), `p3a-g2-02-red-bull-100ml` (`9002490100070`), `p3a-g2-03-fanta-mixed-per` (`5449000011527`). All three demonstrate `100ml` core macros on `source_per` despite `nutrition_data_per` being `None`/`"100g"`/`"serving"`, but all three split `added-sugars` onto `"100g"` or `"serving"` (and Fanta omits `saturated-fat`), so `supports_100ml = false` (`partial`). |
| **G3 — Mixed category sources & provenance** | **3** | **0** | **0** | **1** | `p3a-g3-01-barilla-spaghetti` (`8076800195057`, `"manufacturer"` + `"packaging"` → `contains_unknown_source`), `p3a-g3-02-harrys-pain-de-mie` (`3228857000852`, `"manufacturer"` + `"packaging"` → `contains_unknown_source`), and reclassified `p3a-g5-01-coke-zero-dual-conflict` (`5449000131805`, `G5→G3`, `"packaging"` + `"rules"` → `non_accepted_provenance_only`). Cross-group: `8000500037560` (`G6`, carries `"manufacturer"` + `"packaging"`). *(Former `p3a-g3-03-weetabix-solid` was reclassified `G3→G7` because its `tags_sources.categories` contains only `"packaging"`.)* |
| **G4 — Missing `added_sugars`** | **0** | **1** | **0** | **0** | **Partial Empirical Gap:** `p3a-g4-01-bonduelle-petits-pois` (`3083680085304`) lacks `added-sugars` and `energy-kj` in `nutrition.aggregated_set.nutrients`, but omits the top-level raw `nutriments` key (`raw_nutriments_state = "missing"`). Stage 2 halts at Gate 1(v-a) (`raw_structure_compatible = false`, `category_eligibility = "not_evaluated"`, `stage2_category_provenance = "not_evaluated"`), so it cannot reach Gate 4e (`partial`). Former `p3a-g4-02-kinder-bueno-no-addsug` (`8000500037560`) was reclassified `G4→G6` due to Gate 2 exclusion (`en:confectioneries`). |
| **G5 — Conflicting energy & salt/sodium values (M1-C floors: `41.84 kJ`, `0.05 g`, `15%`)** | **2** | **0** | **0** | **0** | **2** verified M1-C energy conflicts (`0` M1-C salt/sodium conflicts above `0.05 g` floor): `p3a-g5-02-heinz-ketchup-energy-conflict` (`0013000006408`, `energy_conflict_basis = "100g"`, `kcal=97` vs `kJ=500`) and `p3a-g5-03-cheerios-energy-conflict` (`0016000275287`, `energy_conflict_basis = "serving"`, `kcal=358.97` vs `kJ=1801.28`; `supports_serving = false` and `supports_100g = false`). Former `5449000131805` (`Coke Zero`) and `3274080005003` (`Cristaline Isabelle`) were reclassified `G5→G3` and `G5→G7` respectively because their deltas lie strictly below M1-C's `41.84 kJ` / `0.05 g` floors. |
| **G6 — Excluded categories (`EXCLUSION_TAGS`)** | **5** | **0** | **0** | **1** | `p3a-g6-01-camembert-dairy-excl` (`3228021170015`), `p3a-g6-02-heineken-alcohol-excl` (`3119780259625`), `p3a-g6-03-lindt-chocolate-excl` (`3046920022606`), `p3a-g6-04-lays-crowd-dairy-excl` (`0028400090858`), and reclassified `p3a-g4-02-kinder-bueno-no-addsug` (`8000500037560`, `G4→G6`, `en:confectioneries`). Cross-group: `6111246721278` (`G7`, hits Gate 2 cheese exclusion). |
| **G7 — Sparse, UPC-A warnings, basis variants & evidence-only GTIN-14** | **3** | **3** | **0** | **0** | Complete (`3`): `p3a-g7-01-quaker-oats-upca-sparse` (`030000010204`, `UPC_A`, `success_with_warnings`, `supports_serving = true`), `p3a-g7-02-almond-breeze-upca-undef` (`041570054161`, `UPC_A`, `en:milk-substitutes`/`en:Undefined`, `supports_serving = true`), `p3a-g7-04-nutella-gtin14-evidence-only` (`03017620422003`, `off_evidence_only` GTIN-14, `"manufacturer"` + `"packaging"` → `contains_unknown_source`). Partial (`3`): `p3a-g7-03-unnamed-sparse-cheese` (`6111246721278`, empty `product_name=""`, cross-group `G6`), `p3a-g3-03-weetabix-solid` (`5010029000016`, `G3→G7`), `p3a-g5-04-cristaline-isabelle-salt-conflict` (`3274080005003`, `G5→G7`). *(Gap: `0` `EAN_8` and `0` `schema_version != 1004` responses.)* |
| **Totals** | **13** | **7** | **0** | **2** *(excl. from sum)* | **20 Unique Fixtures (`13` complete + `7` partial + `0` failed = `20`)** |

---

## 3. Decomposed Stage 2 Adapter & Provenance Accounting (`20/20` Verified)

Evaluated directly against unchanged Stage 2 (`backend/app/services/scoring/adapter.py` and `registry.evaluate_score`):

| `adapter_compatibility.category_eligibility` | `nutrient_eval_reachable` | Stage 2 `category_provenance` | Count | Fixtures / Identifiers |
| :--- | :--- | :--- | :---: | :--- |
| **`not_evaluated`** (`raw_structure_compatible=false`) | `not_reached_gate1` | `not_evaluated` | **1** | `3083680085304` (Bonduelle — missing raw `nutriments` key) |
| **`excluded`** (Gate 2 `EXCLUSION_TAGS`) | `not_reached_gate2_excluded` | `attributed_inferred_only` (`5`), `attributed_unknown_source` (`1`) | **6** | `3228021170015`, `3119780259625`, `3046920022606`, `0028400090858`, `6111246721278`, `8000500037560` |
| **`non_accepted_provenance_only`** (recognized non-accepted keys only: `"packaging"`, `"rules"`) | `not_reached_gate3_category_or_provenance` | `attributed_inferred_only` | **10** | `3068320115160`, `9002490100070`, `5449000011527`, `5010029000016`, `5449000131805`, `0013000006408`, `0016000275287`, `3274080005003`, `030000010204`, `041570054161` |
| **`contains_unknown_source`** (carries unrecognized `"manufacturer"` alongside `"packaging"`) | `not_reached_gate3_category_or_provenance` | `attributed_unknown_source` | **3** | `8076800195057` (Barilla), `3228857000852` (Harry's Pain de mie), `03017620422003` (Nutella GTIN-14) |
| `accepted_solid` / `accepted_beverage` / `missing_or_malformed_provenance` | — | — | **0** | None (`scoring_eligible = false`, `profile_basis_aligned = false` for all `20`) |

---

## 4. Critical Empirical Engineering Findings for Stage 3B (No Code Changed Yet)

1. **Trace Micronutrient Precision Collapse Confirmed in Real OFF v3.6 Data:**
   OFF v3.6 `nutrition.aggregated_set.nutrients` already reports trace micronutrients in `"g"` (`3228857000852` `vitamin-b12: 3.57e-09 g`, `vitamin-d: 8.04375e-08 g`; `9002490100070` `vitamin-b12: 2e-06 g`). Quantizing those to M1's `Numeric(12, 4)` (`0.0001 g`) collapses all non-zero trace vitamins below `50 µg` (`0.00005 g`) to `Decimal("0.0000")`, confirming the need to protect trace micronutrient precision before Stage 3B normalization.
2. **Real OFF v3.6 `tags_sources.categories` Provenance Mismatch & Unrecognized `"manufacturer"` Key:**
   All `54` HTTP `200` products returned `"packaging"`, `"manufacturer"`, or `"rules"`—never `"user"`, `"packager"`, or `"category_properties"`. Under untouched Stage 1/Stage 2 rules, `"manufacturer"` is absent from `TAG_SOURCE_KEY_MAP` (`attributed_unknown_source`), `"packaging"`/`"rules"` are non-accepted (`attributed_inferred_only`), and **zero** live products qualify for Gate 3 `"attributed_accepted"`. Resolving whether `"manufacturer"` or verified `"packaging"` can qualify remains an explicit methodology/Stage 3B decision outside Phase 3A.
3. **Top-Level `nutrition_data_per` vs Per-Nutrient `source_per` Splitting:**
   Beverages such as `3068320115160` (*La Salvetat*, `nutrition_data_per = None`) and `9002490100070` (*Red Bull*, `nutrition_data_per = "100g"`) store core `"packaging"` nutrients under `source_per = "100ml"` while storing `"estimate"` `added-sugars` under `"100g"` (`La Salvetat`) or `"serving"` (`Fanta`). Stage 3B v3.6 nutrition normalization must key strictly on each nutrient entry's `source_per` rather than trusting top-level `nutrition_data_per`.
4. **Empty or Missing Raw `nutriments` Across All v3.6 Responses & Ubiquitous `source: "estimate"`:**
   `19/20` saved v3.6 fixtures returned `nutriments: {}` and `1/20` (`Bonduelle`, `3083680085304`) omitted `product.nutriments` completely, halting Stage 2 at Gate 1(v-a). Structured nutrients reside solely inside `nutrition.aggregated_set.nutrients`, with widespread `source: "estimate"` (`modifier: "~"`) entries for non-declared fields including `added-sugars`.

---

## 5. Known Limitations

This `20`-fixture evidence set is a small purposive structural sample biased toward popular French/US retail EAN-13 and UPC-A barcodes (`+1` `off_evidence_only` GTIN-14) selected to trigger specific M1/M3 edge cases. It does **not** measure catalog prevalence, category coverage across global markets, or scientific/clinical validity of nutrition scores.
