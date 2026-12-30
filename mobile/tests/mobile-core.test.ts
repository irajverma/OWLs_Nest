import test from "node:test";
import assert from "node:assert/strict";

import { fetchProductByBarcode, parseProductResponse } from "../src/lib/api";
import { safeValidateBarcode } from "../src/lib/barcode";
import { buildPairwiseComparison } from "../src/lib/compare";
import {
  AI_CATEGORY_POLICY_CAP_DISCLOSURE,
  COMBINED_POLICY_CAP_DISCLOSURE,
  formatCategoryTagsForDisplay,
  formatIngredients,
  formatNutrientLabel,
  formatScoreOutOf10,
  formatScoringSummary,
  getWithholdingReasonExplanation,
  GRADE_SCALE_BANDS_E_TO_A,
  PARTIAL_NEGATIVE_POLICY_CAP_BADGE_LABEL,
  PARTIAL_NEGATIVE_POLICY_CAP_DISCLOSURE,
  PARTIAL_NEGATIVE_POLICY_CAP_WARNING,
  WITHHOLDING_REASON_EXPLANATIONS,
} from "../src/lib/formatters";
import { buildConsumerWarnings, buildPositiveHighlights } from "../src/lib/warnings";
import {
  buildPersonalizedInsights,
  DEFAULT_USER_PREFERENCES,
} from "../src/lib/personalization";
import {
  buildGaugeDisplayModel,
  buildOptionalNutritionHighlights,
  buildScoreInterpretation,
  getProductErrorPresentation,
} from "../src/lib/product-view";
import { normalizeMobileScannedBarcode, shouldThrottleScan } from "../src/lib/scanner";
import {
  type KeyValueStorageAdapter,
  loadApiUrlOverrideWithAdapter,
  loadRecentScansWithAdapter,
  loadUserPreferencesWithAdapter,
  saveApiUrlOverrideWithAdapter,
  saveRecentScanWithAdapter,
  saveUserPreferencesWithAdapter,
} from "../src/lib/storage-core";
import type { ProductResponse } from "../src/lib/types";
import { isSafeHttpUrl } from "../src/lib/urls";

function makeSampleProduct(overrides: Partial<ProductResponse> = {}): ProductResponse {
  return {
    gtin14: "08901058003017",
    barcode: "8901058003017",
    barcode_format: "EAN_13",
    product_type: "food",
    identity: {
      name: "Pazzta Masala Penne",
      brand: "Maggi",
      generic_name: "Instant Pasta",
      quantity_text: "71 g",
      serving_size_text: "71 g",
      serving_quantity: "71.0000",
      serving_quantity_unit: "g",
      image_url: "https://images.openfoodfacts.org/sample.jpg",
      image_thumb_url: "https://images.openfoodfacts.org/sample.200.jpg",
      primary_lang: "en",
      countries_tags: ["en:india"],
      languages_tags: ["en:english"],
    },
    nutrition: {
      facts: [
        {
          nutrient_key: "energy_kcal",
          basis: "100g",
          value: "279.0000",
          reported_value: null,
          unit: "kcal",
          data_state: "known",
          value_origin: "declared",
          source_name: "open_food_facts",
          raw_value_text: "279",
          raw_unit: "kcal",
          issue: null,
        },
        {
          nutrient_key: "proteins",
          basis: "100g",
          value: "8.9000",
          reported_value: null,
          unit: "g",
          data_state: "known",
          value_origin: "declared",
          source_name: "open_food_facts",
          raw_value_text: "8.9",
          raw_unit: "g",
          issue: null,
        },
        {
          nutrient_key: "added_sugars",
          basis: "100g",
          value: "3.1000",
          reported_value: null,
          unit: "g",
          data_state: "known",
          value_origin: "declared",
          source_name: "open_food_facts",
          raw_value_text: "3.1",
          raw_unit: "g",
          issue: null,
        },
        {
          nutrient_key: "sugars",
          basis: "100g",
          value: "6.9000",
          reported_value: null,
          unit: "g",
          data_state: "known",
          value_origin: "declared",
          source_name: "open_food_facts",
          raw_value_text: "6.9",
          raw_unit: "g",
          issue: null,
        },
        {
          nutrient_key: "sodium",
          basis: "100g",
          value: "0.8030",
          reported_value: null,
          unit: "g",
          data_state: "known",
          value_origin: "declared",
          source_name: "open_food_facts",
          raw_value_text: "0.803",
          raw_unit: "g",
          issue: null,
        },
        {
          nutrient_key: "fiber",
          basis: "100g",
          value: "4.2000",
          reported_value: null,
          unit: "g",
          data_state: "known",
          value_origin: "declared",
          source_name: "open_food_facts",
          raw_value_text: "4.2",
          raw_unit: "g",
          issue: null,
        },
        {
          nutrient_key: "saturated_fat",
          basis: "100g",
          value: "1.5000",
          reported_value: null,
          unit: "g",
          data_state: "known",
          value_origin: "declared",
          source_name: "open_food_facts",
          raw_value_text: "1.5",
          raw_unit: "g",
          issue: null,
        },
        {
          nutrient_key: "energy_kcal",
          basis: "serving",
          value: "198.0000",
          reported_value: null,
          unit: "kcal",
          data_state: "known",
          value_origin: "declared",
          source_name: "open_food_facts",
          raw_value_text: "198",
          raw_unit: "kcal",
          issue: null,
        },
      ],
      missing_fields: [],
    },
    ingredients: [
      {
        language: "en",
        raw_text: "Semolina (Wheat) (70%), Mixed Spices, Sugar, Salt",
        parse_status: "parsed",
        source_name: "open_food_facts",
        parsed_items: [
          {
            position: 1,
            id: "en:semolina",
            text: "Semolina",
            percent: "70",
            percent_estimate: "70",
            percent_min: "70",
            percent_max: "70",
            raw_percentages: { percent: "70" },
            vegan: "yes",
            vegetarian: "yes",
            from_palm_oil: "no",
            is_in_taxonomy: true,
            sub_ingredients: [],
          },
        ],
      },
    ],
    allergens: {
      items: [
        {
          allergen_tag: "en:gluten",
          allergen_name: "Gluten",
          status: "contains",
          source: "off_tag",
          raw_tag: "en:gluten",
        },
      ],
      conflicts: [],
    },
    scoring: {
      engine_version: "v2.0.0",
      scoreable: true,
      profile: "general_solid_foods_100g",
      basis: "100g",
      sugar_basis: "added_sugars",
      is_interval: false,
      score: "60.00",
      score_min: null,
      score_max: null,
      grade: "B",
      grade_min: null,
      grade_max: null,
      withholding_reason: null,
      missing_inputs: [],
      warnings: ["protein_capped_high_negative_points"],
      negative_points: 13,
      positive_points_min: 3,
      positive_points_max: 3,
      protein_capped: true,
      classification_domain: "human_edible",
      category_id: "provisional_staple_solids_100g",
      policy_status: "provisional_launch",
      computed_at: "2026-12-28T16:40:00Z",
      disclaimer:
        "Provisional OWL's Nest launch nutrition score; not dietary or clinical advice.",
    },
    data_quality: {
      source_completeness_score: "0.788",
      source_completeness_origin: "open_food_facts",
      field_states: {},
      warnings: [],
      errors: [],
    },
    provenance: {
      source_name: "open_food_facts",
      source_api_version: "v3.6",
      source_product_id: "8901058003017",
      source_schema_version: 1004,
      source_language: "en",
      source_last_modified_at: "2026-12-20T00:00:00Z",
      retrieved_at: "2026-12-28T16:40:00Z",
      normalized_at: "2026-12-28T16:40:00Z",
      expires_at: "2027-01-27T16:40:00Z",
      source_status: "active",
      last_refresh_status: "success",
      cache_status: "cache_miss_fetched",
      freshness_warning: false,
      stale_reason: null,
      attribution: "Open Food Facts",
      disclaimer: "Crowdsourced disclaimer",
    },
    ...overrides,
  };
}

