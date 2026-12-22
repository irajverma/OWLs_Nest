import test from "node:test";
import assert from "node:assert/strict";

import {
  buildCompareUrl,
  buildPairwiseComparison,
  parseCompareSearchParams,
} from "../lib/compare";
import type { ProductRouteViewModel } from "../lib/product-view";
import type { ProductResponse } from "../lib/types";

function makeBaseProduct(overrides: Partial<ProductResponse> = {}): ProductResponse {
  return {
    gtin14: "03017620422003",
    barcode: "3017620422003",
    barcode_format: "EAN_13",
    product_type: "food",
    identity: {
      name: "Whole Crackers",
      brand: "OWL Bakery",
      generic_name: null,
      quantity_text: "250 g",
      serving_size_text: "25 g",
      serving_quantity: "25.000",
      serving_quantity_unit: "g",
      image_url: null,
      image_thumb_url: null,
      primary_lang: "en",
      countries_tags: ["en:france"],
      languages_tags: ["en:english"],
    },
    nutrition: {
      facts: [
        {
          nutrient_key: "salt",
          basis: "100g",
          value: "0.0000",
          reported_value: null,
          unit: "g",
          data_state: "known",
          value_origin: "declared",
          source_name: "open_food_facts",
          raw_value_text: "0",
          raw_unit: "g",
          issue: null,
        },
        {
          nutrient_key: "fiber",
          basis: "100g",
          value: null,
          reported_value: null,
          unit: null,
          data_state: "unknown",
          value_origin: "none",
          source_name: "open_food_facts",
          raw_value_text: null,
          raw_unit: null,
          issue: null,
        },
      ],
      missing_fields: ["100g:fiber"],
    },
    ingredients: [],
    allergens: {
      items: [],
      conflicts: [],
    },
    scoring: null,
    data_quality: {
      source_completeness_score: "0.7500",
      source_completeness_origin: "open_food_facts_checklist",
      field_states: { nutrition: "partial" },
      warnings: [],
      errors: [],
    },
    provenance: {
      source_name: "open_food_facts",
      source_api_version: "v3.6",
      source_product_id: "3017620422003",
      source_schema_version: 1004,
      source_language: "en",
      source_last_modified_at: null,
      retrieved_at: "2026-12-22T12:00:00Z",
      normalized_at: "2026-12-22T12:00:00Z",
      expires_at: "2027-01-21T12:00:00Z",
      source_status: "active",
      last_refresh_status: "success",
      cache_status: "fresh_hit",
      freshness_warning: false,
      stale_reason: null,
      attribution: "OFF",
      disclaimer: "Disclaimer",
    },
    ...overrides,
  };
}

test("parseCompareSearchParams and buildCompareUrl decode and encode safely", () => {
  assert.deepEqual(
    parseCompareSearchParams({ a: " 3017620422003 ", b: ["012345678905"] }),
    { barcodeA: "3017620422003", barcodeB: "012345678905" }
  );
  assert.equal(buildCompareUrl("3017620422003", null), "/compare?a=3017620422003");
  assert.equal(
    buildCompareUrl("3017620422003", "012345678905"),
    "/compare?a=3017620422003&b=012345678905"
  );
});

test("buildPairwiseComparison detects 100g vs 100ml basis mismatch and handles withholding", () => {
  const solid: ProductRouteViewModel = {
    kind: "ok",
    submittedBarcode: "3017620422003",
    product: makeBaseProduct({
      scoring: {
        engine_version: "v1.1.0",
        scoreable: true,
        profile: "general_solid_foods_100g",
        basis: "100g",
        sugar_basis: "added_sugars",
        is_interval: false,
        score: "80.00",
        score_min: null,
        score_max: null,
        grade: "A",
        grade_min: null,
        grade_max: null,
        withholding_reason: null,
        missing_inputs: [],
        warnings: [],
        negative_points: 5,
        positive_points_min: 5,
        positive_points_max: 5,
        protein_capped: false,
        computed_at: "2026-12-22T12:00:00Z",
        disclaimer: "Provisional",
      },
    }),
  };

  const beverage: ProductRouteViewModel = {
    kind: "ok",
    submittedBarcode: "012345678905",
    product: makeBaseProduct({
      gtin14: "00012345678905",
      barcode: "012345678905",
      barcode_format: "UPC_A",
      nutrition: {
        facts: [
          {
            nutrient_key: "sugars",
            basis: "100ml",
            value: "4.5000",
            reported_value: null,
            unit: "g",
            data_state: "known",
            value_origin: "declared",
            source_name: "open_food_facts",
            raw_value_text: "4.5",
            raw_unit: "g",
            issue: null,
          },
        ],
        missing_fields: [],
      },
      scoring: {
        engine_version: "v1.1.0",
        scoreable: true,
        profile: "non_dairy_beverages_100ml",
        basis: "100ml",
        sugar_basis: "added_sugars",
        is_interval: false,
        score: "72.00",
        score_min: null,
        score_max: null,
        grade: "B",
        grade_min: null,
        grade_max: null,
        withholding_reason: null,
        missing_inputs: [],
        warnings: [],
        negative_points: 4,
        positive_points_min: 0,
        positive_points_max: 0,
        protein_capped: false,
        computed_at: "2026-12-22T12:00:00Z",
        disclaimer: "Provisional",
      },
    }),
  };

  const summary = buildPairwiseComparison(solid, beverage);
  assert.ok(summary !== null);
  assert.equal(summary.hasBasisMismatch, true);
  assert.equal(summary.scoresDirectlyComparable, false);
  assert.ok(summary.basisMismatchReason?.includes("Per 100 g"));
  assert.ok(summary.basisMismatchReason?.includes("Per 100 ml"));

  const saltRow = summary.nutritionRows.find((r) => r.nutrientKey === "salt");
  assert.equal(saltRow?.left?.value, "0.0000");
  assert.equal(saltRow?.right, null);

  // One error side returns null pairwise summary so view can display partial error gracefully
  const errorRight: ProductRouteViewModel = {
    kind: "error",
    submittedBarcode: "012345678905",
    failure: {
      ok: false,
      status: 404,
      kind: "not_found",
      error: { code: "PRODUCT_NOT_FOUND", message: "Missing", details: null },
      retryAfterSeconds: null,
    },
    presentation: {
      kind: "not_found",
      code: "PRODUCT_NOT_FOUND",
      httpStatusLabel: "HTTP 404",
      title: "Product not found",
      description: "Not listed",
      guidance: "Try another",
      canRetry: false,
      retryAfterSeconds: null,
      tone: "warning",
    },
  };
  assert.equal(buildPairwiseComparison(solid, errorRight), null);
});
