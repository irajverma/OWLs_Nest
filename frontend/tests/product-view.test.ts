import test from "node:test";
import assert from "node:assert/strict";

import {
  advanceProductImageOnError,
  buildCalculatedServingTableSection,
  buildGaugeDisplayModel,
  buildNutritionAtAGlance,
  buildNutritionBasisSections,
  buildNutritionHighlights,
  buildSafetyVerificationIndicators,
  buildScoreInterpretation,
  decodeBarcodeParam,
  formatCacheStatusLabel,
  formatIsoTimestamp,
  formatRefreshStatusLabel,
  formatSourceStatusLabel,
  formatTagLabel,
  getProductErrorPresentation,
  INITIAL_PRODUCT_IMAGE_LOAD_STATE,
  isSafeHttpUrl,
  loadProductForRoute,
  resolveProductImageRender,
} from "../lib/product-view";
import {
  AI_CATEGORY_POLICY_CAP_DISCLOSURE,
  AI_CATEGORY_POLICY_CAP_WARNING,
  AI_CATEGORY_RESOLUTION_WARNING,
  COMBINED_POLICY_CAP_DISCLOSURE,
  formatCategoryTagsForDisplay,
  formatScoringSummary,
  formatScoreOutOf10,
  GRADE_SCALE_BANDS_E_TO_A,
  PARTIAL_NEGATIVE_POLICY_CAP_BADGE_LABEL,
  PARTIAL_NEGATIVE_POLICY_CAP_DISCLOSURE,
  PARTIAL_NEGATIVE_POLICY_CAP_WARNING,
} from "../lib/formatters";
import { buildConsumerWarnings, buildPositiveHighlights } from "../lib/warnings";
import type {
  ProductNutritionResponse,
  ProductResponse,
  ProductScoringResponse,
} from "../lib/types";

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

test("GRADE_SCALE_BANDS_E_TO_A follows cohesive Red->Orange->Yellow->LimeSage->Green gradient without blue", () => {
  assert.deepEqual(
    GRADE_SCALE_BANDS_E_TO_A.map((b) => b.grade),
    ["E", "D", "C", "B", "A"]
  );
  assert.deepEqual(
    GRADE_SCALE_BANDS_E_TO_A.map((b) => b.lightStrokeHex),
    ["#F04438", "#FF7A1A", "#FFC928", "#9BCB35", "#279447"]
  );
  const gradeB = GRADE_SCALE_BANDS_E_TO_A.find((b) => b.grade === "B");
  assert.equal(gradeB?.lightStrokeHex, "#9BCB35");
  const gradeA = GRADE_SCALE_BANDS_E_TO_A.find((b) => b.grade === "A");
  assert.equal(gradeA?.lightStrokeHex, "#279447");
});