test("barcode validator and native mobile scanner reject invalid formats and UPC-E", () => {
  const valid = normalizeMobileScannedBarcode("8901058003017", "ean13");
  assert.equal(valid.accepted, true);
  if (valid.accepted) {
    assert.equal(valid.barcode.gtin14, "08901058003017");
  }

  const upcE = normalizeMobileScannedBarcode("0425261", "upc_e");
  assert.equal(upcE.accepted, false);
  if (!upcE.accepted) {
    assert.equal(upcE.reason, "unsupported_format");
  }

  assert.equal(safeValidateBarcode("12345").ok, false);
  assert.equal(shouldThrottleScan("EAN_13:8901058003017", 1000, "EAN_13:8901058003017", 2000), true);
  assert.equal(shouldThrottleScan("EAN_13:8901058003017", 1000, "EAN_13:8901058003017", 4000), false);
});

test("API client parses v2.0.0 provisional payloads, water_zero_declared, 429 Retry-After, and network failures", async () => {
  const sample = makeSampleProduct();
  const parsed = parseProductResponse(sample);
  assert.equal(parsed.scoring?.engine_version, "v2.0.0");
  assert.equal(parsed.scoring?.score, "60.00");

  const water = parseProductResponse(
    makeSampleProduct({
      scoring: {
        ...sample.scoring!,
        profile: "plain_drinking_water_100ml",
        basis: "100ml",
        sugar_basis: "water_zero_declared",
        score: "80.00",
        grade: "A",
        negative_points: 0,
        positive_points_min: 0,
        positive_points_max: 0,
        protein_capped: false,
      },
    })
  );
  assert.equal(water.scoring?.sugar_basis, "water_zero_declared");

  const rateLimited = await fetchProductByBarcode("8901058003017", {
    baseUrl: "http://localhost:8000",
    fetchImpl: async () =>
      new Response(
        JSON.stringify({ error: { code: "HTTP_RATE_LIMITED", message: "Slow down", details: null } }),
        { status: 429, headers: { "Retry-After": "12" } }
      ),
  });
  assert.equal(rateLimited.ok, false);
  if (!rateLimited.ok) {
    assert.equal(rateLimited.kind, "http_rate_limited");
    assert.equal(rateLimited.retryAfterSeconds, 12);
    const ui = getProductErrorPresentation(rateLimited);
    assert.match(ui.guidance, /12 seconds/);
  }

  const offline = await fetchProductByBarcode("8901058003017", {
    baseUrl: "http://localhost:8000",
    fetchImpl: async () => {
      throw new TypeError("Network request failed");
    },
  });
  assert.equal(offline.ok, false);
  if (!offline.ok) {
    assert.equal(offline.kind, "network_error");
  }
});

