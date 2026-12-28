import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";

import { formatNutritionStatusBadge } from "../lib/formatters";
import type { ProductScoringResponse } from "../lib/types";

function resolveFrontendRoot(): string {
  const candidates = [
    process.cwd(),
    path.resolve(process.cwd(), "frontend"),
    path.resolve(__dirname, ".."),
    path.resolve(__dirname, "..", ".."),
    path.resolve(__dirname, "..", "..", ".."),
  ];
  for (const dir of candidates) {
    if (
      fs.existsSync(path.join(dir, "app")) &&
      fs.existsSync(path.join(dir, "components"))
    ) {
      return dir;
    }
  }
  throw new Error(`Could not locate frontend root from ${process.cwd()}`);
}

const FRONTEND_ROOT = resolveFrontendRoot();

function readFrontendSource(relPath: string): string {
  return fs.readFileSync(path.join(FRONTEND_ROOT, relPath), "utf8");
}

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
    computed_at: "2026-12-27T12:00:00Z",
    disclaimer: "Provisional score.",
    ...overrides,
  };
}

test("formatNutritionStatusBadge reflects unavailable, withheld, and scored states", () => {
  assert.deepEqual(formatNutritionStatusBadge(null), {
    label: "Facts only · Score unavailable",
    variant: "outline",
  });
  assert.deepEqual(formatNutritionStatusBadge(undefined), {
    label: "Facts only · Score unavailable",
    variant: "outline",
  });
  assert.deepEqual(
    formatNutritionStatusBadge(
      makeScoring({
        scoreable: false,
        basis: null,
        score: null,
        score_min: null,
        score_max: null,
        grade: null,
        grade_min: null,
        grade_max: null,
        withholding_reason: "insufficient_nutrition",
      })
    ),
    {
      label: "Score withheld",
      variant: "warning",
    }
  );
  assert.deepEqual(formatNutritionStatusBadge(makeScoring({ basis: "100g" })), {
    label: "Scored basis: 100g",
    variant: "secondary",
  });
  assert.deepEqual(formatNutritionStatusBadge(makeScoring({ basis: "100ml" })), {
    label: "Scored basis: 100ml",
    variant: "secondary",
  });
  assert.deepEqual(formatNutritionStatusBadge(makeScoring({ basis: null })), {
    label: "Scored facts",
    variant: "secondary",
  });
});

test("dynamic product and compare routes opt out of static prerender caching while static routes stay static", () => {
  const productPage = readFrontendSource("app/product/[barcode]/page.tsx");
  const comparePage = readFrontendSource("app/compare/page.tsx");
  for (const [label, src] of [
    ["product/[barcode]/page.tsx", productPage],
    ["compare/page.tsx", comparePage],
  ] as const) {
    assert.match(
      src,
      /import\s*\{[^}]*\bconnection\b[^}]*\}\s*from\s*["']next\/server["']/,
      `${label} must import connection from next/server`
    );
    assert.match(
      src,
      /\bawait\s+connection\(\)/,
      `${label} must await connection() to prevent caching transient lookup failures`
    );
  }

  assert.match(
    productPage,
    /<NutritionSection[\s\S]*scoring=\{product\.scoring\}/,
    "product/[barcode]/page.tsx must pass product.scoring to NutritionSection"
  );

  for (const staticRoute of [
    "app/page.tsx",
    "app/about/scoring/page.tsx",
    "app/scan/page.tsx",
  ]) {
    const src = readFrontendSource(staticRoute);
    assert.doesNotMatch(
      src,
      /\bconnection\(\)/,
      `${staticRoute} should remain statically prerendered without dynamic connection()`
    );
  }
});

test("product and compare UI cards preserve min-w-0 and wrap-anywhere mobile overflow guards", () => {
  const guardedComponents = [
    "components/product/DataQualityProvenanceSection.tsx",
    "components/product/ProductIdentityCard.tsx",
    "components/product/IngredientsSection.tsx",
    "components/product/AllergensSection.tsx",
    "components/product/NutritionSection.tsx",
    "components/compare/ProductComparisonView.tsx",
  ];
  for (const relPath of guardedComponents) {
    const src = readFrontendSource(relPath);
    assert.match(
      src,
      /\bmin-w-0\b/,
      `${relPath} must include min-w-0 to allow flex/grid shrinking at 375px`
    );
    if (
      relPath !== "components/product/NutritionSection.tsx"
    ) {
      assert.match(
        src,
        /\bwrap-anywhere\b/,
        `${relPath} must include wrap-anywhere for long unbroken tokens at 375px`
      );
    }
  }
});