test("buildGaugeDisplayModel and buildScoreInterpretation handle point, interval, withheld, and unavailable states honestly", () => {
  const unavailable = formatScoringSummary(null);
  const unavailableGauge = buildGaugeDisplayModel(unavailable);
  assert.equal(unavailableGauge.mode, "unavailable");
  assert.equal(unavailableGauge.scorePercent, null);
  assert.equal(unavailableGauge.activeGrade, null);

  const withheldScoring: ProductScoringResponse = {
    engine_version: "v1.1.0",
    scoreable: false,
    profile: "general_solid_foods_100g",
    basis: "100g",
    sugar_basis: null,
    is_interval: false,
    score: null,
    score_min: null,
    score_max: null,
    grade: null,
    grade_min: null,
    grade_max: null,
    withholding_reason: "missing_or_ineligible_added_sugars",
    missing_inputs: ["100g:added_sugars"],
    warnings: [],
    negative_points: null,
    positive_points_min: null,
    positive_points_max: null,
    protein_capped: false,
    computed_at: "2026-12-28T10:00:00Z",
    disclaimer: "Provisional score.",
  };
  const withheld = formatScoringSummary(withheldScoring);
  const withheldGauge = buildGaugeDisplayModel(withheld);
  assert.equal(withheldGauge.mode, "withheld");
  assert.equal(withheldGauge.scorePercent, null);
  const withheldInterp = buildScoreInterpretation(withheld);
  assert.equal(withheldInterp.withholdingCode, "missing_or_ineligible_added_sugars");

  const pointScoring: ProductScoringResponse = {
    ...withheldScoring,
    scoreable: true,
    sugar_basis: "added_sugars",
    score: "74.00",
    score_min: "74.00",
    score_max: "74.00",
    grade: "B",
    grade_min: "B",
    grade_max: "B",
    withholding_reason: null,
    missing_inputs: [],
    negative_points: 8,
    positive_points_min: 4,
    positive_points_max: 4,
  };
  const point = formatScoringSummary(pointScoring);
  const pointGauge = buildGaugeDisplayModel(point);
  assert.equal(pointGauge.mode, "point");
  assert.equal(pointGauge.scorePercent, 74);
  assert.equal(pointGauge.centerValueText, "7.4");
  assert.equal(pointGauge.centerUnitText, "/ 10");
  assert.equal(pointGauge.activeGrade, "B");
  const pointInterp = buildScoreInterpretation(point);
  assert.match(pointInterp.headline, /7\.4 \/ 10/);
  assert.match(pointInterp.body, /Rated 7\.4 out of 10/);

  const v2BoundedInterp = buildScoreInterpretation(
    formatScoringSummary({
      ...pointScoring,
      engine_version: "v2.0.0",
      sugar_basis: "bounded_total_sugars_interval",
      is_interval: true,
      score: null,
      score_min: "86.00",
      score_max: "88.00",
      grade: "A",
      grade_min: "A",
      grade_max: "A",
      missing_inputs: ["100g:added_sugars"],
      policy_status: "provisional_launch",
    })
  );
  assert.match(v2BoundedInterp.body, /total sugars/);

  assert.equal(formatScoreOutOf10("0.00"), "0.0");
  assert.equal(formatScoreOutOf10("60.00"), "6.0");
  assert.equal(formatScoreOutOf10("80.00"), "8.0");
  assert.equal(formatScoreOutOf10("100.00"), "10.0");

  const intervalScoring: ProductScoringResponse = {
    ...pointScoring,
    is_interval: true,
    score: null,
    score_min: "56.00",
    score_max: "66.00",
    grade: null,
    grade_min: "C",
    grade_max: "B",
    missing_inputs: ["100g:fiber"],
  };
  const interval = formatScoringSummary(intervalScoring);
  const intervalGauge = buildGaugeDisplayModel(interval);
  assert.equal(intervalGauge.mode, "interval");
  assert.equal(intervalGauge.minPercent, 56);
  assert.equal(intervalGauge.maxPercent, 66);
  assert.deepEqual(intervalGauge.intervalGrades, ["C", "B"]);
});