test("personalization reorders top 4 insights without ever mutating nutrition scores or grades", () => {
  const product = makeSampleProduct();
  const scoringSummary = formatScoringSummary(product.scoring);
  const gauge = buildGaugeDisplayModel(scoringSummary);
  assert.equal(gauge.centerValueText, "6.0");
  assert.equal(gauge.centerUnitText, "/ 10");
  assert.equal(gauge.activeGrade, "B");
  assert.equal(formatScoreOutOf10("60.00"), "6.0");
  assert.equal(formatScoreOutOf10("79.99"), "7.9");
  assert.equal(formatScoreOutOf10("79.95"), "7.9");
  assert.equal(formatScoreOutOf10("79.90"), "7.9");
  assert.equal(formatScoreOutOf10("79.50"), "7.9");
  assert.equal(formatScoreOutOf10("79.49"), "7.9");
  assert.equal(formatScoreOutOf10("80.00"), "8.0");
  assert.equal(formatScoreOutOf10("59.99"), "5.9");
  assert.equal(formatScoreOutOf10("39.99"), "3.9");
  assert.equal(formatScoreOutOf10("40.00"), "4.0");
  assert.equal(formatScoreOutOf10("19.99"), "1.9");
  assert.equal(formatScoreOutOf10("20.00"), "2.0");
  assert.equal(formatScoreOutOf10("69.99"), "7.0");
  assert.equal(formatScoreOutOf10("71.00"), "7.1");
  assert.equal(formatScoreOutOf10("89.00"), "8.9");
  assert.equal(formatScoreOutOf10("81.00"), "8.1");
  assert.equal(formatScoreOutOf10("90.00"), "9.0");
  assert.equal(formatScoreOutOf10("45.00"), "4.5");

  const fitnessTop4 = buildPersonalizedInsights(product, scoringSummary, {
    onboardingCompleted: true,
    interests: ["fitness_gym"],
    updatedAt: "2026-12-28T17:00:00Z",
  });
  assert.equal(fitnessTop4.length, 4);
  assert.equal(fitnessTop4[0].id, "protein");
  assert.equal(fitnessTop4[1].id, "energy");

  const foodieTop4 = buildPersonalizedInsights(product, scoringSummary, {
    onboardingCompleted: true,
    interests: ["foodie"],
    updatedAt: "2026-12-28T17:00:00Z",
  });
  assert.equal(foodieTop4.length, 4);
  assert.equal(foodieTop4[0].id, "ingredients");
  assert.equal(foodieTop4[1].id, "allergens");

  const healthTop4 = buildPersonalizedInsights(product, scoringSummary, {
    onboardingCompleted: true,
    interests: ["health_conscious"],
    updatedAt: "2026-12-28T17:00:00Z",
  });
  assert.equal(healthTop4[0].id, "added_sugars");
  assert.equal(healthTop4[1].id, "sodium");

  const caffeineTop4 = buildPersonalizedInsights(product, scoringSummary, {
    onboardingCompleted: true,
    interests: ["caffeine_conscious"],
    updatedAt: "2026-12-28T17:00:00Z",
  });
  assert.equal(caffeineTop4[0].id, "sweeteners_alerts");
  assert.equal(caffeineTop4[1].id, "added_sugars");

  // Score and grade remain untouched across all user interest combinations
  assert.equal(product.scoring?.score, "60.00");
  assert.equal(product.scoring?.grade, "B");
});

test("formatters cover all 34 withholding codes, contaminated ingredient suppression, and compare basis checks", () => {
  assert.equal(Object.keys(WITHHOLDING_REASON_EXPLANATIONS).length, 34);
  assert.equal(
    getWithholdingReasonExplanation("non_nutritive_sweeteners_not_scored").code,
    "non_nutritive_sweeteners_not_scored"
  );

  const contaminated = formatIngredients([
    {
      language: "en",
      raw_text: "Semolina. Marketed by Nestle.",
      parse_status: "parsed",
      source_name: "open_food_facts",
      parsed_items: [
        {
          position: 1,
          id: "en:semolina",
          text: "Semolina",
          percent: null,
          percent_estimate: "85",
          percent_min: null,
          percent_max: null,
          raw_percentages: {},
          vegan: null,
          vegetarian: null,
          from_palm_oil: null,
          is_in_taxonomy: true,
          sub_ingredients: [],
        },
        {
          position: 2,
          id: "en:marketed-by-nestle",
          text: "Marketed by Nestle",
          percent: null,
          percent_estimate: "15",
          percent_min: null,
          percent_max: null,
          raw_percentages: {},
          vegan: null,
          vegetarian: null,
          from_palm_oil: null,
          is_in_taxonomy: false,
          sub_ingredients: [],
        },
      ],
    },
  ]);
  assert.equal(contaminated[0].hasContaminatedNodes, true);
  assert.equal(contaminated[0].nodes[0].percentEstimate, null);

  const solid = makeSampleProduct();
  const drink = makeSampleProduct({
    gtin14: "05449000000996",
    barcode: "5449000000996",
    nutrition: {
      facts: [
        {
          nutrient_key: "energy_kcal",
          basis: "100ml",
          value: "42.0000",
          reported_value: null,
          unit: "kcal",
          data_state: "known",
          value_origin: "declared",
          source_name: "open_food_facts",
          raw_value_text: "42",
          raw_unit: "kcal",
          issue: null,
        },
      ],
      missing_fields: [],
    },
    scoring: {
      ...solid.scoring!,
      profile: "non_dairy_beverages_100ml",
      basis: "100ml",
    },
  });
  const cmp = buildPairwiseComparison(solid, drink);
  assert.equal(cmp?.hasBasisMismatch, true);
  assert.equal(cmp?.scoresDirectlyComparable, false);
});