test("nutrition badge copy and sample barcodes avoid stale or synthetic dummy strings", () => {
  const nutritionSection = readFrontendSource(
    "components/product/NutritionSection.tsx"
  );
  assert.doesNotMatch(
    nutritionSection,
    /No nutrition score computed/,
    "NutritionSection must not render hardcoded 'No nutrition score computed'"
  );
  assert.match(nutritionSection, /\bformatNutritionStatusBadge\b/);

  const entryForm = readFrontendSource(
    "components/lookup/BarcodeEntryForm.tsx"
  );
  const compareForm = readFrontendSource(
    "components/compare/CompareClientForm.tsx"
  );
  for (const [label, src] of [
    ["BarcodeEntryForm.tsx", entryForm],
    ["CompareClientForm.tsx", compareForm],
  ] as const) {
    assert.doesNotMatch(
      src,
      /012345678905/,
      `${label} should not use the unverified synthetic barcode 012345678905`
    );
    assert.match(src, /8901058003017/);
  }
});

test("ProductErrorView renders an h1 heading and next.config.ts defines baseline security headers with camera=(self)", () => {
  const errorView = readFrontendSource(
    "components/product/ProductErrorView.tsx"
  );
  assert.match(errorView, /<h1[\s>]/);
  assert.match(errorView, /presentation\.title/);

  const nextConfig = readFrontendSource("next.config.ts");
  assert.match(nextConfig, /X-Content-Type-Options/);
  assert.match(nextConfig, /X-Frame-Options/);
  assert.match(nextConfig, /Referrer-Policy/);
  assert.match(nextConfig, /camera=\(self\)/);
});

test("UI redesign preserves safety visibility, mobile nutrition cards, and footer-scoped telemetry", () => {
  const homePage = readFrontendSource("app/page.tsx");
  const footer = readFrontendSource("components/layout/Footer.tsx");
  assert.doesNotMatch(homePage, /HealthStatusIndicator/);
  assert.match(footer, /<HealthStatusIndicator\b/);

  const nutritionSection = readFrontendSource(
    "components/product/NutritionSection.tsx"
  );
  assert.match(nutritionSection, /\bmd:hidden\b/);
  assert.match(nutritionSection, /SegmentedControl/);

  const ingredientsSection = readFrontendSource(
    "components/product/IngredientsSection.tsx"
  );
  assert.match(ingredientsSection, /Original ingredient statement/);
  const origIdx = ingredientsSection.indexOf("Original ingredient statement");
  const discIdx = ingredientsSection.indexOf("<DisclosureSection");
  assert.ok(origIdx > 0 && discIdx > origIdx, "Original ingredient statement must remain visible outside collapsible tree disclosure");

  const dataQualitySection = readFrontendSource(
    "components/product/DataQualityProvenanceSection.tsx"
  );
  assert.match(dataQualitySection, /splitDataQualityWarnings/);
  assert.match(dataQualitySection, /Data quality alerts/);
});

test("V2 design keeps light-first default, /api/health SSRF lock, and honest ungraded homepage samples", () => {
  const layout = readFrontendSource("app/layout.tsx");
  assert.doesNotMatch(
    layout,
    /prefers-color-scheme:\s*dark/,
    "First-load theme must default to sunlit light mode unless explicitly saved as dark"
  );

  const healthProxy = readFrontendSource("app/api/health/route.ts");
  assert.match(healthProxy, /const targetUrl = `\$\{apiBaseUrl\}\/health`;/);
  assert.doesNotMatch(healthProxy, /fetch\(\s*[^t][^a][^r][^g][^e][^t]/);
  assert.match(healthProxy, /database:\s*["']not_checked["']/);
  assert.match(healthProxy, /AbortSignal\.timeout/);

  const homePage = readFrontendSource("app/page.tsx");
  assert.match(homePage, /href="\/scan"/);
  assert.match(homePage, /Scan with Camera/);
  assert.match(homePage, /NutritionScoringGuide/);
  assert.match(homePage, /SampleProductCards/);

  const sampleCards = readFrontendSource(
    "components/home/SampleProductCards.tsx"
  );
  assert.match(sampleCards, /8901058003017/);
  assert.match(sampleCards, /89080795/);
  assert.match(sampleCards, /8901414000056/);
  assert.doesNotMatch(sampleCards, /Excellent Choice|Good source of vitamins/i);

  const healthIndicator = readFrontendSource(
    "components/lookup/HealthStatusIndicator.tsx"
  );
  assert.match(healthIndicator, /checkProxyHealth/);
  assert.match(healthIndicator, /Service online/);
  assert.doesNotMatch(healthIndicator, /200 OK|API liveness|DB readiness|DB not checked/);

  const compareForm = readFrontendSource(
    "components/compare/CompareClientForm.tsx"
  );
  assert.match(compareForm, /Try Pazzta vs\. Nutella/);
  assert.match(compareForm, /setBarcodeA\("8901058003017"\)/);
  assert.match(compareForm, /setBarcodeB\("3017620422003"\)/);
});
