import test from "node:test";
import assert from "node:assert/strict";

import {
  buildNutritionBasisSections,
  decodeBarcodeParam,
  formatCacheStatusLabel,
  formatIsoTimestamp,
  formatRefreshStatusLabel,
  formatSourceStatusLabel,
  formatTagLabel,
  getProductErrorPresentation,
  isSafeHttpUrl,
  loadProductForRoute,
} from "../lib/product-view";
import type { ProductNutritionResponse, ProductResponse } from "../lib/types";

function makeJsonResponse(
  body: unknown,
  init: { status?: number; headers?: Record<string, string> } = {}
): Response {
  return new Response(JSON.stringify(body), {
    status: init.status ?? 200,
    headers: {
      "Content-Type": "application/json",
      ...(init.headers ?? {}),
    },
  });
}

function makeRepresentativeProduct(): ProductResponse {
  return {
    gtin14: "03017620422003",
    barcode: "3017620422003",
    barcode_format: "EAN_13",
    product_type: "food",
    identity: {
      name: "Hazelnut Cocoa Spread",
      brand: "Nutella",
      generic_name: "Hazelnut spread with cocoa",
      quantity_text: "400 g",
      serving_size_text: "15 g",
      serving_quantity: "15.0000",
      serving_quantity_unit: "g",
      image_url: "https://images.openfoodfacts.org/images/products/301/762/042/2003/front.jpg",
      image_thumb_url:
        "https://images.openfoodfacts.org/images/products/301/762/042/2003/front.200.jpg",
      primary_lang: "en",
      countries_tags: ["en:france", "en:united-states"],
      languages_tags: ["en:english", "en:french"],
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
          nutrient_key: "energy_kcal",
          basis: "100g",
          value: null,
          reported_value: "539.0000",
          unit: "kcal",
          data_state: "conflicting",
          value_origin: "inferred",
          source_name: "open_food_facts",
          raw_value_text: "539",
          raw_unit: "kcal",
          issue: "energy kcal and kJ differ by > 15%",
        },
        {
          nutrient_key: "sugars",
          basis: "serving",
          value: "8.4000",
          reported_value: null,
          unit: "g",
          data_state: "known",
          value_origin: "inferred",
          source_name: "open_food_facts",
          raw_value_text: "8.4",
          raw_unit: "g",
          issue: null,
        },
      ],
      missing_fields: ["100g:fiber", "100ml:fat"],
    },
    ingredients: [
      {
        language: "en",
        raw_text: "Sugar, Palm Oil, Hazelnuts (13%), Fat-Reduced Cocoa (7.4%).",
        parse_status: "parsed",
        source_name: "open_food_facts",
        parsed_items: [
          {
            position: 1,
            id: "en:sugar",
            text: "Sugar",
            percent: null,
            percent_estimate: "50.0000",
            percent_min: null,
            percent_max: null,
            raw_percentages: {},
            vegan: "yes",
            vegetarian: "yes",
            from_palm_oil: "no",
            sub_ingredients: [
              {
                position: 1,
                id: "en:cane-sugar",
                text: "Cane sugar",
                percent: null,
                percent_estimate: null,
                percent_min: null,
                percent_max: null,
                raw_percentages: {},
                vegan: "yes",
                vegetarian: "yes",
                from_palm_oil: "no",
                sub_ingredients: [],
              },
            ],
          },
        ],
      },
      {
        language: "fr",
        raw_text: "Sucre, huile de palme...",
        parse_status: "raw_only",
        source_name: "open_food_facts",
        parsed_items: null,
      },
    ],
    allergens: {
      items: [
        {
          allergen_tag: "en:nuts",
          allergen_name: "Nuts",
          status: "contains",
          source: "inferred",
          raw_tag: "en:hazelnuts",
        },
        {
          allergen_tag: "en:soybeans",
          allergen_name: "Soybeans",
          status: "may_contain",
          source: "off_tag",
          raw_tag: "en:soybeans",
        },
        {
          allergen_tag: "__all__",
          allergen_name: "Allergen information unknown",
          status: "unknown",
          source: "off_tag",
          raw_tag: null,
        },
      ],
      conflicts: [
        {
          allergen_tag: "en:milk",
          allergen_name: "Milk",
          statuses: ["contains", "may_contain"],
          sources: ["inferred", "off_tag"],
        },
      ],
    },
    scoring: null,
    data_quality: {
      source_completeness_score: "0.7500",
      source_completeness_origin: "open_food_facts_checklist",
      field_states: {
        nutrition: "conflicting",
        ingredients: "parsed",
        allergens: "conflicting",
      },
      warnings: ["energy_kcal_kj_discrepancy"],
      errors: [],
    },
    provenance: {
      source_name: "open_food_facts",
      source_api_version: "v3",
      source_product_id: "3017620422003",
      source_schema_version: 1004,
      source_language: "en",
      source_last_modified_at: "2026-11-01T10:30:00Z",
      retrieved_at: "2026-12-10T18:00:00Z",
      normalized_at: "2026-12-10T18:00:00Z",
      expires_at: "2027-01-09T18:00:00Z",
      source_status: "active",
      last_refresh_status: "failed_timeout",
      cache_status: "stale_fallback",
      freshness_warning: true,
      stale_reason: "upstream_timeout",
      attribution:
        "Product data sourced from Open Food Facts (ODbL 1.0 / DbCL 1.0; images CC-BY-SA).",
      disclaimer:
        "Crowdsourced product information is not automatically manufacturer-verified.",
    },
  };
}