test("buildConsumerWarnings produces evidence-based warnings without guessing missing/conflicting nutrients", () => {
  const rep = makeRepresentativeProduct();
  const warnings = buildConsumerWarnings(rep);
  assert.ok(warnings.some((w) => w.id === "dq-conflicting-nutrition"));
  assert.ok(!warnings.some((w) => w.id === "nutrient-high-sodium"));

  const fullProduct: ProductResponse = {
    ...rep,
    nutrition: {
      facts: [
        {
          nutrient_key: "sodium",
          basis: "100g",
          value: "0.8500",
          reported_value: null,
          unit: "g",
          data_state: "known",
          value_origin: "declared",
          source_name: "open_food_facts",
          raw_value_text: "0.85",
          raw_unit: "g",
          issue: null,
        },
        {
          nutrient_key: "added_sugars",
          basis: "100g",
          value: "18.0000",
          reported_value: null,
          unit: "g",
          data_state: "known",
          value_origin: "declared",
          source_name: "open_food_facts",
          raw_value_text: "18",
          raw_unit: "g",
          issue: null,
        },
        {
          nutrient_key: "saturated_fat",
          basis: "100g",
          value: "8.2000",
          reported_value: null,
          unit: "g",
          data_state: "known",
          value_origin: "inferred",
          source_name: "open_food_facts",
          raw_value_text: "8.2",
          raw_unit: "g",
          issue: null,
        },
      ],
      missing_fields: [],
    },
    allergens: {
      items: [
        {
          allergen_tag: "en:milk",
          allergen_name: "Milk",
          status: "contains",
          source: "declared",
          raw_tag: "en:milk",
        },
        {
          allergen_tag: "en:soybeans",
          allergen_name: "Soybeans",
          status: "contains",
          source: "inferred",
          raw_tag: "en:soy",
        },
      ],
      conflicts: [],
    },
    ingredients: [
      {
        language: "en",
        raw_text: "Water, Sucralose (E955), Natural caffeine extract, Palm oil.",
        parse_status: "raw_only",
        source_name: "open_food_facts",
        parsed_items: null,
      },
    ],
  };

  const fullWarnings = buildConsumerWarnings(fullProduct);
  const ids = new Set(fullWarnings.map((w) => w.id));
  assert.ok(ids.has("nutrient-high-sodium"));
  assert.ok(ids.has("nutrient-high-added-sugar"));
  assert.ok(ids.has("nutrient-high-saturated-fat"));
  assert.ok(ids.has("allergen-contains-declared"));
  const inferredAllergen = fullWarnings.find((w) => w.id === "allergen-contains-inferred");
  assert.equal(inferredAllergen?.evidenceType, "inferred");
  assert.ok(ids.has("ingredient-artificial-sweeteners"));
  assert.ok(ids.has("ingredient-caffeine-mentioned"));
  assert.ok(!ids.has("nutrient-high-caffeine"));
  assert.ok(ids.has("ingredient-palm-oil"));

  const dqErrProduct: ProductResponse = {
    ...rep,
    nutrition: { facts: [], missing_fields: [] },
    data_quality: {
      source_completeness_score: "0.36",
      source_completeness_origin: "open_food_facts",
      field_states: {},
      warnings: ["v36_modifier_excluded:100g:energy_kj:~"],
      errors: [
        "off_dq_error:en:nutrition-packaging-as-sold-100g-energy-value-in-kcal-does-not-match-value-computed-from-other-nutrients",
      ],
    },
  };
  const dqWarnings = buildConsumerWarnings(dqErrProduct);
  assert.ok(dqWarnings.some((w) => w.id === "dq-source-quality-errors"));
});

test("buildNutritionHighlights aligns 6 core nutrients preserving zero, unknown, conflicting, and invalid states", () => {
  const nutrition: ProductNutritionResponse = {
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
        nutrient_key: "energy_kj",
        basis: "100g",
        value: "1167.0000",
        reported_value: null,
        unit: "kJ",
        data_state: "known",
        value_origin: "derived",
        source_name: "open_food_facts",
        raw_value_text: null,
        raw_unit: null,
        issue: null,
      },
      {
        nutrient_key: "sugars",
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
        nutrient_key: "saturated_fat",
        basis: "100g",
        value: null,
        reported_value: "12.0000",
        unit: "g",
        data_state: "conflicting",
        value_origin: "declared",
        source_name: "open_food_facts",
        raw_value_text: "12",
        raw_unit: "g",
        issue: "conflict",
      },
      {
        nutrient_key: "sodium",
        basis: "100g",
        value: null,
        reported_value: "732.6000",
        unit: "g",
        data_state: "invalid",
        value_origin: "declared",
        source_name: "open_food_facts",
        raw_value_text: "732.6",
        raw_unit: "g",
        issue: "exceeds_physical_100g_limit",
      },
    ],
    missing_fields: ["100g:added_sugars", "100g:proteins"],
  };

  const summary = buildNutritionHighlights(nutrition, null);
  assert.equal(summary.basis, "100g");
  assert.deepEqual(
    summary.tiles.map((t) => t.label),
    ["Energy", "Sugar", "Added sugar", "Saturated fat", "Sodium", "Protein"]
  );
  assert.equal(summary.tiles[0].valueText, "279\u00A0kcal");
  assert.equal(summary.tiles[0].secondaryText, "1167\u00A0kJ");
  assert.equal(summary.tiles[1].tone, "zero");
  assert.equal(summary.tiles[1].originLabel, "Declared 0");
  assert.equal(summary.tiles[2].tone, "muted");
  assert.equal(summary.tiles[2].valueText, "Information unavailable");
  assert.equal(summary.tiles[3].tone, "warning");
  assert.equal(summary.tiles[3].valueText, "Conflicting");
  assert.equal(summary.tiles[4].tone, "danger");
  assert.equal(summary.tiles[4].valueText, "Rejected");
  assert.equal(summary.tiles[5].tone, "muted");
  assert.equal(summary.tiles[5].valueText, "Information unavailable");
});

