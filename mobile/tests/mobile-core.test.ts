import test from "node:test";
import assert from "node:assert/strict";

import { fetchProductByBarcode, parseProductResponse } from "../src/lib/api";
import { safeValidateBarcode } from "../src/lib/barcode";
import { buildPairwiseComparison } from "../src/lib/compare";
import {
  formatIngredients,
  formatScoreOutOf10,
  formatScoringSummary,
  getWithholdingReasonExplanation,
  WITHHOLDING_REASON_EXPLANATIONS,
} from "../src/lib/formatters";
import { buildConsumerWarnings, buildPositiveHighlights } from "../src/lib/warnings";
import {
  buildPersonalizedInsights,
  DEFAULT_USER_PREFERENCES,
} from "../src/lib/personalization";
import {
  buildGaugeDisplayModel,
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
