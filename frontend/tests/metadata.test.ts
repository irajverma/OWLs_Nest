import test from "node:test";
import assert from "node:assert/strict";

import {
  buildComparePageMetadata,
  buildProductJsonLd,
  buildProductPageMetadata,
  resolveSiteBaseUrl,
  serializeJsonLdSafe,
} from "../lib/metadata";
import robots from "../app/robots";
import sitemap from "../app/sitemap";
import type { ProductRouteViewModel } from "../lib/product-view";
import type { ProductResponse, ProductScoringResponse } from "../lib/types";

function makeScoring(
  overrides: Partial<ProductScoringResponse> = {}
): ProductScoringResponse {
  return {
    engine_version: "v1.1.0",
    scoreable: true,
    profile: "general_solid_foods_100g",
    basis: "100g",
    sugar_basis: "added_sugars",
    is_interval: false,
    score: "2.00",
    score_min: "2.00",
    score_max: "2.00",
    grade: "B",
    grade_min: "B",
    grade_max: "B",
    withholding_reason: null,
    missing_inputs: [],
    warnings: [],
    negative_points: 4,
    positive_points_min: 2,
    positive_points_max: 2,
    protein_capped: false,
    computed_at: "2026-12-22T12:00:00Z",
    disclaimer: "Provisional score.",
    ...overrides,
  };
}