test("storage-core persists preferences, recent scans, and safe API overrides", async () => {
  const mem = new Map<string, string>();
  const adapter: KeyValueStorageAdapter = {
    getItem: async (k) => mem.get(k) ?? null,
    setItem: async (k, v) => {
      mem.set(k, v);
    },
    removeItem: async (k) => {
      mem.delete(k);
    },
  };

  assert.deepEqual(await loadUserPreferencesWithAdapter(adapter), DEFAULT_USER_PREFERENCES);
  await saveUserPreferencesWithAdapter(
    {
      onboardingCompleted: true,
      interests: ["fitness_gym", "caffeine_conscious"],
      updatedAt: "2026-12-28T17:10:00Z",
    },
    adapter
  );
  const loaded = await loadUserPreferencesWithAdapter(adapter);
  assert.equal(loaded.onboardingCompleted, true);
  assert.deepEqual(loaded.interests, ["fitness_gym", "caffeine_conscious"]);

  await saveRecentScanWithAdapter(
    {
      barcode: "8901058003017",
      name: "Pazzta Masala Penne",
      brand: "Maggi",
      grade: "B",
      score: "60.00",
      scoreable: true,
      scannedAt: "2026-12-28T17:10:00Z",
    },
    adapter
  );
  assert.equal((await loadRecentScansWithAdapter(adapter)).length, 1);

  await saveApiUrlOverrideWithAdapter("https://api.owlsnest.example/", adapter);
  assert.equal(await loadApiUrlOverrideWithAdapter(adapter), "https://api.owlsnest.example");
  assert.equal(isSafeHttpUrl("https://images.openfoodfacts.org/x.jpg"), true);
  assert.equal(isSafeHttpUrl("javascript:alert(1)"), false);
});

test("mobile consumer simplification displays /10 unrated states and evidence-based warnings consistently with web", () => {
  const missingScore = formatScoringSummary(null);
  assert.equal(missingScore.scoreHeadline, "Not enough reliable data to rate");
  const missingGauge = buildGaugeDisplayModel(missingScore);
  assert.equal(missingGauge.centerValueText, "No rating");
  assert.equal(missingGauge.gradeText, "Not enough reliable data to rate");

  const sample = makeSampleProduct();
  const sampleWarnings = buildConsumerWarnings(sample);
  assert.ok(sampleWarnings.some((w) => w.id === "nutrient-high-sodium"));
  assert.ok(sampleWarnings.some((w) => w.id === "allergen-contains-reported"));

  const conflictingSodium = makeSampleProduct({
    nutrition: {
      ...sample.nutrition,
      facts: sample.nutrition.facts.map((f) =>
        f.nutrient_key === "sodium"
          ? { ...f, value: null, data_state: "conflicting" }
          : f
      ),
    },
  });
  const conflictWarnings = buildConsumerWarnings(conflictingSodium);
  assert.ok(!conflictWarnings.some((w) => w.id === "nutrient-high-sodium"));
  assert.ok(conflictWarnings.some((w) => w.id === "dq-conflicting-nutrition"));

  const dqErrorProduct = makeSampleProduct({
    data_quality: {
      ...sample.data_quality,
      warnings: ["v36_modifier_excluded:100g:energy_kj:~"],
      errors: ["off_dq_error:en:energy-mismatch"],
    },
  });
  assert.ok(
    buildConsumerWarnings(dqErrorProduct).some(
      (w) => w.id === "dq-source-quality-errors"
    )
  );

  const positives = buildPositiveHighlights(sample);
  const posIds = new Set(positives.map((p) => p.id));
  assert.ok(posIds.has("positive-protein"));
  assert.ok(posIds.has("positive-fiber"));
  assert.ok(posIds.has("positive-low-sat-fat"));
});