test("buildPositiveHighlights surfaces strictly evidence-based positives without guessing missing or conflicting values", () => {
  const rep = makeRepresentativeProduct();
  const basePositives = buildPositiveHighlights(rep);
  assert.equal(basePositives.length, 1);
  assert.equal(basePositives[0].id, "positive-low-salt");

  const healthyProduct: ProductResponse = {
    ...rep,
    nutrition: {
      facts: [
        {
          nutrient_key: "proteins",
          basis: "100g",
          value: "11.5000",
          reported_value: null,
          unit: "g",
          data_state: "known",
          value_origin: "declared",
          source_name: "open_food_facts",
          raw_value_text: "11.5",
          raw_unit: "g",
          issue: null,
        },
        {
          nutrient_key: "fiber",
          basis: "100g",
          value: "5.2000",
          reported_value: null,
          unit: "g",
          data_state: "known",
          value_origin: "declared",
          source_name: "open_food_facts",
          raw_value_text: "5.2",
          raw_unit: "g",
          issue: null,
        },
        {
          nutrient_key: "added_sugars",
          basis: "100g",
          value: null,
          reported_value: "1.0000",
          unit: "g",
          data_state: "conflicting",
          value_origin: "declared",
          source_name: "open_food_facts",
          raw_value_text: "1",
          raw_unit: "g",
          issue: "conflict",
        },
        {
          nutrient_key: "saturated_fat",
          basis: "100g",
          value: "0.8000",
          reported_value: null,
          unit: "g",
          data_state: "known",
          value_origin: "declared",
          source_name: "open_food_facts",
          raw_value_text: "0.8",
          raw_unit: "g",
          issue: null,
        },
      ],
      missing_fields: [],
    },
  };
  const positives = buildPositiveHighlights(healthyProduct);
  const ids = new Set(positives.map((p) => p.id));
  assert.ok(ids.has("positive-protein"));
  assert.ok(ids.has("positive-fiber"));
  assert.ok(ids.has("positive-low-sat-fat"));
  assert.ok(!ids.has("positive-low-added-sugar"));
  assert.ok(!ids.has("positive-low-total-sugar"));
});