function makeProduct(overrides: Partial<ProductResponse> = {}): ProductResponse {
  return {
    gtin14: "03017620422003",
    barcode: "3017620422003",
    barcode_format: "EAN_13",
    product_type: "food",
    identity: {
      name: "Organic Oat Crackers",
      brand: "OWL Bakery",
      generic_name: null,
      quantity_text: "200 g",
      serving_size_text: "25 g",
      serving_quantity: "25.000",
      serving_quantity_unit: "g",
      image_url: "https://images.openfoodfacts.org/crackers.jpg",
      image_thumb_url: "javascript:alert(1)",
      primary_lang: "en",
      countries_tags: ["en:france"],
      languages_tags: ["en:english"],
    },
    nutrition: {
      facts: [
        {
          nutrient_key: "energy_kcal",
          basis: "100g",
          value: "420.0000",
          reported_value: null,
          unit: "kcal",
          data_state: "known",
          value_origin: "declared",
          source_name: "open_food_facts",
          raw_value_text: "420",
          raw_unit: "kcal",
          issue: null,
        },
        {
          nutrient_key: "sodium",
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
          nutrient_key: "sugars",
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
      missing_fields: ["100g:sugars"],
    },
    ingredients: [],
    allergens: { items: [], conflicts: [] },
    scoring: null,
    data_quality: {
      source_completeness_score: "0.8000",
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
      source_last_modified_at: "2026-12-20T00:00:00Z",
      retrieved_at: "2026-12-22T12:00:00Z",
      normalized_at: "2026-12-22T12:00:00Z",
      expires_at: "2027-01-21T12:00:00Z",
      source_status: "active",
      last_refresh_status: "success",
      cache_status: "fresh_hit",
      freshness_warning: false,
      stale_reason: null,
      attribution: "Data sourced from Open Food Facts.",
      disclaimer: "Read label before consumption.",
    },
    ...overrides,
  };
}

test("buildProductPageMetadata filters unsafe images and preserves null vs scored descriptions", () => {
  const unexposedView: ProductRouteViewModel = {
    kind: "ok",
    submittedBarcode: "3017620422003",
    product: makeProduct({ scoring: null }),
  };
  const metaNullScore = buildProductPageMetadata(unexposedView);
  assert.equal(metaNullScore.title, "Organic Oat Crackers (OWL Bakery)");
  assert.ok(!String(metaNullScore.description).includes("Nutrition grade"));
  const ogImages = (metaNullScore.openGraph as { images?: Array<{ url: string }> })?.images;
  assert.deepEqual(ogImages, [
    {
      url: "https://images.openfoodfacts.org/crackers.jpg",
      alt: "Organic Oat Crackers",
    },
  ]);

  const intervalView: ProductRouteViewModel = {
    kind: "ok",
    submittedBarcode: "3017620422003",
    product: makeProduct({
      scoring: makeScoring({
        is_interval: true,
        score: null,
        score_min: "55.00",
        score_max: "68.00",
        grade: null,
        grade_min: "C",
        grade_max: "B",
      }),
    }),
  };
  const metaInterval = buildProductPageMetadata(intervalView);
  assert.ok(String(metaInterval.description).includes("Provisional nutrition score 5.5\u20136.8 out of 10."));

  const withheldView: ProductRouteViewModel = {
    kind: "ok",
    submittedBarcode: "3017620422003",
    product: makeProduct({
      scoring: makeScoring({
        scoreable: false,
        grade: null,
        grade_min: null,
        grade_max: null,
        withholding_reason: "missing_required_nutrient",
      }),
    }),
  };
  const metaWithheld = buildProductPageMetadata(withheldView);
  assert.ok(String(metaWithheld.description).includes("Not enough reliable data to rate."));
});

test("buildProductPageMetadata sets noindex only for terminal missing/invalid barcode errors", () => {
  const notFoundMeta = buildProductPageMetadata({
    kind: "error",
    submittedBarcode: "0000000000000",
    failure: {
      ok: false,
      kind: "not_found",
      status: 404,
      error: { code: "PRODUCT_NOT_FOUND", message: "Missing", details: null },
      retryAfterSeconds: null,
    },
    presentation: {
      kind: "not_found",
      code: "PRODUCT_NOT_FOUND",
      httpStatusLabel: "HTTP 404",
      title: "Product not found",
      description: "No Open Food Facts record exists for this barcode.",
      guidance: "Verify digits.",
      canRetry: false,
      retryAfterSeconds: null,
      tone: "secondary",
    },
  });
  assert.deepEqual(notFoundMeta.robots, { index: false, follow: false });

  const upstreamMeta = buildProductPageMetadata({
    kind: "error",
    submittedBarcode: "3017620422003",
    failure: {
      ok: false,
      kind: "upstream_unavailable",
      status: 503,
      error: { code: "OFF_UNAVAILABLE", message: "Timeout", details: null },
      retryAfterSeconds: 30,
    },
    presentation: {
      kind: "upstream_unavailable",
      code: "OFF_UNAVAILABLE",
      httpStatusLabel: "HTTP 503",
      title: "Lookup temporarily unavailable",
      description: "Retry shortly.",
      guidance: "Retry shortly.",
      canRetry: true,
      retryAfterSeconds: 30,
      tone: "warning",
    },
  });
  assert.equal(upstreamMeta.robots, undefined);
});

test("buildProductJsonLd preserves exact zero decimals, excludes unknown fields, and serializeJsonLdSafe escapes HTML/script payloads", () => {
  const payload = buildProductJsonLd(
    makeProduct({
      identity: {
        ...makeProduct().identity,
        name: 'Crackers </script><script>alert("xss")</script> & More',
      },
    })
  );

  const nutrition = payload.nutrition as Record<string, unknown>;
  assert.equal(nutrition["@type"], "NutritionInformation");
  assert.equal(nutrition.servingSize, "100 g");
  assert.equal(nutrition.calories, "420.0000 kcal");
  assert.equal(nutrition.sodiumContent, "0.0000 g");
  assert.equal("sugarContent" in nutrition, false);

  const serialized = serializeJsonLdSafe(payload);
  assert.ok(!serialized.includes("</script>"));
  assert.ok(serialized.includes("\\u003c/script\\u003e"));
  assert.ok(serialized.includes("\\u0026"));

  const roundTripped = JSON.parse(serialized) as { name: string };
  assert.equal(roundTripped.name, 'Crackers </script><script>alert("xss")</script> & More');
});

test("buildComparePageMetadata adapts cleanly to empty, single, and paired queries", () => {
  assert.equal(buildComparePageMetadata().title, "Compare Products");
  assert.equal(
    buildComparePageMetadata({ barcodeA: "3017620422003", barcodeB: null }).title,
    "Compare Product 3017620422003"
  );
  assert.equal(
    buildComparePageMetadata({ barcodeA: "3017620422003", barcodeB: "3228857000166" }).title,
    "Compare 3017620422003 vs 3228857000166"
  );
});

test("resolveSiteBaseUrl, robots, and sitemap follow safe production origin precedence", () => {
  const prevSite = process.env.NEXT_PUBLIC_SITE_URL;
  const prevProd = process.env.VERCEL_PROJECT_PRODUCTION_URL;
  const prevVercel = process.env.VERCEL_URL;
  try {
    delete process.env.NEXT_PUBLIC_SITE_URL;
    delete process.env.VERCEL_PROJECT_PRODUCTION_URL;
    delete process.env.VERCEL_URL;
    assert.equal(resolveSiteBaseUrl().origin, "http://localhost:3000");

    process.env.VERCEL_URL = "preview-owls.vercel.app";
    assert.equal(resolveSiteBaseUrl().origin, "https://preview-owls.vercel.app");

    process.env.VERCEL_PROJECT_PRODUCTION_URL = "owls-nest-web.vercel.app";
    assert.equal(resolveSiteBaseUrl().origin, "https://owls-nest-web.vercel.app");

    process.env.NEXT_PUBLIC_SITE_URL = "https://owlsnest.example/path-ignored";
    assert.equal(resolveSiteBaseUrl().origin, "https://owlsnest.example");

    const robotsConfig = robots();
    assert.equal(robotsConfig.sitemap, "https://owlsnest.example/sitemap.xml");
    assert.deepEqual(robotsConfig.rules, [
      {
        userAgent: "*",
        allow: ["/", "/scan", "/compare", "/about/scoring", "/product/"],
        disallow: ["/api/"],
      },
    ]);

    const entries = sitemap();
    assert.ok(entries.some((e) => e.url === "https://owlsnest.example/"));
    assert.ok(entries.some((e) => e.url === "https://owlsnest.example/scan"));
    assert.ok(entries.some((e) => e.url === "https://owlsnest.example/compare"));
    assert.ok(entries.some((e) => e.url === "https://owlsnest.example/about/scoring"));
    assert.ok(entries.some((e) => e.url === "https://owlsnest.example/product/8901058003017"));
  } finally {
    if (prevSite === undefined) delete process.env.NEXT_PUBLIC_SITE_URL;
    else process.env.NEXT_PUBLIC_SITE_URL = prevSite;
    if (prevProd === undefined) delete process.env.VERCEL_PROJECT_PRODUCTION_URL;
    else process.env.VERCEL_PROJECT_PRODUCTION_URL = prevProd;
    if (prevVercel === undefined) delete process.env.VERCEL_URL;
    else process.env.VERCEL_URL = prevVercel;
  }
});
