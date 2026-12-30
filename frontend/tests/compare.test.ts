import test from "node:test";
import assert from "node:assert/strict";

import {
  buildCompareUrl,
  buildPairwiseComparison,
  executeCompareSlotLookup,
  isCacheableCompareView,
  parseCompareSearchParams,
  updateCompareSessionCache,
} from "../lib/compare";
import { loadCompareSlotAction } from "../app/compare/actions";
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
  assert.match(summary.basisMismatchReason ?? "", /per 100 g/i);
  assert.match(summary.basisMismatchReason ?? "", /per 100 ml/i);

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

test("buildPairwiseComparison preserves AI-assisted pathway and Grade B cap disclosures cleanly", () => {
  const deterministicItem: ProductRouteViewModel = {
    kind: "ok",
    submittedBarcode: "3017620422003",
    product: makeBaseProduct({
      barcode: "3017620422003",
      scoring: {
        engine_version: "v3.0.0",
        scoreable: true,
        profile: "biscuits_cookies_100g",
        engine_family: "solid_core",
        scoreability_tier: "reliable",
        basis: "100g",
        sugar_basis: "added_sugars",
        is_interval: false,
        score: "62.00",
        score_min: null,
        score_max: null,
        grade: "C",
        grade_min: null,
        grade_max: null,
        withholding_reason: null,
        missing_inputs: [],
        warnings: [],
        negative_points: 19,
        positive_points_min: 0,
        positive_points_max: 0,
        protein_capped: true,
        computed_at: "2026-12-30T12:00:00Z",
        disclaimer: "Provisional",
      },
    }),
  };
  const aiItem: ProductRouteViewModel = {
    kind: "ok",
    submittedBarcode: "8901414000056",
    product: makeBaseProduct({
      barcode: "8901414000056",
      scoring: {
        engine_version: "v3.0.0",
        scoreable: true,
        profile: "chips_savoury_snacks_100g",
        engine_family: "solid_core",
        scoreability_tier: "reliable",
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
        missing_inputs: [],
        warnings: [
          "category_resolved_via_ai_evidence",
          "grade_capped_to_b_ai_category_recovery",
        ],
        negative_points: 10,
        positive_points_min: 0,
        positive_points_max: 0,
        protein_capped: false,
        evaluation_pathway: "ai_assisted",
        ai_methodology_version: "ai-fallback-v1.0.0",
        category_resolution_explanation:
          "Classified as savoury snack from product name and ingredients.",
        category_evidence_citations: [
          { field: "product_name", quote: "Aloo Bhujia" },
        ],
        computed_at: "2026-12-30T12:00:00Z",
        disclaimer: "Provisional",
      },
    }),
  };

  const summary = buildPairwiseComparison(deterministicItem, aiItem);
  assert.ok(summary !== null);
  assert.equal(summary.scoresDirectlyComparable, true);
  assert.equal(summary.left.scoring.isAiAssisted, false);
  assert.equal(summary.left.scoring.policyCapNotice, null);
  assert.equal(summary.right.scoring.isAiAssisted, true);
  assert.equal(summary.right.scoring.isPolicyCappedBelowTopTier, true);
  assert.match(summary.right.scoring.policyCapNotice ?? "", /79\.99\/100 maximum \(Grade B\)/);
  assert.match(
    summary.right.scoring.aiEvaluationDisclosure ?? "",
    /AI-assisted/
  );

  // Swapping A/B mirrors left and right cleanly without altering scoring, warnings, or provenance
  const swapped = buildPairwiseComparison(aiItem, deterministicItem);
  assert.ok(swapped !== null);
  assert.equal(swapped.scoresDirectlyComparable, summary.scoresDirectlyComparable);
  assert.equal(swapped.left.scoring.isAiAssisted, true);
  assert.equal(swapped.left.scoring.policyCapNotice, summary.right.scoring.policyCapNotice);
  assert.equal(swapped.right.scoring.isAiAssisted, false);
  assert.equal(swapped.right.product.barcode, summary.left.product.barcode);
});