test("mobile v3.0.0 contract supports governed dynamic profiles, engine_family, and three-state scoreability", () => {
  const sample = makeSampleProduct();
  const parsed = parseProductResponse({
    ...sample,
    scoring: {
      engine_version: "v3.0.0",
      scoreable: true,
      profile: "produce_fruit_solids_100g",
      engine_family: "solid_core",
      scoreability_tier: "partial",
      profile_label: "Fruit & fruit prep (per 100 g)",
      basis: "100g",
      sugar_basis: "intrinsic_fruit_sugars",
      is_interval: false,
      score: "82.00",
      score_min: null,
      score_max: null,
      grade: "A",
      grade_min: null,
      grade_max: null,
      withholding_reason: null,
      missing_inputs: ["100g:added_sugars"],
      warnings: ["intrinsic_fruit_sugars_excluded"],
      negative_points: 7,
      positive_points_min: 2,
      positive_points_max: 2,
      protein_capped: false,
      classification_domain: "human_edible",
      category_id: "provisional_fruit_solids_100g",
      policy_status: "provisional_launch",
      direct_coverage_percent: "83.33",
      effective_coverage_percent: "83.33",
      coverage_tier: "high_partial",
      available_dimensions_count: 5,
      total_dimensions_count: 6,
      dimension_breakdown: {
        energy: "direct_label",
        saturated_fat: "direct_label",
        sugars_metric: "missing",
        sodium: "direct_label",
        fiber: "direct_label",
        proteins: "direct_label",
      },
      score_floor: "82.00",
      score_ceiling: "82.00",
      explanation_summary: "Intrinsic fruit sugars were not penalized as added sugars.",
      computed_at: "2026-12-29T12:00:00Z",
      disclaimer: "Provisional OWL disclaimer.",
    },
  });
  assert.equal(parsed.scoring?.engine_family, "solid_core");
  assert.equal(parsed.scoring?.scoreability_tier, "partial");

  const summary = formatScoringSummary(parsed.scoring);
  assert.equal(summary.scoreabilityTier, "partial");
  assert.equal(summary.scoreabilityLabel, "Partial-Data Score");
  assert.equal(summary.profileLabel, "Fruit & fruit prep (per 100 g)");
  assert.equal(summary.coverageBadgeLabel, "Partial label data (5/6)");

  // Legacy v2.0.0 payload without scoreability_tier must NOT default to "reliable"
  const legacyV2Summary = formatScoringSummary({
    engine_version: "v2.0.0",
    scoreable: true,
    profile: "general_solid_foods_100g",
    basis: "100g",
    sugar_basis: "added_sugars",
    is_interval: false,
    score: "60.00",
    score_min: null,
    score_max: null,
    grade: "B",
    grade_min: null,
    grade_max: null,
    withholding_reason: null,
    missing_inputs: [],
    warnings: [],
    negative_points: 10,
    positive_points_min: 2,
    positive_points_max: 2,
    protein_capped: false,
    computed_at: "2026-12-29T12:00:00Z",
    disclaimer: "Provisional OWL disclaimer.",
  });
  assert.equal(legacyV2Summary.score10, "6.0");
  assert.equal(legacyV2Summary.scoreabilityTier, null);
  assert.equal(legacyV2Summary.scoreabilityLabel, "Legacy OWL Score");

  const reliableSummary = formatScoringSummary({
    engine_version: "v3.0.0",
    scoreable: true,
    profile: "general_solid_foods_100g",
    engine_family: "solid_core",
    scoreability_tier: "reliable",
    basis: "100g",
    sugar_basis: "added_sugars",
    is_interval: false,
    score: "84.00",
    score_min: null,
    score_max: null,
    grade: "A",
    grade_min: null,
    grade_max: null,
    withholding_reason: null,
    missing_inputs: [],
    warnings: [],
    negative_points: 4,
    positive_points_min: 4,
    positive_points_max: 4,
    protein_capped: false,
    computed_at: "2026-12-29T12:00:00Z",
    disclaimer: "Provisional OWL disclaimer.",
  });
  assert.equal(reliableSummary.scoreabilityTier, "reliable");
  assert.equal(reliableSummary.scoreabilityLabel, "Reliable Score");

  const insufficientSummary = formatScoringSummary({
    engine_version: "v3.0.0",
    scoreable: false,
    profile: "general_solid_foods_100g",
    engine_family: "solid_core",
    scoreability_tier: "insufficient",
    basis: "100g",
    sugar_basis: null,
    is_interval: false,
    score: null,
    score_min: null,
    score_max: null,
    grade: null,
    grade_min: null,
    grade_max: null,
    withholding_reason: "insufficient_available_nutrients",
    missing_inputs: ["100g:energy_kj"],
    warnings: [],
    negative_points: null,
    positive_points_min: null,
    positive_points_max: null,
    protein_capped: false,
    computed_at: "2026-12-29T12:00:00Z",
    disclaimer: "Provisional OWL disclaimer.",
  });
  assert.equal(insufficientSummary.score10, null);
  assert.equal(insufficientSummary.scoreabilityTier, "insufficient");

  const deferredSummary = formatScoringSummary({
    engine_version: "v3.0.0",
    scoreable: false,
    profile: null,
    engine_family: null,
    scoreability_tier: "insufficient",
    basis: null,
    sugar_basis: null,
    is_interval: false,
    score: null,
    score_min: null,
    score_max: null,
    grade: null,
    grade_min: null,
    grade_max: null,
    withholding_reason: "category_pending_scientific_review",
    missing_inputs: [],
    warnings: [],
    negative_points: null,
    positive_points_min: null,
    positive_points_max: null,
    protein_capped: false,
    computed_at: "2026-12-29T12:00:00Z",
    disclaimer: "Provisional OWL disclaimer.",
  });
  assert.equal(deferredSummary.score10, null);
  assert.equal(deferredSummary.scoreHeadline, "Not rated");
  assert.equal(deferredSummary.scoreabilityTier, "insufficient");
});

