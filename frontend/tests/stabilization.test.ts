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
      label: "Not rated",
      variant: "warning",
    }
  );
  assert.deepEqual(formatNutritionStatusBadge(makeScoring({ basis: "100g" })), {
    label: "Per 100 g",
    variant: "secondary",
  });
  assert.deepEqual(formatNutritionStatusBadge(makeScoring({ basis: "100ml" })), {
    label: "Per 100 ml",
    variant: "secondary",
  });
  assert.deepEqual(formatNutritionStatusBadge(makeScoring({ basis: null })), {
    label: "Nutrition facts",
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
    /<LabelVerificationSummary[\s\S]*product=\{product\}/,
    "product/[barcode]/page.tsx must render LabelVerificationSummary"
  );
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
    "components/product/LabelVerificationSummary.tsx",
    "components/product/NutritionScoreGauge.tsx",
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
  assert.match(nextConfig, /Content-Security-Policy/);
  assert.match(nextConfig, /frame-ancestors 'none'/);
  assert.match(nextConfig, /object-src 'none'/);
  assert.match(nextConfig, /X-Content-Type-Options/);
  assert.match(nextConfig, /X-Frame-Options/);
  assert.match(nextConfig, /Referrer-Policy/);
  assert.match(nextConfig, /X-Permitted-Cross-Domain-Policies/);
  assert.match(nextConfig, /camera=\(self\)/);

  const layoutSrc = readFrontendSource("app/layout.tsx");
  assert.match(layoutSrc, /metadataBase:\s*resolveSiteBaseUrl\(\)/);
  assert.ok(fs.existsSync(path.join(FRONTEND_ROOT, "app/robots.ts")));
  assert.ok(fs.existsSync(path.join(FRONTEND_ROOT, "app/sitemap.ts")));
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
  assert.match(homePage, /Compare two products/);
  assert.match(homePage, /hero-food-backdrop\.jpg/);
  assert.doesNotMatch(homePage, /hero-owl-pantry\.jpg/);
  assert.doesNotMatch(homePage, /<Leaf\b/);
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

test("UI contains zero pictorial emojis while permitting typography, math, and units", () => {
  const pictorialEmojiPattern = /\p{Extended_Pictographic}|\uFE0F|\u20E3/u;
  const escapedEmojiPattern = /\\u\{1[fF][0-9a-fA-F]{3,4}\}/;

  // Verify the guard preserves legitimate typography, math operators, and measurement units.
  const validTypography =
    "OWL's Nest — Nutrition ≠ Zero · 0–100 · −5 · ≥ 11 · ≤ 10.00 · ±0.5 · 2 × 50 ÷ 100 · 15 µg · 375 × 812";
  assert.doesNotMatch(validTypography, pictorialEmojiPattern);
  assert.match("Sample 🥑 avocado", pictorialEmojiPattern);
  assert.match("Check ✅ passed", pictorialEmojiPattern);

  const scanDirs = ["app", "components", "lib"];
  const offenders: string[] = [];

  function walk(dirPath: string) {
    for (const entry of fs.readdirSync(dirPath, { withFileTypes: true })) {
      const fullPath = path.join(dirPath, entry.name);
      if (entry.isDirectory()) {
        walk(fullPath);
      } else if (/\.(ts|tsx|css)$/.test(entry.name)) {
        const content = fs.readFileSync(fullPath, "utf8");
        const rel = path.relative(FRONTEND_ROOT, fullPath);
        if (pictorialEmojiPattern.test(content) || escapedEmojiPattern.test(content)) {
          offenders.push(rel);
        }
      }
    }
  }

  for (const sub of scanDirs) {
    walk(path.join(FRONTEND_ROOT, sub));
  }

  assert.deepEqual(
    offenders,
    [],
    `Found pictorial emoji characters in UI files: ${offenders.join(", ")}`
  );
});

test("brand identity integrates Option B SVG, favicon, and app-icon assets across header, footer, and metadata", () => {
  const requiredFiles = [
    "app/favicon.ico",
    "public/manifest.webmanifest",
    "public/brand/PROVENANCE.md",
    "public/brand/owls-nest-emblem.svg",
    "public/brand/owls-nest-emblem-light.svg",
    "public/brand/owls-nest-emblem-dark.svg",
    "public/brand/owls-nest-lockup-horizontal-light.svg",
    "public/brand/owls-nest-lockup-horizontal-dark.svg",
    "public/brand/owls-nest-lockup-stacked-light.svg",
    "public/brand/owls-nest-lockup-stacked-dark.svg",
    "public/brand/owls-nest-icon.svg",
    "public/brand/favicon-16x16.png",
    "public/brand/favicon-32x32.png",
    "public/brand/apple-touch-icon.png",
    "public/brand/icon-192.png",
    "public/brand/icon-512.png",
    "public/brand/icon-dark-512.png",
  ];

  for (const rel of requiredFiles) {
    const full = path.join(FRONTEND_ROOT, rel);
    assert.ok(fs.existsSync(full), `Missing brand asset: ${rel}`);
    assert.ok(fs.statSync(full).size > 0, `Empty brand asset: ${rel}`);
  }

  const header = readFrontendSource("components/layout/Header.tsx");
  const footer = readFrontendSource("components/layout/Footer.tsx");
  const layout = readFrontendSource("app/layout.tsx");

  assert.match(header, /\bOwlsNestHorizontalLogo\b/);
  assert.match(footer, /\bOwlsNestStackedLogo\b/);
  assert.match(layout, /manifest:\s*["']\/manifest\.webmanifest["']/);
  assert.match(layout, /\/brand\/owls-nest-icon\.svg/);
  assert.match(layout, /\/brand\/apple-touch-icon\.png/);

  const owlMark = readFrontendSource("components/ui/owl-mark.tsx");
  assert.match(owlMark, /aria-label="OWL's NEST"/);
  assert.doesNotMatch(owlMark, /aria-label="OWL'S NEST"/);
  assert.match(owlMark, /#14564A/);
  assert.match(owlMark, /#F5F7EF/);
  assert.match(owlMark, /#D98260/);
  assert.doesNotMatch(owlMark, /#352A23|#A94F35|#221610|#A9411A|#E08248/i);
});

test("Jade & Apricot palette eliminates old brown/espresso theme while keeping semantic nutrition grades", () => {
  const globalsCss = readFrontendSource("app/globals.css");
  const globalError = readFrontendSource("app/global-error.tsx");
  const scanner = readFrontendSource("components/scanner/BarcodeScanner.tsx");
  const homePage = readFrontendSource("app/page.tsx");
  const entryForm = readFrontendSource("components/lookup/BarcodeEntryForm.tsx");
  const manifest = readFrontendSource("public/manifest.webmanifest");

  for (const [label, src] of [
    ["globals.css", globalsCss],
    ["global-error.tsx", globalError],
    ["BarcodeScanner.tsx", scanner],
    ["app/page.tsx", homePage],
    ["BarcodeEntryForm.tsx", entryForm],
    ["manifest.webmanifest", manifest],
  ] as const) {
    assert.doesNotMatch(
      src,
      /#144D2F|#14221B|#121C16|#F7F5EE|#E6EFE1|#352a23|#fff9ed|#a94f35|#c96b32|#e08248|#1c1511|#251c17|#3e3026|#221610|#a9411a|#f3d878|#fbf0c9|border-emerald-400|bg-emerald-500|text-emerald-300/i,
      `${label} must not retain old espresso/brown or legacy forest-green brand styles`
    );
  }

  assert.match(globalsCss, /--background:\s*#f5f7ef;/i);
  assert.match(globalsCss, /--foreground:\s*#26342d;/i);
  assert.match(globalsCss, /--primary:\s*#14564a;/i);
  assert.match(globalsCss, /--secondary:\s*#e0ede1;/i);
  assert.match(globalsCss, /--highlight-warm:\s*#f0cf72;/i);
  assert.match(globalsCss, /--ring:\s*#348474;/i);
  assert.match(globalsCss, /--surface-subtle:\s*#20312a;/i);
  assert.match(globalsCss, /--accent-foreground:\s*#f0cf72;/i);

  assert.match(scanner, /bg-\[#15211C\]/);
  assert.match(scanner, /border-\[#F0CF72\]/);
  assert.match(entryForm, /bg-\[#D98260\]/);

  // Ensure warning tokens stay crisp red (no muddy brown dark-amber hues 62/70/72/78).
  assert.doesNotMatch(
    globalsCss,
    /--status-warning-[a-z]+:\s*oklch\([^)]*\s+(62|70|72|78|84)\)/
  );
  assert.match(globalsCss, /--status-warning-bg:\s*oklch\(0\.248 0\.058 28\);/);
  assert.doesNotMatch(globalsCss, /#7a6525/i);

  const nutritionGuide = readFrontendSource("components/home/NutritionScoringGuide.tsx");
  assert.match(nutritionGuide, /GRADE_SCALE_BANDS_A_TO_E/);
  assert.doesNotMatch(nutritionGuide, /#65A30D|#D97706/);

  const homeGradeSrc = readFrontendSource("app/page.tsx");
  const aboutScoringSrc = readFrontendSource("app/about/scoring/page.tsx");
  const compareViewSrc = readFrontendSource(
    "components/compare/ProductComparisonView.tsx"
  );
  for (const [label, src] of [
    ["app/page.tsx", homeGradeSrc],
    ["app/about/scoring/page.tsx", aboutScoringSrc],
    ["components/compare/ProductComparisonView.tsx", compareViewSrc],
  ] as const) {
    assert.match(
      src,
      /GRADE_SCALE_|resolveComparisonScoreBadgeClass/,
      `${label} must consume shared GRADE_SCALE_* constants or resolveComparisonScoreBadgeClass`
    );
    assert.doesNotMatch(
      src,
      /#65A30D|#D97706/i,
      `${label} must not retain old Lime B (#65A30D) or Amber C (#D97706) grade colours`
    );
  }

  assert.match(globalsCss, /\/\* Grade B \(Lime-Sage\) \*\//);
  assert.match(globalsCss, /\/\* Grade C \(Golden Yellow\) \*\//);

  const formattersSrc = readFrontendSource("lib/formatters.ts");
  assert.match(formattersSrc, /#279447/);
  assert.match(formattersSrc, /#9BCB35/);
  assert.match(formattersSrc, /#FFC928/);
  assert.match(formattersSrc, /#FF7A1A/);
  assert.match(formattersSrc, /#F04438/);
  assert.match(formattersSrc, /bg-\[#9BCB35\] text-\[#26342D\]/);
  assert.match(formattersSrc, /bg-\[#FFC928\] text-\[#26342D\]/);
  assert.doesNotMatch(formattersSrc, /#2563EB|#3B82F6/);
});

test("consumer simplification removes A-E as primary UI rating and gates technical details behind disclosures", () => {
  const homePage = readFrontendSource("app/page.tsx");
  const header = readFrontendSource("components/layout/Header.tsx");
  const nutritionGuide = readFrontendSource("components/home/NutritionScoringGuide.tsx");
  const gauge = readFrontendSource("components/product/NutritionScoreGauge.tsx");
  const summary = readFrontendSource("components/product/LabelVerificationSummary.tsx");
  const nutrition = readFrontendSource("components/product/NutritionSection.tsx");
  const provenance = readFrontendSource("components/product/DataQualityProvenanceSection.tsx");
  const compareView = readFrontendSource("components/compare/ProductComparisonView.tsx");
  const allergens = readFrontendSource("components/product/AllergensSection.tsx");

  assert.doesNotMatch(homePage, /A–E Grading/);
  assert.match(homePage, /Score Out of 10/);
  assert.doesNotMatch(header, />Methodology</);
  assert.match(header, /How it works/);
  assert.doesNotMatch(nutritionGuide, /A–E/);
  assert.match(nutritionGuide, /Not enough reliable data to rate/);
  assert.doesNotMatch(gauge, /Grade [A-E]/);
  assert.match(gauge, />\s*10\s*<\/text>/);
  assert.match(summary, /ConsumerWarningsList/);
  assert.match(summary, /buildPositiveHighlights/);
  assert.match(nutrition, /Nutrition overview/);
  assert.match(nutrition, /View full nutrition details/);
  assert.match(provenance, /Where this information comes from/);
  assert.match(provenance, /View source & record details/);
  assert.match(compareView, /Nutrition overview/);
  assert.match(compareView, /Information unavailable/);
  assert.doesNotMatch(allergens, /item\.rawTag/);

  // Provisional non-clinical, non-Nutri-Score disclosure & interval badge color wiring
  const aboutScoring = readFrontendSource("app/about/scoring/page.tsx");
  for (const [label, src] of [
    ["LabelVerificationSummary.tsx", summary],
    ["ProductComparisonView.tsx", compareView],
    ["about/scoring/page.tsx", aboutScoring],
  ] as const) {
    assert.match(
      src,
      /PROVISIONAL_SCORING_DISCLOSURE/,
      `${label} must wire PROVISIONAL_SCORING_DISCLOSURE`
    );
  }
  assert.match(summary, /scoringSummary\.disclaimer \?\? PROVISIONAL_SCORING_DISCLOSURE/);
  assert.match(compareView, /resolveComparisonScoreBadgeClass/);
  assert.doesNotMatch(
    compareView,
    /<Badge variant="success"/,
    "ProductComparisonView must not hardcode variant='success' for scored/interval pills"
  );
});