test("Stage 2C-3 Server Action rejects non-string and invalid barcodes without calling backend", async () => {
  let fetchCalls = 0;
  const origFetch = globalThis.fetch;
  globalThis.fetch = (async () => {
    fetchCalls += 1;
    throw new Error("Backend request must not be called for invalid barcodes");
  }) as typeof fetch;

  try {
    const invalidInputs: unknown[] = [
      null,
      undefined,
      12345678,
      { barcode: "3017620422003" },
      ["3017620422003"],
      "",
      "   ",
      "../products",
      "not-a-barcode",
      "00000000",
      "3017620422009", // bad GS1 check digit
      "1".repeat(200),
    ];

    for (const raw of invalidInputs) {
      const view = await loadCompareSlotAction(raw);
      assert.equal(view.kind, "error");
      assert.equal(view.failure.kind, "invalid_barcode");
      assert.equal(view.failure.status, 422);
      assert.equal(view.failure.error.code, "INVALID_BARCODE");
      assert.equal(view.failure.error.details, null);
      assert.equal(view.failure.error.message, view.presentation.description);
      assert.equal(view.presentation.code, "INVALID_BARCODE");
      assert.ok(view.submittedBarcode.length <= 64);
    }
    assert.equal(fetchCalls, 0);
  } finally {
    globalThis.fetch = origFetch;
  }
});

test("Stage 2C-3 Server Action sanitizes internal errors and details while preserving valid and ordinary errors", async () => {
  const secretInternalMsg =
    "connect ECONNREFUSED http://internal-backend.local:8000 sqlalchemy://user:pass@db/prod";

  // 1. Network error must not expose raw internal hostnames/ports/error messages
  const netErrView = await executeCompareSlotLookup("3017620422003", undefined, {
    baseUrl: "http://internal-backend.local:8000",
    fetchImpl: async () => {
      throw new Error(secretInternalMsg);
    },
  });
  assert.equal(netErrView.kind, "error");
  assert.equal(netErrView.submittedBarcode, "3017620422003");
  assert.equal(netErrView.failure.kind, "network_error");
  assert.equal(netErrView.failure.error.details, null);
  assert.equal(netErrView.failure.error.message, netErrView.presentation.description);
  assert.equal(JSON.stringify(netErrView).includes("internal-backend.local"), false);
  assert.equal(JSON.stringify(netErrView).includes("sqlalchemy://"), false);

  // 2. Upstream 500 error must strip raw message and arbitrary details object
  const serverErrView = await executeCompareSlotLookup("3017620422003", undefined, {
    baseUrl: "http://internal-backend.local:8000",
    fetchImpl: async () =>
      new Response(
        JSON.stringify({
          error: {
            code: "INTERNAL_ERROR",
            message: "Traceback (most recent call last): internal stack line 42",
            details: { stack: "secret_trace", upstream_url: "http://10.0.0.9:8000" },
          },
        }),
        { status: 500, headers: { "Content-Type": "application/json" } }
      ),
  });
  assert.equal(serverErrView.kind, "error");
  assert.equal(serverErrView.failure.kind, "internal_error");
  assert.equal(serverErrView.failure.error.code, "INTERNAL_ERROR");
  assert.equal(serverErrView.failure.error.details, null);
  assert.equal(
    serverErrView.failure.error.message,
    serverErrView.presentation.description
  );
  assert.equal(JSON.stringify(serverErrView).includes("secret_trace"), false);
  assert.equal(JSON.stringify(serverErrView).includes("Traceback"), false);

  // 3. Ordinary 404 keeps clean not_found presentation and retryAfterSeconds=null
  const notFoundView = await executeCompareSlotLookup("3017620422003", undefined, {
    baseUrl: "http://localhost:8000",
    fetchImpl: async () =>
      new Response(
        JSON.stringify({
          error: {
            code: "PRODUCT_NOT_FOUND",
            message: "Product not found",
            details: { internal_trace_id: "abc-123" },
          },
        }),
        { status: 404, headers: { "Content-Type": "application/json" } }
      ),
  });
  assert.equal(notFoundView.kind, "error");
  assert.equal(notFoundView.failure.kind, "not_found");
  assert.equal(notFoundView.failure.error.details, null);
  assert.equal(notFoundView.presentation.title, "Product not found");

  // 4. Valid product lookup preserves successful response contract
  const okProduct = makeBaseProduct();
  const okView = await executeCompareSlotLookup(" 3017620422003 ", undefined, {
    baseUrl: "http://localhost:8000",
    fetchImpl: async (url) => {
      assert.match(String(url), /\/api\/v1\/products\/3017620422003$/);
      return new Response(JSON.stringify(okProduct), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      });
    },
  });
  assert.equal(okView.kind, "ok");
  assert.equal(okView.submittedBarcode, "3017620422003");
  assert.equal(okView.product.barcode, "3017620422003");
});