test("decodeBarcodeParam handles valid, padded, and malformed percent-encodings", () => {
  assert.equal(decodeBarcodeParam("3017620422003"), "3017620422003");
  assert.equal(decodeBarcodeParam("%203017620422003%20"), "3017620422003");
  assert.equal(decodeBarcodeParam("%E0%A4%A"), "%E0%A4%A");
});

test("isSafeHttpUrl restricts external image URLs to http/https", () => {
  assert.equal(isSafeHttpUrl("https://images.openfoodfacts.org/front.jpg"), true);
  assert.equal(isSafeHttpUrl("http://localhost:8000/img.png"), true);
  assert.equal(isSafeHttpUrl("javascript:alert(1)"), false);
  assert.equal(isSafeHttpUrl("data:image/png;base64,AAAA"), false);
  assert.equal(isSafeHttpUrl("/relative/path.jpg"), false);
  assert.equal(isSafeHttpUrl(null), false);
});

test("formatTagLabel and formatIsoTimestamp normalize tags and UTC dates deterministically", () => {
  assert.equal(formatTagLabel("en:united-states"), "United States");
  assert.equal(
    formatTagLabel("open_food_facts_checklist"),
    "Open Food Facts Checklist"
  );
  assert.equal(formatIsoTimestamp("2026-12-10T18:05:00Z"), "2026-12-10 18:05 UTC");
  assert.equal(formatIsoTimestamp("not-a-date"), "not-a-date");
  assert.equal(formatIsoTimestamp(null), null);
});

test("buildNutritionBasisSections includes bases with missing fields even when facts are absent", () => {
  const nutrition: ProductNutritionResponse = {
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
    ],
    missing_fields: ["100g:fiber", "100ml:energy_kcal", "serving:proteins"],
  };

  const sections = buildNutritionBasisSections(nutrition);
  assert.equal(sections.length, 3);
  assert.equal(sections[0].basis, "100g");
  assert.equal(sections[0].rows[0].isZero, true);
  assert.deepEqual(sections[0].missingKeys, ["fiber"]);

  assert.equal(sections[1].basis, "100ml");
  assert.deepEqual(sections[1].rows, []);
  assert.deepEqual(sections[1].missingKeys, ["energy_kcal"]);

  assert.equal(sections[2].basis, "serving");
  assert.deepEqual(sections[2].rows, []);
  assert.deepEqual(sections[2].missingKeys, ["proteins"]);
});