test("buildSafetyVerificationIndicators distinguishes unknown traces from declared free-from and surfaces ingredient warnings", () => {
  const product = makeRepresentativeProduct();
  const baseSafety = buildSafetyVerificationIndicators(product);
  assert.equal(baseSafety.tracesState, "confirmed_traces");
  assert.match(baseSafety.tracesHeadline, /Soybeans/);
  assert.equal(baseSafety.hasUnknownAllergens, true);
  assert.equal(baseSafety.allergenConflictCount, 1);
  assert.equal(baseSafety.ingredientStatus, "clean_tree");

  const withOnlyUnknownAllergen: ProductResponse = {
    ...product,
    allergens: {
      items: [
        {
          allergen_tag: "en:milk",
          allergen_name: "Milk",
          status: "contains",
          source: "declared",
          raw_tag: "en:milk",
        },
        {
          allergen_tag: "__all__",
          allergen_name: "Allergen information unknown",
          status: "unknown",
          source: "off_tag",
          raw_tag: null,
        },
      ],
      conflicts: [],
    },
  };
  const unknownTracesSafety = buildSafetyVerificationIndicators(
    withOnlyUnknownAllergen
  );
  assert.deepEqual(unknownTracesSafety.containsNames, ["Milk"]);
  assert.equal(unknownTracesSafety.tracesState, "unknown_traces");
  assert.match(unknownTracesSafety.tracesHeadline, /unknown/i);
  assert.equal(unknownTracesSafety.hasUnknownAllergens, true);

  const freeFromProduct: ProductResponse = {
    ...product,
    allergens: {
      items: [
        {
          allergen_tag: "en:gluten",
          allergen_name: "Gluten",
          status: "free_from",
          source: "declared",
          raw_tag: "en:gluten",
        },
      ],
      conflicts: [],
    },
  };
  const freeFromSafety = buildSafetyVerificationIndicators(freeFromProduct);
  assert.equal(freeFromSafety.tracesState, "declared_free_from");
  assert.equal(freeFromSafety.hasUnknownAllergens, false);
});

test("policy-cap disclosure and partial interpretation preserve tier, grade, and zero-assumption clarity", () => {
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

  // 1. Partial point score WITH policy-cap warning
  const cappedPoint = formatScoringSummary({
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
    score_floor: "79.99",
    score_ceiling: "79.99",
    explanation_summary:
      "Calculated from 5 of 6 core nutrients; without assuming missing values are zero (missing: Sodium / salt).",
  });
  assert.equal(cappedPoint.scoreabilityTier, "partial");
  assert.equal(cappedPoint.scoreabilityLabel, "Partial-Data Score");
  assert.equal(cappedPoint.grade, "B");
  assert.equal(cappedPoint.isPolicyCappedBelowTopTier, true);
  assert.equal(cappedPoint.policyCapBadgeLabel, PARTIAL_NEGATIVE_POLICY_CAP_BADGE_LABEL);
  assert.equal(cappedPoint.policyCapNotice, PARTIAL_NEGATIVE_POLICY_CAP_DISCLOSURE);
  const cappedInterp = buildScoreInterpretation(cappedPoint);
  assert.ok(cappedInterp.body.includes("Grade B"));
  assert.ok(cappedInterp.body.includes("not treated as zero"));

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
    coverage_tier: "high_partial",
    available_dimensions_count: 5,
    total_dimensions_count: 6,
    score_floor: "60.00",
    score_ceiling: "78.00",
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
    missing_inputs: ["100g:sodium", "100g:fiber"],
    warnings: [PARTIAL_NEGATIVE_POLICY_CAP_WARNING],
  });
  assert.equal(cappedInterval.isPolicyCappedBelowTopTier, true);
  assert.equal(cappedInterval.policyCapBadgeLabel, "Capped below top tier");
  const cappedIntervalInterp = buildScoreInterpretation(cappedInterval);
  assert.ok(cappedIntervalInterp.body.includes(PARTIAL_NEGATIVE_POLICY_CAP_DISCLOSURE));

  // 4. Reliable score WITHOUT policy-cap warning
  const reliable = formatScoringSummary({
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
    coverage_tier: "complete_direct",
    available_dimensions_count: 6,
    total_dimensions_count: 6,
    score_floor: "84.00",
    score_ceiling: "84.00",
    explanation_summary: "Calculated from 6 of 6 core nutrients.",
  });
  assert.equal(reliable.isPolicyCappedBelowTopTier, false);
  assert.equal(reliable.policyCapBadgeLabel, null);
  assert.equal(reliable.policyCapNotice, null);
  assert.equal(
    buildScoreInterpretation(reliable).body.includes("Capped below top tier"),
    false
  );
});

