import test from "node:test";
import assert from "node:assert/strict";

import {
  checkBackendHealth,
  checkProxyHealth,
  checkProxyHealthWithSessionCache,
  clearHealthSessionCache,
  fetchProductByBarcode,
  getHealthConnectionState,
  HEALTH_SESSION_CACHE_TTL_MS,
  parseHealthResponse,
  parseProductResponse,
  parseProxyHealthResponse,
  parseRetryAfterHeader,
  readHealthSessionCache,
  resolveApiBaseUrl,
  type HealthStorageAdapter,
} from "../lib/api";
import type { ProductResponse } from "../lib/types";

function makeResponse(
  body: unknown,
  init: {
    status?: number;
    rawText?: string;
    headers?: Record<string, string>;
  } = {}
): Response {
  const status = init.status ?? 200;
  const text = init.rawText ?? JSON.stringify(body);
  return new Response(text, {
    status,
    headers: {
      "Content-Type": "application/json",
      ...(init.headers ?? {}),
    },
  });
}

function makeSampleProduct(): ProductResponse {
  return {
    gtin14: "03017620422003",
    barcode: "3017620422003",
    barcode_format: "EAN_13",
    product_type: "food",
    identity: {
      name: "Hazelnut Spread",
      brand: "Ferrero",
      generic_name: null,
      quantity_text: "400 g",
      serving_size_text: "15 g",
      serving_quantity: "15.000",
      serving_quantity_unit: "g",
      image_url: "https://images.openfoodfacts.org/product.jpg",
      image_thumb_url: "https://images.openfoodfacts.org/thumb.jpg",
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
          value_origin: "inferred",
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
    ingredients: [
      {
        language: "en",
        raw_text: "Sugar, Hazelnuts (13%)",
        parse_status: "parsed",
        source_name: "open_food_facts",
        parsed_items: [
          {
            position: 1,
            id: "en:sugar",
            text: "Sugar",
            percent: null,
            percent_estimate: null,
            percent_min: null,
            percent_max: null,
            raw_percentages: {},
            vegan: null,
            vegetarian: null,
            from_palm_oil: null,
            sub_ingredients: [],
          },
        ],
      },
    ],
    allergens: {
      items: [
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
    scoring: null,
    data_quality: {
      source_completeness_score: "0.8750",
      source_completeness_origin: "open_food_facts_checklist",
      field_states: { allergens: "unknown", ingredients: "parsed" },
      warnings: [],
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
      last_refresh_status: "success",
      cache_status: "cache_miss_fetched",
      freshness_warning: false,
      stale_reason: null,
      attribution:
        "Product data sourced from Open Food Facts (ODbL 1.0 / DbCL 1.0; images CC-BY-SA).",
      disclaimer:
        "Crowdsourced product information is not automatically manufacturer-verified.",
    },
  };
}

// ---------------------------------------------------------------------------
// M0 Health endpoint regression tests (preserved intact)
// ---------------------------------------------------------------------------

test("parseHealthResponse accepts valid OWL's Nest FastAPI response", () => {
  const parsed = parseHealthResponse({
    status: "ok",
    service: "owls-nest-backend",
    version: "0.1.0",
  });

  assert.deepEqual(parsed, {
    status: "ok",
    service: "owls-nest-backend",
    version: "0.1.0",
  });

  const uiState = getHealthConnectionState(parsed, null, false);
  assert.deepEqual(uiState, {
    badge: "connected",
    label: "Connected (200 OK)",
  });
});

test("parseHealthResponse rejects foreign service payload without service/version", () => {
  const foreignPayload = {
    status: "healthy",
    timestamp: "2026-12-03T07:21:54Z",
    last_event_timestamps: {
      STORE_BLR_002: "2026-12-03T07:21:53Z",
    },
    warnings: [],
  };

  assert.throws(
    () => parseHealthResponse(foreignPayload),
    /missing or invalid 'service' field/
  );
});

test("parseHealthResponse rejects wrong service identifier or non-ok status", () => {
  assert.throws(
    () =>
      parseHealthResponse({
        status: "ok",
        service: "other-service",
        version: "0.1.0",
      }),
    /expected service 'owls-nest-backend', received 'other-service'/
  );

  assert.throws(
    () =>
      parseHealthResponse({
        status: "healthy",
        service: "owls-nest-backend",
        version: "0.1.0",
      }),
    /expected status 'ok', received 'healthy'/
  );
});

test("parseHealthResponse rejects unexpected or malformed shapes", () => {
  assert.throws(() => parseHealthResponse(null), /expected a JSON object/);
  assert.throws(() => parseHealthResponse(["ok"]), /expected a JSON object/);
  assert.throws(() => parseHealthResponse({}), /missing or invalid 'service'/);
  assert.throws(
    () =>
      parseHealthResponse({
        status: "ok",
        service: "owls-nest-backend",
      }),
    /missing or invalid 'version'/
  );
  assert.throws(
    () =>
      parseHealthResponse({
        status: "ok",
        service: "owls-nest-backend",
        version: "",
      }),
    /missing or invalid 'version'/
  );
  assert.throws(
    () =>
      parseHealthResponse({
        status: "",
        service: "owls-nest-backend",
        version: "0.1.0",
      }),
    /missing or invalid 'status'/
  );
});

test("getHealthConnectionState reflects loading and error states", () => {
  assert.deepEqual(getHealthConnectionState(null, null, true), {
    badge: "loading",
    label: "Connecting...",
  });
  assert.deepEqual(getHealthConnectionState(null, "Network failure", false), {
    badge: "disconnected",
    label: "Disconnected",
  });
  assert.deepEqual(getHealthConnectionState(null, null, false), {
    badge: "disconnected",
    label: "Disconnected",
  });
});

test("checkBackendHealth succeeds on valid HTTP 200 contract", async () => {
  const fakeFetch: typeof fetch = async () =>
    makeResponse({
      status: "ok",
      service: "owls-nest-backend",
      version: "0.1.0",
    });

  const res = await checkBackendHealth(fakeFetch);
  assert.deepEqual(res, {
    status: "ok",
    service: "owls-nest-backend",
    version: "0.1.0",
  });
});

test("checkBackendHealth rejects mismatched HTTP 200 payload, non-200, invalid JSON, and network failure", async () => {
  await assert.rejects(
    () =>
      checkBackendHealth(async () =>
        makeResponse({
          status: "healthy",
          timestamp: "2026-12-03T07:21:54Z",
          warnings: [],
        })
      ),
    /missing or invalid 'service'/
  );

  await assert.rejects(
    () => checkBackendHealth(async () => makeResponse({}, { status: 503 })),
    /status: 503/
  );

  await assert.rejects(
    () =>
      checkBackendHealth(async () =>
        makeResponse(null, { status: 200, rawText: "not-json" })
      ),
    /invalid JSON body/
  );

  await assert.rejects(
    () =>
      checkBackendHealth(async () => {
        throw new Error("ECONNREFUSED");
      }),
    /ECONNREFUSED/
  );
});

// ---------------------------------------------------------------------------
// M1-Frontend Stage 1 product API tests
// ---------------------------------------------------------------------------

test("resolveApiBaseUrl prioritizes INTERNAL_API_URL on server and hides it in browser", () => {
  const prevInternal = process.env.INTERNAL_API_URL;
  const prevPublic = process.env.NEXT_PUBLIC_API_URL;
  const g = globalThis as { window?: unknown };
  const hadWindow = "window" in g;
  const prevWindow = g.window;

  try {
    process.env.INTERNAL_API_URL = "http://backend:8000/";
    process.env.NEXT_PUBLIC_API_URL = "https://api.example.com/";
    if (hadWindow) {
      delete g.window;
    }
    assert.equal(resolveApiBaseUrl(), "http://backend:8000");

    // Browser environment must ignore INTERNAL_API_URL completely
    g.window = {};
    assert.equal(resolveApiBaseUrl(), "https://api.example.com");

    delete process.env.NEXT_PUBLIC_API_URL;
    assert.equal(resolveApiBaseUrl(), "http://localhost:8000");
  } finally {
    if (prevInternal === undefined) {
      delete process.env.INTERNAL_API_URL;
    } else {
      process.env.INTERNAL_API_URL = prevInternal;
    }
    if (prevPublic === undefined) {
      delete process.env.NEXT_PUBLIC_API_URL;
    } else {
      process.env.NEXT_PUBLIC_API_URL = prevPublic;
    }
    if (hadWindow) {
      g.window = prevWindow;
    } else {
      delete g.window;
    }
  }
});

test("fetchProductByBarcode parses valid ProductResponse keeping Decimal strings intact", async () => {
  const sample = makeSampleProduct();
  let capturedUrl = "";
  const fakeFetch: typeof fetch = async (input) => {
    capturedUrl = String(input);
    return makeResponse(sample, { status: 200 });
  };

  const result = await fetchProductByBarcode("  3017620422003  ", {
    fetchImpl: fakeFetch,
    baseUrl: "http://localhost:8000",
  });

  assert.equal(
    capturedUrl,
    "http://localhost:8000/api/v1/products/3017620422003"
  );
  assert.equal(result.ok, true);
  if (result.ok) {
    assert.equal(result.status, 200);
    assert.equal(result.product.nutrition.facts[0].value, "0.0000");
    assert.equal(typeof result.product.nutrition.facts[0].value, "string");
    assert.equal(result.product.nutrition.facts[1].value, null);
  }
});

test("parseProductResponse rejects JS numeric decimals and invalid allergen/state invariants", () => {
  const numericLeak = makeSampleProduct() as unknown as {
    nutrition: { facts: Array<Record<string, unknown>> };
  };
  numericLeak.nutrition.facts[0].value = 0;
  assert.throws(
    () => parseProductResponse(numericLeak),
    /Decimal string or null/
  );

  const nanLeak = makeSampleProduct() as unknown as {
    data_quality: Record<string, unknown>;
  };
  nanLeak.data_quality.source_completeness_score = "NaN";
  assert.throws(
    () => parseProductResponse(nanLeak),
    /Decimal string or null/
  );

  const badFreeFrom = makeSampleProduct();
  badFreeFrom.allergens.items[0] = {
    allergen_tag: "en:milk",
    allergen_name: "Milk",
    status: "free_from",
    source: "off_tag",
    raw_tag: null,
  };
  assert.throws(
    () => parseProductResponse(badFreeFrom),
    /'free_from' requires 'declared' source/
  );

  // conflicting with non-null value
  const conflictingWithValue = makeSampleProduct();
  conflictingWithValue.nutrition.facts[0] = {
    ...conflictingWithValue.nutrition.facts[0],
    data_state: "conflicting",
    value: "12.0000",
    reported_value: "12.0000",
  };
  assert.throws(
    () => parseProductResponse(conflictingWithValue),
    /value must be null and reported_value non-null/
  );

  // unknown with non-null value
  const unknownWithValue = makeSampleProduct();
  unknownWithValue.nutrition.facts[1] = {
    ...unknownWithValue.nutrition.facts[1],
    data_state: "unknown",
    value: "0.0000",
    value_origin: "none",
  };
  assert.throws(
    () => parseProductResponse(unknownWithValue),
    /numeric values must be null/
  );

  // Invalid (data_state, value_origin) combinations
  const originCases: Array<{
    data_state: ProductResponse["nutrition"]["facts"][number]["data_state"];
    value_origin: ProductResponse["nutrition"]["facts"][number]["value_origin"];
    value: string | null;
    reported_value: string | null;
  }> = [
    { data_state: "known", value_origin: "none", value: "1.0000", reported_value: null },
    { data_state: "conflicting", value_origin: "derived", value: null, reported_value: "1.0000" },
    { data_state: "invalid", value_origin: "none", value: null, reported_value: null },
    { data_state: "unknown", value_origin: "inferred", value: null, reported_value: null },
  ];
  for (const badOrigin of originCases) {
    const sample = makeSampleProduct();
    sample.nutrition.facts[0] = {
      ...sample.nutrition.facts[0],
      ...badOrigin,
    };
    assert.throws(() => parseProductResponse(sample));
  }

  // Negative NonNegativeDecimal values rejected
  const negNutrition = makeSampleProduct();
  negNutrition.nutrition.facts[0].value = "-1.0000";
  assert.throws(
    () => parseProductResponse(negNutrition),
    /non-negative Decimal string/
  );

  const negReported = makeSampleProduct();
  negReported.nutrition.facts[0] = {
    ...negReported.nutrition.facts[0],
    data_state: "conflicting",
    value: null,
    reported_value: "-2.0000",
  };
  assert.throws(
    () => parseProductResponse(negReported),
    /non-negative Decimal string/
  );

  const negServing = makeSampleProduct();
  negServing.identity.serving_quantity = "-15.000";
  assert.throws(
    () => parseProductResponse(negServing),
    /non-negative Decimal string/
  );

  const overCompleteness = makeSampleProduct();
  overCompleteness.data_quality.source_completeness_score = "1.0001";
  assert.throws(
    () => parseProductResponse(overCompleteness),
    /\[0, 1\]/
  );

  // Non-integer source_schema_version rejected
  const nonIntVersion = makeSampleProduct();
  nonIntVersion.provenance.source_schema_version = 1004.5;
  assert.throws(
    () => parseProductResponse(nonIntVersion),
    /integer or null for 'provenance.source_schema_version'/
  );
});

test("fetchProductByBarcode maps all M1-E HTTP errors and preserves Retry-After without inventing it", async () => {
  const errorCases = [
    {
      status: 422,
      code: "INVALID_BARCODE",
      expectedKind: "invalid_barcode",
      retryHeader: null,
      details: { submitted_barcode: "123" },
      expectedRetryAfter: null,
    },
    {
      status: 404,
      code: "PRODUCT_NOT_FOUND",
      expectedKind: "not_found",
      retryHeader: null,
      details: { gtin14: "03017620422003", reason: "not_found" },
      expectedRetryAfter: null,
    },
    {
      status: 404,
      code: "NON_FOOD_PRODUCT",
      expectedKind: "non_food",
      retryHeader: null,
      details: { gtin14: "03017620422003", reason: "non_food" },
      expectedRetryAfter: null,
    },
    {
      status: 503,
      code: "LOCAL_RATE_LIMITED",
      expectedKind: "local_rate_limited",
      retryHeader: "19",
      details: { outcome: "rate_limited", retry_after_seconds: 19 },
      expectedRetryAfter: 19,
    },
    {
      status: 429,
      code: "HTTP_RATE_LIMITED",
      expectedKind: "http_rate_limited",
      retryHeader: "45",
      details: { retry_after_seconds: 45 },
      expectedRetryAfter: 45,
    },
    {
      status: 503,
      code: "UPSTREAM_RATE_LIMITED",
      expectedKind: "upstream_rate_limited",
      retryHeader: null,
      details: { outcome: "rate_limited" },
      expectedRetryAfter: null,
    },
    {
      status: 503,
      code: "UPSTREAM_TIMEOUT",
      expectedKind: "upstream_timeout",
      retryHeader: null,
      details: { outcome: "timeout" },
      expectedRetryAfter: null,
    },
    {
      status: 503,
      code: "UPSTREAM_UNAVAILABLE",
      expectedKind: "upstream_unavailable",
      retryHeader: null,
      details: { outcome: "upstream_error" },
      expectedRetryAfter: null,
    },
    {
      status: 502,
      code: "UPSTREAM_MALFORMED_RESPONSE",
      expectedKind: "upstream_malformed",
      retryHeader: null,
      details: { outcome: "malformed" },
      expectedRetryAfter: null,
    },
    {
      status: 500,
      code: "INTERNAL_ERROR",
      expectedKind: "internal_error",
      retryHeader: null,
      details: null,
      expectedRetryAfter: null,
    },
  ] as const;

  for (const tc of errorCases) {
    const res = await fetchProductByBarcode("3017620422003", {
      baseUrl: "http://localhost:8000",
      fetchImpl: async () =>
        makeResponse(
          {
            error: {
              code: tc.code,
              message: `msg for ${tc.code}`,
              details: tc.details,
            },
          },
          {
            status: tc.status,
            headers: tc.retryHeader
              ? { "Retry-After": tc.retryHeader }
              : undefined,
          }
        ),
    });

    assert.equal(res.ok, false);
    if (!res.ok) {
      assert.equal(res.status, tc.status);
      assert.equal(res.kind, tc.expectedKind);
      assert.equal(res.error.code, tc.code);
      assert.equal(res.retryAfterSeconds, tc.expectedRetryAfter);
    }
  }
});

test("fetchProductByBarcode handles invalid JSON, malformed 200 payload, and network failure", async () => {
  const invalidJson = await fetchProductByBarcode("3017620422003", {
    baseUrl: "http://localhost:8000",
    fetchImpl: async () =>
      makeResponse(null, { status: 200, rawText: "{not json" }),
  });
  assert.equal(invalidJson.ok, false);
  if (!invalidJson.ok) {
    assert.equal(invalidJson.kind, "malformed_response");
    assert.equal(invalidJson.error.code, "MALFORMED_API_RESPONSE");
  }

  const bad200Shape = await fetchProductByBarcode("3017620422003", {
    baseUrl: "http://localhost:8000",
    fetchImpl: async () => makeResponse({ unexpected: true }, { status: 200 }),
  });
  assert.equal(bad200Shape.ok, false);
  if (!bad200Shape.ok) {
    assert.equal(bad200Shape.kind, "malformed_response");
    assert.equal(bad200Shape.error.code, "MALFORMED_PRODUCT_PAYLOAD");
  }

  const networkFail = await fetchProductByBarcode("3017620422003", {
    baseUrl: "http://localhost:8000",
    fetchImpl: async () => {
      throw new Error("ECONNREFUSED");
    },
  });
  assert.equal(networkFail.ok, false);
  if (!networkFail.ok) {
    assert.equal(networkFail.status, null);
    assert.equal(networkFail.kind, "network_error");
    assert.equal(networkFail.retryAfterSeconds, null);
  }
});

test("parseRetryAfterHeader parses delta-seconds, HTTP-date, and ignores garbage", () => {
  assert.equal(parseRetryAfterHeader("45", null, 0), 45);
  assert.equal(
    parseRetryAfterHeader(
      "Thu, 10 Dec 2026 12:00:30 GMT",
      null,
      Date.parse("Thu, 10 Dec 2026 12:00:00 GMT")
    ),
    30
  );
  assert.equal(parseRetryAfterHeader("not-a-header", { retry_after_seconds: 12 }), 12);
  assert.equal(parseRetryAfterHeader(null, null), null);
});

test("proposal-a: fetchProductByBarcode preserves exact fixed-point decimal strings without float coercion", async () => {
  const fineValues = ["0.0000", "0.00000357", "0.00000000357", "99999999.99995"];
  const mockPayload = makeSampleProduct();
  mockPayload.nutrition = {
    facts: fineValues.map((val, idx) => ({
      nutrient_key: `nutrient_${idx}`,
      basis: "100g",
      value: val,
      reported_value: null,
      unit: "g",
      data_state: "known",
      value_origin: "inferred",
      source_name: "open_food_facts",
      raw_value_text: val,
      raw_unit: "g",
      issue: null,
    })),
    missing_fields: [],
  };

  const result = await fetchProductByBarcode("3017620422003", {
    baseUrl: "http://localhost:8000",
    fetchImpl: async () => makeResponse(mockPayload, { status: 200 }),
  });

  assert.equal(result.ok, true);
  if (result.ok) {
    assert.deepEqual(
      result.product.nutrition.facts.map((item) => item.value),
      fineValues
    );
  }
});

test("stage4: parseProductResponse accepts null, point, interval, and withheld scoring payloads and rejects malformed invariants", () => {
  const base = makeSampleProduct();
  assert.equal(parseProductResponse(base).scoring, null);

  const pointSample = {
    ...base,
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
      disclaimer: "Provisional disclaimer.",
    },
  };
  const parsedPoint = parseProductResponse(pointSample);
  assert.equal(parsedPoint.scoring?.score, "80.00");
  assert.equal(parsedPoint.scoring?.grade, "A");

  const intervalSample = {
    ...base,
    scoring: {
      engine_version: "v1.0.0",
      scoreable: true,
      profile: "general_solid_foods_100g",
      basis: "100g",
      sugar_basis: "added_sugars",
      is_interval: true,
      score: null,
      score_min: "70.00",
      score_max: "80.00",
      grade: null,
      grade_min: "B",
      grade_max: "A",
      withholding_reason: null,
      missing_inputs: ["100g:fiber"],
      warnings: [],
      negative_points: 10,
      positive_points_min: 5,
      positive_points_max: 10,
      protein_capped: false,
      computed_at: "2026-12-22T12:00:00Z",
      disclaimer: "Provisional disclaimer.",
    },
  };
  const parsedInterval = parseProductResponse(intervalSample);
  assert.equal(parsedInterval.scoring?.is_interval, true);
  assert.equal(parsedInterval.scoring?.score_min, "70.00");

  const withheldSample = {
    ...base,
    scoring: {
      engine_version: "v1.1.0",
      scoreable: false,
      profile: null,
      basis: null,
      sugar_basis: null,
      is_interval: false,
      score: null,
      score_min: null,
      score_max: null,
      grade: null,
      grade_min: null,
      grade_max: null,
      withholding_reason: "unknown_category_provenance_source",
      missing_inputs: [],
      warnings: [],
      negative_points: null,
      positive_points_min: null,
      positive_points_max: null,
      protein_capped: false,
      computed_at: "2026-12-22T12:00:00Z",
      disclaimer: "Provisional disclaimer.",
    },
  };
  const parsedWithheld = parseProductResponse(withheldSample);
  assert.equal(parsedWithheld.scoring?.scoreable, false);
  assert.equal(
    parsedWithheld.scoring?.withholding_reason,
    "unknown_category_provenance_source"
  );

  // v2.0.0 provisional launch bounded total_sugars & water_zero_declared contracts
  const v2BoundedSample = {
    ...base,
    scoring: {
      engine_version: "v2.0.0",
      scoreable: true,
      profile: "general_solid_foods_100g",
      basis: "100g",
      sugar_basis: "bounded_total_sugars_interval",
      is_interval: true,
      score: null,
      score_min: "86.00",
      score_max: "88.00",
      grade: "A",
      grade_min: "A",
      grade_max: "A",
      withholding_reason: null,
      missing_inputs: ["100g:added_sugars"],
      warnings: ["added_sugars_bounded_by_total_sugars"],
      negative_points: 2,
      positive_points_min: 8,
      positive_points_max: 8,
      protein_capped: false,
      classification_domain: "human_edible",
      category_id: "provisional_staple_solids_100g",
      policy_status: "provisional_launch",
      computed_at: "2026-12-28T12:00:00Z",
      disclaimer: "Provisional OWL launch disclaimer.",
    },
  };
  const parsedV2Bounded = parseProductResponse(v2BoundedSample);
  assert.equal(parsedV2Bounded.scoring?.engine_version, "v2.0.0");
  assert.equal(parsedV2Bounded.scoring?.sugar_basis, "bounded_total_sugars_interval");
  assert.equal(parsedV2Bounded.scoring?.policy_status, "provisional_launch");

  // Invalid invariants rejected
  assert.throws(() =>
    parseProductResponse({
      ...base,
      scoring: {
        ...withheldSample.scoring,
        score: "50.00",
      },
    })
  );
  assert.throws(() =>
    parseProductResponse({
      ...base,
      scoring: {
        ...intervalSample.scoring,
        score_min: "80.00",
        score_max: "70.00",
      },
    })
  );
  assert.throws(() =>
    parseProductResponse({
      ...base,
      scoring: {
        ...pointSample.scoring,
        score: "105.00",
      },
    })
  );

  // Exact decimal precision bounds (no IEEE-754 float64 rounding past 100)
  assert.throws(() =>
    parseProductResponse({
      ...base,
      scoring: {
        ...pointSample.scoring,
        score: "100.000000000000000001",
      },
    })
  );
  assert.equal(
    parseProductResponse({
      ...base,
      scoring: {
        ...pointSample.scoring,
        score: "100.00",
      },
    }).scoring?.score,
    "100.00"
  );

  // Single-band interval (grade_min == grade_max with matching grade) accepted cleanly
  const singleBandParsed = parseProductResponse({
    ...base,
    scoring: {
      ...intervalSample.scoring,
      score_min: "64.00",
      score_max: "74.00",
      grade: "B",
      grade_min: "B",
      grade_max: "B",
    },
  });
  assert.equal(singleBandParsed.scoring?.is_interval, true);
  assert.equal(singleBandParsed.scoring?.grade, "B");
  assert.equal(singleBandParsed.scoring?.grade_min, "B");

  // Single-band with mismatched grade or cross-band with non-null grade rejected
  assert.throws(() =>
    parseProductResponse({
      ...base,
      scoring: {
        ...intervalSample.scoring,
        score_min: "64.00",
        score_max: "74.00",
        grade: "A",
        grade_min: "B",
        grade_max: "B",
      },
    })
  );
  assert.throws(() =>
    parseProductResponse({
      ...base,
      scoring: {
        ...intervalSample.scoring,
        grade: "B",
      },
    })
  );
});

test("parseProductResponse accepts additive quantity and is_in_taxonomy on ingredient nodes", () => {
  const base = makeSampleProduct();
  const parsed = parseProductResponse({
    ...base,
    ingredients: [
      {
        language: "en",
        raw_text: "Flavour enhancer (635), Creative visualization",
        parse_status: "parsed",
        source_name: "open_food_facts",
        parsed_items: [
          {
            position: 1,
            id: "en:flavour-enhancer",
            text: "Flavour enhancer",
            percent: null,
            percent_estimate: null,
            percent_min: null,
            percent_max: null,
            raw_percentages: {},
            vegan: null,
            vegetarian: null,
            from_palm_oil: null,
            quantity: "635",
            is_in_taxonomy: true,
            sub_ingredients: [],
          },
          {
            position: 2,
            id: "en:Creative visualization",
            text: "Creative visualization",
            percent: null,
            percent_estimate: "8.42",
            percent_min: null,
            percent_max: null,
            raw_percentages: { percent_estimate: "8.42" },
            vegan: null,
            vegetarian: null,
            from_palm_oil: null,
            quantity: null,
            is_in_taxonomy: false,
            sub_ingredients: [],
          },
        ],
      },
    ],
  });

  const nodes = parsed.ingredients[0].parsed_items!;
  assert.equal(nodes[0].quantity, "635");
  assert.equal(nodes[0].is_in_taxonomy, true);
  assert.equal(nodes[1].quantity, null);
  assert.equal(nodes[1].is_in_taxonomy, false);

  assert.throws(() =>
    parseProductResponse({
      ...base,
      ingredients: [
        {
          ...base.ingredients[0],
          parsed_items: [
            {
              ...base.ingredients[0].parsed_items![0],
              is_in_taxonomy: "yes",
            },
          ],
        },
      ],
    })
  );
});

test("parseProxyHealthResponse and checkProxyHealth distinguish backend liveness from DB readiness", async () => {
  const okPayload = parseProxyHealthResponse({
    status: "ok",
    backend: "reachable",
    database: "not_checked",
    service: "owls-nest-backend",
    version: "0.1.0",
    note: "Liveness only",
  });
  assert.equal(okPayload.backend, "reachable");
  assert.equal(okPayload.database, "not_checked");

  assert.throws(
    () =>
      parseProxyHealthResponse({
        status: "ok",
        backend: "reachable",
        database: "reachable",
        service: "owls-nest-backend",
        version: "0.1.0",
      }),
    /not_checked/
  );

  let calledUrl = "";
  const fetched = await checkProxyHealth(async (input) => {
    calledUrl = String(input);
    return makeResponse(okPayload);
  });
  assert.equal(calledUrl, "/api/health");
  assert.equal(fetched.database, "not_checked");

  await assert.rejects(
    () =>
      checkProxyHealth(async () =>
        makeResponse(
          {
            status: "unavailable",
            backend: "timeout",
            database: "not_checked",
            error: "Backend health check timed out",
          },
          { status: 504 }
        )
      ),
    /timed out/
  );
});

test("fetchProductByBarcode handles AbortError/TimeoutError cleanly with REQUEST_TIMEOUT", async () => {
  const timeoutResult = await fetchProductByBarcode("8901058003017", {
    timeoutMs: 10,
    fetchImpl: async () => {
      const err = new Error("Request aborted due to timeout");
      err.name = "TimeoutError";
      throw err;
    },
  });

  assert.equal(timeoutResult.ok, false);
  if (!timeoutResult.ok) {
    assert.equal(timeoutResult.kind, "network_error");
    assert.equal(timeoutResult.error.code, "REQUEST_TIMEOUT");
    assert.match(timeoutResult.error.message, /timed out/i);
  }
});

test("parseProductResponse parses v3.0.0 coverage, engine_family, scoreability_tier, and dynamic profiles", () => {
  const base = makeSampleProduct();
  const parsedV3 = parseProductResponse({
    ...base,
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
      disclaimer: "Provisional OWL v3 disclaimer.",
    },
  });

  assert.equal(parsedV3.scoring?.engine_version, "v3.0.0");
  assert.equal(parsedV3.scoring?.profile, "produce_fruit_solids_100g");
  assert.equal(parsedV3.scoring?.engine_family, "solid_core");
  assert.equal(parsedV3.scoring?.scoreability_tier, "partial");
  assert.equal(parsedV3.scoring?.coverage_tier, "high_partial");
  assert.equal(parsedV3.scoring?.available_dimensions_count, 5);
  assert.equal(parsedV3.scoring?.score_floor, "82.00");
  assert.equal(parsedV3.scoring?.score_ceiling, "82.00");
  assert.equal(parsedV3.scoring?.evaluation_pathway, "deterministic");
  assert.equal(parsedV3.scoring?.ai_methodology_version, null);
  assert.equal(parsedV3.scoring?.category_resolution_explanation, null);
  assert.deepEqual(parsedV3.scoring?.category_evidence_citations, []);
});

test("parseProductResponse parses ai_assisted scoring fields and rejects invalid combinations", () => {
  const base = makeSampleProduct();
  const parsedAi = parseProductResponse({
    ...base,
    scoring: {
      engine_version: "v3.0.0",
      scoreable: true,
      profile: "chips_savoury_snacks_100g",
      engine_family: "solid_core",
      scoreability_tier: "reliable",
      profile_label: "Chips & savoury snacks (per 100 g)",
      basis: "100g",
      sugar_basis: "added_sugars",
      is_interval: false,
      score: "64.00",
      score_min: null,
      score_max: null,
      grade: "C",
      grade_min: null,
      grade_max: null,
      withholding_reason: null,
      missing_inputs: [],
      warnings: [
        "category_resolved_via_ai_evidence",
        "grade_capped_to_b_ai_category_recovery",
      ],
      negative_points: 18,
      positive_points_min: 0,
      positive_points_max: 0,
      protein_capped: true,
      classification_domain: "human_edible",
      category_id: "provisional_chips_savoury_snacks_100g",
      policy_status: "provisional_launch",
      direct_coverage_percent: "100.00",
      effective_coverage_percent: "100.00",
      coverage_tier: "complete_direct",
      available_dimensions_count: 6,
      total_dimensions_count: 6,
      dimension_breakdown: {
        energy: "direct_label",
        saturated_fat: "direct_label",
        sugars_metric: "direct_label",
        sodium: "direct_label",
        fiber: "direct_label",
        proteins: "direct_label",
      },
      score_floor: "64.00",
      score_ceiling: "64.00",
      explanation_summary:
        "Scored using all 6 label metrics. Category resolved using verified metadata evidence.",
      evaluation_pathway: "ai_assisted",
      ai_methodology_version: "ai-fallback-v1.0.0",
      category_resolution_explanation:
        "Identified as extruded fried potato/gram-flour namkeen snack from product name and ingredients.",
      category_evidence_citations: [
        { field: "product_name", quote: "Aloo Bhujia" },
        { field: "ingredients_text", quote: "Potato (42%), Gram Flour, Edible Vegetable Oil" },
      ],
      computed_at: "2026-12-30T12:00:00Z",
      disclaimer: "Provisional OWL v3 disclaimer.",
    },
  });

  assert.equal(parsedAi.scoring?.evaluation_pathway, "ai_assisted");
  assert.equal(parsedAi.scoring?.ai_methodology_version, "ai-fallback-v1.0.0");
  assert.match(
    parsedAi.scoring?.category_resolution_explanation ?? "",
    /Aloo Bhujia|namkeen/i
  );
  assert.deepEqual(parsedAi.scoring?.category_evidence_citations, [
    { field: "product_name", quote: "Aloo Bhujia" },
    {
      field: "ingredients_text",
      quote: "Potato (42%), Gram Flour, Edible Vegetable Oil",
    },
  ]);

  assert.throws(
    () =>
      parseProductResponse({
        ...base,
        scoring: {
          ...parsedAi.scoring,
          evaluation_pathway: "deterministic",
        },
      }),
    /must not set scoring\.ai_methodology_version/
  );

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

  assert.throws(
    () =>
      parseProductResponse({
        ...base,
        scoring: {
          ...parsedAi.scoring,
          category_evidence_citations: [{ field: "prompt_text", quote: "bad" }],
        },
      }),
    /Invalid scoring\.category_evidence_citations\[0\]\.field/
  );

  assert.throws(
    () =>
      parseProductResponse({
        ...base,
        scoring: {
          ...parsedAi.scoring,
          scoreable: false,
          withholding_reason: "insufficient_available_nutrients",
          score: null,
          grade: null,
        },
      }),
    /AI-assisted scoring response must be scoreable/
  );
});

test("Stage 2C-2 checkProxyHealthWithSessionCache coalesces within 30s TTL, honors forceRefresh, and clears cache on outage", async () => {
  const mem = new Map<string, string>();
  const storage: HealthStorageAdapter = {
    getItem: (k) => mem.get(k) ?? null,
    setItem: (k, v) => {
      mem.set(k, v);
    },
    removeItem: (k) => {
      mem.delete(k);
    },
  };

  let now = 1_000_000;
  let fetchCalls = 0;
  let backendUp = true;

  const mockFetch: typeof fetch = async () => {
    fetchCalls += 1;
    if (!backendUp) {
      return makeResponse(
        {
          status: "unavailable",
          backend: "unreachable",
          database: "not_checked",
          error: "Backend unreachable",
        },
        { status: 503 }
      );
    }
    return makeResponse({
      status: "ok",
      backend: "reachable",
      database: "not_checked",
      service: "owls-nest-backend",
      version: "0.1.0",
      note: "Backend HTTP liveness verified",
    });
  };

  // First call hits live endpoint and stores session entry
  const r1 = await checkProxyHealthWithSessionCache({
    fetchImpl: mockFetch,
    storage,
    nowMs: () => now,
  });
  assert.equal(r1.status, "ok");
  assert.equal(fetchCalls, 1);

  // Within 30s TTL reuses cached entry without network fetch
  now += 15_000;
  const r2 = await checkProxyHealthWithSessionCache({
    fetchImpl: mockFetch,
    storage,
    nowMs: () => now,
  });
  assert.equal(r2.status, "ok");
  assert.equal(fetchCalls, 1);

  // Explicit forceRefresh bypasses cache even within TTL
  const r3 = await checkProxyHealthWithSessionCache({
    forceRefresh: true,
    fetchImpl: mockFetch,
    storage,
    nowMs: () => now,
  });
  assert.equal(r3.status, "ok");
  assert.equal(fetchCalls, 2);

  // Outage clears cache and surfaces error instead of masking downtime
  backendUp = false;
  await assert.rejects(
    () =>
      checkProxyHealthWithSessionCache({
        forceRefresh: true,
        fetchImpl: mockFetch,
        storage,
        nowMs: () => now,
      }),
    /Backend unreachable/
  );
  assert.equal(readHealthSessionCache(storage, now), null);

  // Recovery after outage succeeds immediately
  backendUp = true;
  const r4 = await checkProxyHealthWithSessionCache({
    fetchImpl: mockFetch,
    storage,
    nowMs: () => now,
  });
  assert.equal(r4.status, "ok");
  assert.equal(fetchCalls, 4);

  // TTL boundary (> 30_000 ms) revalidates cleanly
  now += HEALTH_SESSION_CACHE_TTL_MS + 1;
  await checkProxyHealthWithSessionCache({
    fetchImpl: mockFetch,
    storage,
    nowMs: () => now,
  });
  assert.equal(fetchCalls, 5);
  clearHealthSessionCache(storage);
});