test("status formatters cover cache, source, and refresh states", () => {
  assert.equal(formatCacheStatusLabel("stale_fallback"), "Stale cached fallback");
  assert.equal(formatSourceStatusLabel("active"), "Active");
  assert.equal(formatRefreshStatusLabel("failed_timeout"), "Failed (upstream timeout)");
});

test("loadProductForRoute handles representative 200 product with conflicts, unknown allergens, and stale fallback", async () => {
  const sample = makeRepresentativeProduct();
  const view = await loadProductForRoute("%203017620422003%20", {
    baseUrl: "http://127.0.0.1:8000",
    fetchImpl: async () => makeJsonResponse(sample),
  });

  assert.equal(view.kind, "ok");
  assert.equal(view.submittedBarcode, "3017620422003");
  assert.equal(view.product.nutrition.facts[0]?.value, "0.0000");
  assert.equal(view.product.nutrition.facts[1]?.data_state, "conflicting");
  assert.equal(view.product.nutrition.facts[1]?.reported_value, "539.0000");
  assert.equal(view.product.allergens.conflicts.length, 1);
  assert.equal(view.product.provenance.freshness_warning, true);
});

test("loadProductForRoute maps 422, 404, 503, 502, 500, and network failures safely without leaking internals", async () => {
  const cases: Array<{
    barcode: string;
    response: () => Promise<Response>;
    expectedKind: string;
    expectedStatusLabel: string;
    expectedRetry: boolean;
    expectedRetryAfter: number | null;
    forbiddenSubstring?: string;
  }> = [
    {
      barcode: "bad-code",
      response: async () =>
        makeJsonResponse(
          { error: { code: "INVALID_BARCODE", message: "Bad check digit", details: null } },
          { status: 422 }
        ),
      expectedKind: "invalid_barcode",
      expectedStatusLabel: "HTTP 422",
      expectedRetry: false,
      expectedRetryAfter: null,
    },
    {
      barcode: "4006381333931",
      response: async () =>
        makeJsonResponse(
          { error: { code: "PRODUCT_NOT_FOUND", message: "Missing", details: null } },
          { status: 404 }
        ),
      expectedKind: "not_found",
      expectedStatusLabel: "HTTP 404",
      expectedRetry: false,
      expectedRetryAfter: null,
    },
    {
      barcode: "4006381333931",
      response: async () =>
        makeJsonResponse(
          { error: { code: "NON_FOOD_PRODUCT", message: "Cosmetic", details: null } },
          { status: 404 }
        ),
      expectedKind: "non_food",
      expectedStatusLabel: "HTTP 404",
      expectedRetry: false,
      expectedRetryAfter: null,
    },
    {
      barcode: "3017620422003",
      response: async () =>
        makeJsonResponse(
          {
            error: {
              code: "LOCAL_RATE_LIMITED",
              message: "Quota reached",
              details: { retry_after_seconds: 19 },
            },
          },
          { status: 503, headers: { "Retry-After": "19" } }
        ),
      expectedKind: "local_rate_limited",
      expectedStatusLabel: "HTTP 503",
      expectedRetry: true,
      expectedRetryAfter: 19,
    },
    {
      barcode: "3017620422003",
      response: async () =>
        makeJsonResponse(
          { error: { code: "UPSTREAM_RATE_LIMITED", message: "429", details: null } },
          { status: 503, headers: { "Retry-After": "45" } }
        ),
      expectedKind: "upstream_rate_limited",
      expectedStatusLabel: "HTTP 503",
      expectedRetry: true,
      expectedRetryAfter: 45,
    },
    {
      barcode: "3017620422003",
      response: async () =>
        makeJsonResponse(
          { error: { code: "UPSTREAM_MALFORMED", message: "Schema error", details: null } },
          { status: 502 }
        ),
      expectedKind: "upstream_malformed",
      expectedStatusLabel: "HTTP 502",
      expectedRetry: true,
      expectedRetryAfter: null,
    },
    {
      barcode: "3017620422003",
      response: async () =>
        makeJsonResponse(
          {
            error: {
              code: "INTERNAL_ERROR",
              message: "sqlalchemy://secret-dsn Traceback line 42",
              details: null,
            },
          },
          { status: 500 }
        ),
      expectedKind: "internal_error",
      expectedStatusLabel: "HTTP 500",
      expectedRetry: true,
      expectedRetryAfter: null,
      forbiddenSubstring: "sqlalchemy://secret-dsn",
    },
    {
      barcode: "3017620422003",
      response: async () => {
        throw new Error("connect ECONNREFUSED 127.0.0.1:8000");
      },
      expectedKind: "network_error",
      expectedStatusLabel: "Connection error",
      expectedRetry: true,
      expectedRetryAfter: null,
      forbiddenSubstring: "ECONNREFUSED",
    },
  ];

  for (const testCase of cases) {
    const view = await loadProductForRoute(testCase.barcode, {
      baseUrl: "http://127.0.0.1:8000",
      fetchImpl: testCase.response,
    });
    assert.equal(view.kind, "error");
    assert.equal(view.presentation.kind, testCase.expectedKind);
    assert.equal(view.presentation.httpStatusLabel, testCase.expectedStatusLabel);
    assert.equal(view.presentation.canRetry, testCase.expectedRetry);
    assert.equal(view.presentation.retryAfterSeconds, testCase.expectedRetryAfter);

    if (testCase.forbiddenSubstring) {
      assert.equal(
        view.presentation.description.includes(testCase.forbiddenSubstring),
        false
      );
      assert.equal(
        view.presentation.guidance.includes(testCase.forbiddenSubstring),
        false
      );
    }
  }
});