test("mobile policy-cap disclosure, point explanationSummary, and generic fallback match web rules", () => {
  const baseV3 = {
    engine_version: "v3.0.0" as const,
    scoreable: true,
    profile: "general_solid_foods_100g",
    engine_family: "solid_core" as const,
    basis: "100g" as const,
    sugar_basis: "added_sugars" as const,
    withholding_reason: null,
    negative_points: 6,
    positive_points_min: 10,
    positive_points_max: 10,
    protein_capped: false,
    computed_at: "2026-12-29T12:00:00Z",
    disclaimer: "Provisional OWL disclaimer.",
  };

  // Shared canonical disclosure strings across web and mobile
  assert.equal(PARTIAL_NEGATIVE_POLICY_CAP_WARNING, "grade_capped_to_b_partial_negative_coverage");
  assert.equal(PARTIAL_NEGATIVE_POLICY_CAP_BADGE_LABEL, "Capped below top tier");
  assert.equal(
    PARTIAL_NEGATIVE_POLICY_CAP_DISCLOSURE,
    "Capped below top tier (Grade B) because key negative label nutrients are missing (missing values are not treated as zero)."
  );

  // 1 & 5. Partial point score with policy-cap warning & explanationSummary
  const cappedPointSummary = formatScoringSummary({
    ...baseV3,
    scoreability_tier: "partial",
    is_interval: false,
    score: "79.99",
    score_min: null,
    score_max: null,
    grade: "B",
    grade_min: null,
    grade_max: null,
    missing_inputs: ["100g:sodium"],
    warnings: [PARTIAL_NEGATIVE_POLICY_CAP_WARNING],
    coverage_tier: "high_partial",
    available_dimensions_count: 5,
    total_dimensions_count: 6,
    score_floor: "64.00",
    score_ceiling: "79.99",
    explanation_summary:
      "Calculated from 5 of 6 core nutrients; without assuming missing values are zero (missing: Sodium / salt).",
  });
  assert.equal(cappedPointSummary.scoreabilityTier, "partial");
  assert.equal(cappedPointSummary.grade, "B");
  assert.equal(cappedPointSummary.isPolicyCappedBelowTopTier, true);
  assert.equal(cappedPointSummary.policyCapBadgeLabel, "Capped below top tier");
  const cappedInterp = buildScoreInterpretation(cappedPointSummary);
  assert.equal(cappedInterp.headline, "7.9 / 10 — Balanced overall");
  assert.ok(cappedInterp.body.includes("Calculated from 5 of 6 core nutrients"));
  assert.ok(cappedInterp.body.includes("Estimated range with missing items: 6.4–7.9 / 10."));
  assert.ok(cappedInterp.body.includes(PARTIAL_NEGATIVE_POLICY_CAP_DISCLOSURE));

  // 2. Partial point score WITHOUT policy-cap warning
  const uncappedPartial = formatScoringSummary({
    ...baseV3,
    scoreability_tier: "partial",
    is_interval: false,
    score: "66.00",
    score_min: null,
    score_max: null,
    grade: "B",
    grade_min: null,
    grade_max: null,
    missing_inputs: ["100g:sodium"],
    warnings: [],
    explanation_summary: "Calculated from 5 of 6 core nutrients.",
  });
  assert.equal(uncappedPartial.isPolicyCappedBelowTopTier, false);
  assert.equal(uncappedPartial.policyCapBadgeLabel, null);
  assert.equal(uncappedPartial.policyCapNotice, null);
  assert.equal(
    buildScoreInterpretation(uncappedPartial).body.includes("Capped below top tier"),
    false
  );

  // 3. Partial interval score WITH policy-cap warning
  const cappedInterval = formatScoringSummary({
    ...baseV3,
    scoreability_tier: "partial",
    is_interval: true,
    score: null,
    score_min: "64.00",
    score_max: "79.99",
    grade: null,
    grade_min: "B",
    grade_max: "B",
    missing_inputs: ["100g:sodium"],
    warnings: [PARTIAL_NEGATIVE_POLICY_CAP_WARNING],
  });
  assert.equal(cappedInterval.isPolicyCappedBelowTopTier, true);
  assert.ok(
    buildScoreInterpretation(cappedInterval).body.includes(
      PARTIAL_NEGATIVE_POLICY_CAP_DISCLOSURE
    )
  );

  // 4. Reliable score WITHOUT policy-cap warning
  const reliableSummary = formatScoringSummary({
    ...baseV3,
    scoreability_tier: "reliable",
    is_interval: false,
    score: "84.00",
    score_min: null,
    score_max: null,
    grade: "A",
    grade_min: null,
    grade_max: null,
    missing_inputs: [],
    warnings: [],
    explanation_summary: "Calculated from 6 of 6 core nutrients.",
  });
  assert.equal(reliableSummary.isPolicyCappedBelowTopTier, false);
  assert.equal(reliableSummary.policyCapBadgeLabel, null);
  assert.equal(
    buildScoreInterpretation(reliableSummary).body,
    "Calculated from 6 of 6 core nutrients."
  );

  // 6a. Generic fallback when explanationSummary is absent & all 6 metrics present
  const fallbackComplete = formatScoringSummary({
    ...baseV3,
    engine_version: "v2.0.0",
    scoreability_tier: undefined,
    is_interval: false,
    score: "60.00",
    score_min: null,
    score_max: null,
    grade: "B",
    grade_min: null,
    grade_max: null,
    missing_inputs: [],
    warnings: [],
    explanation_summary: null,
  });
  assert.equal(
    buildScoreInterpretation(fallbackComplete).body,
    "Rated 6.0 out of 10 from per 100 g food calories, saturated fat, added sugars, sodium, fiber, and protein."
  );

  // 6b. Generic fallback when explanationSummary is absent & missing_inputs is non-empty
  //     must NOT claim missing nutrients are available
  const fallbackWithMissing = formatScoringSummary({
    ...baseV3,
    scoreability_tier: "partial",
    is_interval: false,
    score: "70.00",
    score_min: null,
    score_max: null,
    grade: "B",
    grade_min: null,
    grade_max: null,
    missing_inputs: ["100g:sodium"],
    warnings: [],
    explanation_summary: null,
  });
  const missingInterp = buildScoreInterpretation(fallbackWithMissing);
  assert.ok(missingInterp.body.includes("missing: Sodium (per 100 g)"));
  assert.equal(
    missingInterp.body.includes("calories, saturated fat, added sugars, sodium, fiber, and protein"),
    false
  );
});