test("Stage 2C-3 Compare cache stores fresh responses only and excludes stale_fallback or freshness_warning", () => {
  const freshOk: ProductRouteViewModel = {
    kind: "ok",
    submittedBarcode: "3017620422003",
    product: makeBaseProduct({
      barcode: "3017620422003",
      provenance: {
        ...makeBaseProduct().provenance,
        cache_status: "fresh_hit",
        freshness_warning: false,
      },
    }),
  };

  const staleFallbackOk: ProductRouteViewModel = {
    kind: "ok",
    submittedBarcode: "8901058003017",
    product: makeBaseProduct({
      barcode: "8901058003017",
      provenance: {
        ...makeBaseProduct().provenance,
        cache_status: "stale_fallback",
        freshness_warning: false,
      },
    }),
  };

  const freshnessWarnOk: ProductRouteViewModel = {
    kind: "ok",
    submittedBarcode: "8901414000056",
    product: makeBaseProduct({
      barcode: "8901414000056",
      provenance: {
        ...makeBaseProduct().provenance,
        cache_status: "cache_miss_fetched",
        freshness_warning: true,
      },
    }),
  };

  const errorView: ProductRouteViewModel = {
    kind: "error",
    submittedBarcode: "012345678905",
    failure: {
      ok: false,
      status: 503,
      kind: "upstream_unavailable",
      error: { code: "UPSTREAM_UNAVAILABLE", message: "Down", details: null },
      retryAfterSeconds: null,
    },
    presentation: {
      kind: "upstream_unavailable",
      code: "UPSTREAM_UNAVAILABLE",
      httpStatusLabel: "HTTP 503",
      title: "Food database temporarily unavailable",
      description: "Unavailable",
      guidance: "Retry",
      canRetry: true,
      retryAfterSeconds: null,
      tone: "warning",
    },
  };

  assert.equal(isCacheableCompareView(freshOk), true);
  assert.equal(isCacheableCompareView(staleFallbackOk), false);
  assert.equal(isCacheableCompareView(freshnessWarnOk), false);
  assert.equal(isCacheableCompareView(errorView), false);
  assert.equal(isCacheableCompareView(null), false);

  const cacheMap = new Map<string, ProductRouteViewModel>();
  updateCompareSessionCache(
    cacheMap,
    "3017620422003",
    freshOk,
    "8901058003017",
    staleFallbackOk
  );
  assert.equal(cacheMap.has("3017620422003"), true);
  assert.equal(cacheMap.has("8901058003017"), false);

  // If a previously fresh entry later degrades to freshness_warning on refresh, evict it
  const degradedRefresh: ProductRouteViewModel = {
    kind: "ok",
    submittedBarcode: "3017620422003",
    product: makeBaseProduct({
      barcode: "3017620422003",
      provenance: {
        ...makeBaseProduct().provenance,
        cache_status: "stale_fallback",
        freshness_warning: true,
      },
    }),
  };
  updateCompareSessionCache(
    cacheMap,
    "3017620422003",
    degradedRefresh,
    "8901414000056",
    freshnessWarnOk
  );
  assert.equal(cacheMap.has("3017620422003"), false);
  assert.equal(cacheMap.has("8901414000056"), false);
});