test("getProductErrorPresentation handles upstream_timeout, upstream_unavailable, and malformed_response", () => {
  const timeoutView = getProductErrorPresentation({
    ok: false,
    status: 503,
    kind: "upstream_timeout",
    error: { code: "UPSTREAM_TIMEOUT", message: "Timed out", details: null },
    retryAfterSeconds: 10,
  });
  assert.equal(timeoutView.canRetry, true);
  assert.equal(timeoutView.httpStatusLabel, "HTTP 503");

  const unavailableView = getProductErrorPresentation({
    ok: false,
    status: 503,
    kind: "upstream_unavailable",
    error: { code: "UPSTREAM_UNAVAILABLE", message: "Down", details: null },
    retryAfterSeconds: null,
  });
  assert.equal(unavailableView.canRetry, true);

  const malformedView = getProductErrorPresentation({
    ok: false,
    status: 200,
    kind: "malformed_response",
    error: {
      code: "MALFORMED_PRODUCT_PAYLOAD",
      message: "Bad field",
      details: null,
    },
    retryAfterSeconds: null,
  });
  assert.equal(malformedView.tone, "destructive");
  assert.equal(malformedView.httpStatusLabel, "HTTP 200");

  const rateLimitedView = getProductErrorPresentation({
    ok: false,
    status: 429,
    kind: "http_rate_limited",
    error: {
      code: "HTTP_RATE_LIMITED",
      message: "Too many product lookup requests. Please retry later.",
      details: { retry_after_seconds: 45 },
    },
    retryAfterSeconds: 45,
  });
  assert.equal(rateLimitedView.kind, "http_rate_limited");
  assert.equal(rateLimitedView.httpStatusLabel, "HTTP 429");
  assert.equal(rateLimitedView.canRetry, true);
  assert.equal(rateLimitedView.retryAfterSeconds, 45);
  assert.equal(rateLimitedView.tone, "warning");
  assert.ok(rateLimitedView.guidance.includes("45 seconds"));
});