test("Stage 2B UI helpers format category chips cleanly and append Caffeine/Cholesterol highlights only when reported", () => {
  assert.deepEqual(
    formatCategoryTagsForDisplay([
      "en:plant-based-foods",
      "en:coffee-drinks",
      "en:espresso",
      "xx:---",
    ]),
    ["Coffee drinks", "Espresso"]
  );

  const rep = makeRepresentativeProduct();
  const baseHighlights = buildNutritionHighlights(rep.nutrition, null);
  assert.equal(baseHighlights.tiles.length, 6);

  const withCaffeine = buildNutritionHighlights(
    {
      ...rep.nutrition,
      facts: [
        ...rep.nutrition.facts,
        {
          nutrient_key: "caffeine",
          basis: "100g",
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
      ],
    },
    null
  );
  assert.equal(withCaffeine.tiles.length, 7);
  assert.equal(withCaffeine.tiles[6].label, "Caffeine");
});

test("Stage 2B NNS warning triggers from nns_penalty_applied even when ingredients are absent", () => {
  const rep = makeRepresentativeProduct();
  const baseWithNnsWarning: ProductResponse = {
    ...rep,
    ingredients: [],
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
  };
  const nnsWarnings = buildConsumerWarnings(baseWithNnsWarning);
  const nnsItem = nnsWarnings.find(
    (w) => w.id === "ingredient-artificial-sweeteners"
  );
  assert.ok(nnsItem);
  assert.equal(nnsItem.evidenceType, "source_reported");

  const regularDrink: ProductResponse = {
    ...baseWithNnsWarning,
    scoring: {
      ...baseWithNnsWarning.scoring!,
      warnings: [],
    },
  };
  assert.equal(
    buildConsumerWarnings(regularDrink).some(
      (w) => w.id === "ingredient-artificial-sweeteners"
    ),
    false
  );
});

test("buildNutritionAtAGlance and buildCalculatedServingTableSection integrate serving scaling, caffeine alerts, and missing-data honesty", () => {
  const rep = makeRepresentativeProduct();
  const caffeinatedDrink: ProductResponse = {
    ...rep,
    identity: {
      ...rep.identity,
      name: "Cola Zero Energy",
      quantity_text: "330 ml",
      serving_size_text: "1 can (330 ml)",
      serving_quantity: "330",
      serving_quantity_unit: "ml",
      categories_tags: ["en:energy-drinks"],
    },
    nutrition: {
      facts: [
        {
          nutrient_key: "energy_kcal",
          basis: "100ml",
          value: "42",
          reported_value: null,
          unit: "kcal",
          data_state: "known",
          value_origin: "declared",
          source_name: "open_food_facts",
          raw_value_text: "42",
          raw_unit: "kcal",
          issue: null,
        },
        {
          nutrient_key: "energy_kj",
          basis: "100ml",
          value: "176",
          reported_value: null,
          unit: "kJ",
          data_state: "known",
          value_origin: "declared",
          source_name: "open_food_facts",
          raw_value_text: "176",
          raw_unit: "kJ",
          issue: null,
        },
        {
          nutrient_key: "sugars",
          basis: "100ml",
          value: "10.0",
          reported_value: null,
          unit: "g",
          data_state: "known",
          value_origin: "declared",
          source_name: "open_food_facts",
          raw_value_text: "10",
          raw_unit: "g",
          issue: null,
        },
        {
          nutrient_key: "caffeine",
          basis: "100ml",
          value: "0.032",
          reported_value: null,
          unit: "g",
          data_state: "known",
          value_origin: "declared",
          source_name: "open_food_facts",
          raw_value_text: "32",
          raw_unit: "mg",
          issue: null,
        },
      ],
      missing_fields: ["100ml:sodium", "100ml:added_sugars"],
    },
    scoring: {
      ...rep.scoring!,
      basis: "100ml",
    },
  };

  const glance = buildNutritionAtAGlance(caffeinatedDrink);
  assert.equal(glance.per100Basis, "100ml");
  assert.equal(glance.servingPlan.source, "declared");
  assert.equal(glance.servingPlan.servingsPerPackText, "1 serving per pack");
  assert.equal(glance.per100Tiles.length, 8);
  assert.equal(glance.perServingTiles.length, 8);
  assert.ok(glance.caffeineAlert);
  assert.equal(glance.caffeineAlert?.badgeLabel, "High caffeine");
  assert.equal(glance.caffeineAlert?.perServingText, "106 mg / serving");
  assert.equal(glance.caffeineAlert?.per100Text, "32 mg / 100 ml");

  const caffeineNotice = glance.urgentHeaderNotices.find((n) => n.id === "header-caffeine");
  assert.ok(caffeineNotice);
  assert.equal(caffeineNotice?.tone, "danger");
  assert.equal(caffeineNotice?.detailPerServing, "106 mg / serving (32 mg / 100 ml)");
  assert.equal(caffeineNotice?.detailPer100, "32 mg / 100 ml");

  // Also test confirmed allergen + non-zero trans fat prioritization in urgentHeaderNotices
  const urgentAllergenProduct: ProductResponse = {
    ...caffeinatedDrink,
    allergens: {
      items: [
        {
          allergen_tag: "en:milk",
          allergen_name: "Milk",
          status: "contains",
          source: "declared",
          raw_tag: "en:milk",
        },
      ],
      conflicts: [],
    },
    nutrition: {
      ...caffeinatedDrink.nutrition,
      facts: [
        ...caffeinatedDrink.nutrition.facts,
        {
          nutrient_key: "trans_fat",
          basis: "100ml",
          value: "0.5",
          reported_value: null,
          unit: "g",
          data_state: "known",
          value_origin: "declared",
          source_name: "open_food_facts",
          raw_value_text: "0.5",
          raw_unit: "g",
          issue: null,
        },
      ],
    },
  };
  const urgentGlance = buildNutritionAtAGlance(urgentAllergenProduct);
  assert.equal(urgentGlance.urgentHeaderNotices[0].id, "allergen-contains-declared");
  assert.equal(urgentGlance.urgentHeaderNotices[1].id, "header-caffeine");
  assert.ok(urgentGlance.urgentHeaderNotices.some((n) => n.id === "header-trans_fat"));

  const energyServing = glance.perServingTiles.find((t) => t.key === "energy_kcal");
  assert.equal(energyServing?.valueText, "139\u00A0kcal");
  assert.equal(energyServing?.secondaryText, "581\u00A0kJ");

  const sodiumServing = glance.perServingTiles.find((t) => t.key === "sodium");
  assert.equal(sodiumServing?.tone, "muted");
  assert.equal(sodiumServing?.valueText, "Information unavailable");

  const tableSection = buildCalculatedServingTableSection(
    caffeinatedDrink.identity,
    caffeinatedDrink.nutrition,
    caffeinatedDrink.scoring
  );
  assert.ok(tableSection);
  assert.equal(tableSection?.rows.length, 4);
  assert.equal(tableSection?.rows[2].valueText, "33\u00A0g");
});

test("buildScoreInterpretation and buildGaugeDisplayModel preserve unified OWL Score for ai_assisted payloads", () => {
  const aiSummary = formatScoringSummary({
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
      PARTIAL_NEGATIVE_POLICY_CAP_WARNING,
      AI_CATEGORY_RESOLUTION_WARNING,
      AI_CATEGORY_POLICY_CAP_WARNING,
    ],
    negative_points: 5,
    positive_points_min: 1,
    positive_points_max: 1,
    protein_capped: false,
    explanation_summary:
      "Scored using 5/6 available metrics. Category resolved using verified metadata evidence.",
    evaluation_pathway: "ai_assisted",
    ai_methodology_version: "ai-fallback-v1.0.0",
    category_resolution_explanation: "Matched savoury snack from ingredients.",
    category_evidence_citations: [
      { field: "product_name", quote: "Aloo Bhujia" },
    ],
    computed_at: "2026-12-30T12:00:00Z",
    disclaimer: "Provisional",
  });

  const gauge = buildGaugeDisplayModel(aiSummary);
  assert.equal(gauge.mode, "point");
  assert.equal(gauge.centerValueText, "7.9");
  assert.equal(gauge.activeGrade, "B");

  const interp = buildScoreInterpretation(aiSummary);
  assert.equal(interp.headline, "7.9 / 10 — Balanced overall");
  assert.match(interp.body, /verified metadata evidence/);
  assert.ok(interp.body.includes(COMBINED_POLICY_CAP_DISCLOSURE));

  const aiOnlyCapSummary = formatScoringSummary({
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
    warnings: [AI_CATEGORY_RESOLUTION_WARNING, AI_CATEGORY_POLICY_CAP_WARNING],
    negative_points: 6,
    positive_points_min: 1,
    positive_points_max: 1,
    protein_capped: false,
    explanation_summary: "Scored using all 6 label metrics.",
    evaluation_pathway: "ai_assisted",
    ai_methodology_version: "ai-fallback-v1.0.0",
    category_resolution_explanation: "Matched savoury snack from product name.",
    category_evidence_citations: [
      { field: "product_name", quote: "Aloo Bhujia" },
    ],
    computed_at: "2026-12-30T12:00:00Z",
    disclaimer: "Provisional",
  });

  const aiOnlyInterp = buildScoreInterpretation(aiOnlyCapSummary);
  assert.ok(aiOnlyInterp.body.includes(AI_CATEGORY_POLICY_CAP_DISCLOSURE));
});