test("Stage 2B mobile helpers format category chips, caffeine/cholesterol labels, and Stage 2B profile labels", () => {
  assert.deepEqual(
    formatCategoryTagsForDisplay(["en:food", "en:dairy-milks", "en:whole-milks"]),
    ["Dairy milks", "Whole milks"]
  );
  assert.equal(formatNutrientLabel("caffeine"), "Caffeine");
  assert.equal(formatNutrientLabel("cholesterol"), "Cholesterol");
  const oilSummary = formatScoringSummary({
    engine_version: "v3.0.0",
    scoreable: true,
    profile: "oils_and_fats_100g",
    engine_family: "fats_nuts_seeds",
    scoreability_tier: "reliable",
    basis: "100g",
    sugar_basis: "added_sugars",
    is_interval: false,
    score: "68.00",
    score_min: null,
    score_max: null,
    grade: "B",
    grade_min: null,
    grade_max: null,
    withholding_reason: null,
    missing_inputs: [],
    warnings: [],
    negative_points: 6,
    positive_points_min: 0,
    positive_points_max: 0,
    protein_capped: false,
    computed_at: "2026-12-29T12:00:00Z",
    disclaimer: "Provisional",
  });
  assert.equal(oilSummary.profileLabel, "Oils & solid fats (per 100 g)");
});

test("Stage 2B mobile NNS penalty signal, caffeine/cholesterol highlights, and non-NNS negative check", () => {
  const nnsBeverage = makeSampleProduct({
    ingredients: [],
    nutrition: {
      facts: [
        {
          nutrient_key: "caffeine",
          basis: "100ml",
          value: "0.0320",
          reported_value: null,
          unit: "g",
          data_state: "known",
          value_origin: "declared",
          source_name: "open_food_facts",
          raw_value_text: "0.032",
          raw_unit: "g",
          issue: null,
        },
        {
          nutrient_key: "cholesterol",
          basis: "100ml",
          value: "0.0150",
          reported_value: null,
          unit: "g",
          data_state: "known",
          value_origin: "declared",
          source_name: "open_food_facts",
          raw_value_text: "0.015",
          raw_unit: "g",
          issue: null,
        },
      ],
      missing_fields: [],
    },
    scoring: {
      engine_version: "v3.0.0",
      scoreable: true,
      profile: "non_dairy_beverages_100ml",
      engine_family: "beverage",
      scoreability_tier: "reliable",
      basis: "100ml",
      sugar_basis: "added_sugars",
      is_interval: false,
      score: "56.00",
      score_min: null,
      score_max: null,
      grade: "C",
      grade_min: null,
      grade_max: null,
      withholding_reason: null,
      missing_inputs: [],
      warnings: ["nns_penalty_applied"],
      negative_points: 12,
      positive_points_min: 0,
      positive_points_max: 0,
      protein_capped: false,
      computed_at: "2026-12-29T12:00:00Z",
      disclaimer: "Provisional",
    },
  });

  const warnings = buildConsumerWarnings(nnsBeverage);
  const nnsWarning = warnings.find(
    (w) => w.id === "ingredient-artificial-sweeteners"
  );
  assert.ok(nnsWarning);
  assert.equal(nnsWarning.evidenceType, "source_reported");
  assert.ok(warnings.some((w) => w.id === "nutrient-high-caffeine"));

  const summary = formatScoringSummary(nnsBeverage.scoring);
  const highlights = buildOptionalNutritionHighlights(
    nnsBeverage.nutrition,
    summary
  );
  assert.deepEqual(
    highlights.map((h) => [h.label, h.valueText]),
    [
      ["Caffeine", "0.032 g"],
      ["Cholesterol", "0.015 g"],
    ]
  );

  const insights = buildPersonalizedInsights(nnsBeverage, summary, {
    onboardingCompleted: true,
    interests: ["caffeine_conscious"],
    updatedAt: "2026-12-29T12:00:00Z",
  });
  assert.equal(insights[0].id, "sweeteners_alerts");
  assert.equal(insights[0].valueText, "Non-nutritive sweeteners");
  assert.equal(insights[1].id, "caffeine");
  assert.equal(insights[1].valueText, "0.032 g");

  // Unrated regular beverage without NNS warnings/ingredients must stay negative on NNS
  const plainMissingBev = makeSampleProduct({
    ingredients: [],
    scoring: null,
  });
  assert.equal(
    buildConsumerWarnings(plainMissingBev).some(
      (w) => w.id === "ingredient-artificial-sweeteners"
    ),
    false
  );
  assert.equal(
    buildOptionalNutritionHighlights(plainMissingBev.nutrition, formatScoringSummary(null))
      .length,
    0
  );
});