test("Stage 2C-1 ProductImage state handles fallback, placeholder, and resets cleanly when slot image URLs change", () => {
  const brokenUrl = "https://images.openfoodfacts.org/broken.jpg";
  const thumbUrl = "https://images.openfoodfacts.org/thumb.jpg";
  const validUrl = "https://images.openfoodfacts.org/valid.jpg";

  // 1. Thumbnail fallback then complete failure on broken product
  let state = INITIAL_PRODUCT_IMAGE_LOAD_STATE;
  let render = resolveProductImageRender(brokenUrl, thumbUrl, state);
  assert.equal(render.activeSrc, brokenUrl);
  assert.equal(render.useFallback, false);
  assert.equal(render.failedAll, false);

  state = advanceProductImageOnError(brokenUrl, thumbUrl, state);
  render = resolveProductImageRender(brokenUrl, thumbUrl, state);
  assert.equal(render.activeSrc, thumbUrl);
  assert.equal(render.useFallback, true);
  assert.equal(render.failedAll, false);

  state = advanceProductImageOnError(brokenUrl, thumbUrl, state);
  render = resolveProductImageRender(brokenUrl, thumbUrl, state);
  assert.equal(render.failedAll, true);

  // 2. Broken image -> valid image resets failure state immediately
  const switchedToValid = resolveProductImageRender(validUrl, null, state);
  assert.equal(switchedToValid.activeSrc, validUrl);
  assert.equal(switchedToValid.useFallback, false);
  assert.equal(switchedToValid.failedAll, false);

  // 3. Valid image -> broken image retries cleanly instead of inheriting stale state
  const switchedToBroken = resolveProductImageRender(
    "https://images.openfoodfacts.org/broken-b.jpg",
    "https://images.openfoodfacts.org/thumb-b.jpg",
    state
  );
  assert.equal(switchedToBroken.activeSrc, "https://images.openfoodfacts.org/broken-b.jpg");
  assert.equal(switchedToBroken.failedAll, false);
});