test("GRADE_SCALE_BANDS_E_TO_A matches synchronized cohesive gradient palette", () => {
  assert.deepEqual(
    GRADE_SCALE_BANDS_E_TO_A.map((b) => [b.grade, b.lightStrokeHex]),
    [
      ["E", "#F04438"],
      ["D", "#FF7A1A"],
      ["C", "#FFC928"],
      ["B", "#9BCB35"],
      ["A", "#279447"],
    ]
  );
});

test("mobile API and formatters support ai_assisted scoring fields, caps, citations, and legacy compatibility", () => {
  const base = makeSampleProduct();
  const parsedAi = parseProductResponse({
    ...base,
    scoring: {
      engine_version: "v3.0.0",
      scoreable: true,
      profile: "chips_savoury_snacks_100g",
      engine_family: "solid_core",
      scoreability_tier: "partial",
      basis: "100g",
      sugar_basis: "added_sugars",
      is_interval: false,
      score: "79.99",
      score_min: null,
      score_max: null,
      grade: "B",
      grade_min: null,
      grade_max: null,
      withholding_reason: null,
      missing_inputs: ["100g:saturated_fat"],
      warnings: [
        "grade_capped_to_b_partial_negative_coverage",
        "category_resolved_via_ai_evidence",
        "grade_capped_to_b_ai_category_recovery",
      ],
      negative_points: 5,
      positive_points_min: 1,
      positive_points_max: 1,
      protein_capped: false,
      evaluation_pathway: "ai_assisted",
      ai_methodology_version: "ai-fallback-v1.0.0",
      category_resolution_explanation:
        "Resolved as savoury snack from ingredients text.",
      category_evidence_citations: [
        { field: "ingredients_text", quote: "Potato, Gram Flour" },
      ],
      explanation_summary:
        "Scored from available metrics. Category resolved using verified metadata evidence.",
      computed_at: "2026-12-30T12:00:00Z",
      disclaimer: "Provisional",
    },
  });

  assert.equal(parsedAi.scoring?.evaluation_pathway, "ai_assisted");
  assert.equal(parsedAi.scoring?.ai_methodology_version, "ai-fallback-v1.0.0");
  assert.deepEqual(parsedAi.scoring?.category_evidence_citations, [
    { field: "ingredients_text", quote: "Potato, Gram Flour" },
  ]);

  const combinedSummary = formatScoringSummary(parsedAi.scoring);
  assert.equal(combinedSummary.isAiAssisted, true);
  assert.equal(combinedSummary.isPolicyCappedBelowTopTier, true);
  assert.equal(combinedSummary.policyCapNotice, COMBINED_POLICY_CAP_DISCLOSURE);
  assert.deepEqual(combinedSummary.categoryEvidenceCitations, [
    {
      field: "ingredients_text",
      fieldLabel: "Ingredients text",
      quote: "Potato, Gram Flour",
    },
  ]);
  const interp = buildScoreInterpretation(combinedSummary);
  assert.ok(interp.body.includes(COMBINED_POLICY_CAP_DISCLOSURE));

  // AI cap alone (without missing negative nutrients)
  const aiCapOnlySummary = formatScoringSummary({
    ...parsedAi.scoring!,
    scoreability_tier: "reliable",
    missing_inputs: [],
    warnings: [
      "category_resolved_via_ai_evidence",
      "grade_capped_to_b_ai_category_recovery",
    ],
  });
  assert.equal(aiCapOnlySummary.policyCapNotice, AI_CATEGORY_POLICY_CAP_DISCLOSURE);

  // Reject invalid ai_assisted without ai_methodology_version
  assert.throws(
    () =>
      parseProductResponse({
        ...base,
        scoring: {
          ...parsedAi.scoring,
          ai_methodology_version: null,
        },
      }),
    /must define scoring\.ai_methodology_version/
  );
});
