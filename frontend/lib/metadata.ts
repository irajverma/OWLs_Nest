/**
 * Pure metadata, OpenGraph, and safe Schema.org JSON-LD builders.
 * Zero React/DOM imports so Node test runner executes this module directly.
 */

import type { Metadata } from "next";
import { getPrimaryCompareBasis, type CompareQueryPair } from "./compare";
import type { ProductRouteViewModel } from "./product-view";
import type { NutritionValueResponse, ProductResponse } from "./types";
import { isSafeHttpUrl } from "./urls";

const JSON_LD_NUTRIENT_MAP: Readonly<Record<string, string>> = {
  energy_kcal: "calories",
  fat: "fatContent",
  saturated_fat: "saturatedFatContent",
  carbohydrates: "carbohydrateContent",
  sugars: "sugarContent",
  fiber: "fiberContent",
  proteins: "proteinContent",
  sodium: "sodiumContent",
};

function normalizeSiteOrigin(raw: string | undefined, defaultScheme: "https" | "http"): URL | null {
  if (typeof raw !== "string" || raw.trim() === "") {
    return null;
  }
  const trimmed = raw.trim().replace(/\/+$/, "");
  const withScheme = /^[a-z]+:\/\//i.test(trimmed)
    ? trimmed
    : `${defaultScheme}://${trimmed}`;
  try {
    const parsed = new URL(withScheme);
    if (parsed.protocol !== "https:" && parsed.protocol !== "http:") {
      return null;
    }
    return new URL(parsed.origin);
  } catch {
    return null;
  }
}

/**
 * Resolves the canonical public website base URL for `metadataBase`, `robots.txt`,
 * and `sitemap.xml` without exposing internal backend URLs.
 */
export function resolveSiteBaseUrl(): URL {
  return (
    normalizeSiteOrigin(process.env.NEXT_PUBLIC_SITE_URL, "https") ??
    normalizeSiteOrigin(process.env.VERCEL_PROJECT_PRODUCTION_URL, "https") ??
    normalizeSiteOrigin(process.env.VERCEL_URL, "https") ??
    new URL("http://localhost:3000")
  );
}

function sanitizeText(value: string | null | undefined): string | null {
  if (typeof value !== "string") {
    return null;
  }
  const trimmed = value.trim();
  return trimmed === "" ? null : trimmed;
}

function collectSafeImages(product: ProductResponse): string[] {
  const seen = new Set<string>();
  const images: string[] = [];
  for (const candidate of [
    product.identity.image_url,
    product.identity.image_thumb_url,
  ]) {
    if (isSafeHttpUrl(candidate)) {
      const normalized = candidate.trim();
      if (!seen.has(normalized)) {
        seen.add(normalized);
        images.push(normalized);
      }
    }
  }
  return images;
}

import { formatScoreOutOf10 } from "./formatters";

function summarizeScoringForMetadata(product: ProductResponse): string | null {
  const scoring = product.scoring;
  if (scoring === null) {
    return null;
  }
  if (!scoring.scoreable) {
    return "Not enough reliable data to rate.";
  }
  if (scoring.is_interval && scoring.score_min && scoring.score_max) {
    const min10 = formatScoreOutOf10(scoring.score_min) ?? "?";
    const max10 = formatScoreOutOf10(scoring.score_max) ?? "?";
    return `Provisional nutrition score ${min10}\u2013${max10} out of 10.`;
  }
  const s10 = formatScoreOutOf10(scoring.score);
  if (s10 !== null) {
    return `Provisional nutrition score ${s10} out of 10.`;
  }
  return null;
}

/**
 * Builds Next.js page + OpenGraph metadata from a resolved product route view model.
 */
export function buildProductPageMetadata(view: ProductRouteViewModel): Metadata {
  if (view.kind === "error") {
    const title = `${view.presentation.title} (${view.submittedBarcode || "Lookup"})`;
    const description = view.presentation.description;
    const isTerminalMissing =
      view.failure.kind === "not_found" || view.failure.kind === "invalid_barcode";

    return {
      title,
      description,
      ...(isTerminalMissing ? { robots: { index: false, follow: false } } : {}),
      openGraph: {
        type: "website",
        title,
        description,
      },
      twitter: {
        card: "summary",
        title,
        description,
      },
    };
  }

  const product = view.product;
  const displayName =
    sanitizeText(product.identity.name) ?? `Product ${product.barcode}`;
  const brand = sanitizeText(product.identity.brand);
  const title = brand ? `${displayName} (${brand})` : displayName;

  const summaryParts = [
    brand ? `${displayName} by ${brand}` : displayName,
    `Barcode ${product.barcode}`,
    summarizeScoringForMetadata(product),
    "Nutrition facts, ingredients, allergens, and Open Food Facts provenance.",
  ].filter((part): part is string => part !== null);
  const description = summaryParts.join(" — ");

  const safeImages = collectSafeImages(product);
  const ogImages =
    safeImages.length > 0
      ? safeImages.map((url) => ({ url, alt: displayName }))
      : undefined;

  return {
    title,
    description,
    openGraph: {
      type: "website",
      title,
      description,
      ...(ogImages ? { images: ogImages } : {}),
    },
    twitter: {
      card: safeImages.length > 0 ? "summary_large_image" : "summary",
      title,
      description,
      ...(safeImages.length > 0 ? { images: safeImages } : {}),
    },
  };
}

/**
 * Builds Next.js page + OpenGraph metadata for `/compare`.
 */
export function buildComparePageMetadata(pair?: CompareQueryPair): Metadata {
  const barcodeA = sanitizeText(pair?.barcodeA);
  const barcodeB = sanitizeText(pair?.barcodeB);

  let title = "Compare Products";
  let description =
    "Compare two packaged food products side-by-side by barcode across nutrition facts, provisional scores, allergens, and Open Food Facts data quality.";

  if (barcodeA && barcodeB) {
    title = `Compare ${barcodeA} vs ${barcodeB}`;
    description = `Side-by-side comparison of barcodes ${barcodeA} and ${barcodeB} across nutrition facts, provisional scores, allergens, and provenance.`;
  } else if (barcodeA || barcodeB) {
    const single = barcodeA ?? barcodeB;
    title = `Compare Product ${single}`;
    description = `Select a second barcode to compare alongside product ${single}.`;
  }

  return {
    title,
    description,
    openGraph: {
      type: "website",
      title,
      description,
    },
    twitter: {
      card: "summary",
      title,
      description,
    },
  };
}

function formatJsonLdNutrientValue(fact: NutritionValueResponse): string | null {
  if (fact.data_state !== "known" || fact.value === null) {
    return null;
  }
  const unit = sanitizeText(fact.unit);
  if (fact.nutrient_key === "energy_kcal") {
    return `${fact.value} ${unit ?? "kcal"}`;
  }
  return unit ? `${fact.value} ${unit}` : fact.value;
}

/**
 * Builds a conservative Schema.org Product + NutritionInformation payload.
 * Never coerces null/unknown/conflicting nutrition facts to zero.
 */
export function buildProductJsonLd(
  product: ProductResponse
): Record<string, unknown> {
  const displayName =
    sanitizeText(product.identity.name) ?? `Packaged food product (${product.barcode})`;
  const brand = sanitizeText(product.identity.brand);
  const safeImages = collectSafeImages(product);

  const jsonLd: Record<string, unknown> = {
    "@context": "https://schema.org",
    "@type": "Product",
    name: displayName,
    gtin14: product.gtin14,
    sku: product.barcode,
  };

  if (brand !== null) {
    jsonLd.brand = {
      "@type": "Brand",
      name: brand,
    };
  }

  if (safeImages.length === 1) {
    jsonLd.image = safeImages[0];
  } else if (safeImages.length > 1) {
    jsonLd.image = safeImages;
  }

  const primaryBasis = getPrimaryCompareBasis(product);
  if (primaryBasis === "100g" || primaryBasis === "100ml") {
    const nutritionInfo: Record<string, unknown> = {
      "@type": "NutritionInformation",
      servingSize: primaryBasis === "100g" ? "100 g" : "100 ml",
    };
    let knownCount = 0;

    for (const fact of product.nutrition.facts) {
      if (fact.basis !== primaryBasis) {
        continue;
      }
      const schemaField = JSON_LD_NUTRIENT_MAP[fact.nutrient_key];
      if (!schemaField) {
        continue;
      }
      const formatted = formatJsonLdNutrientValue(fact);
      if (formatted !== null) {
        nutritionInfo[schemaField] = formatted;
        knownCount += 1;
      }
    }

    if (knownCount > 0) {
      jsonLd.nutrition = nutritionInfo;
    }
  }

  return jsonLd;
}

/**
 * Serializes JSON-LD safely for HTML `<script type="application/ld+json">` injection
 * by escaping script-breaking characters (`<`, `>`, `&`, line/paragraph separators).
 */
export function serializeJsonLdSafe(payload: Record<string, unknown>): string {
  return JSON.stringify(payload)
    .replace(/</g, "\\u003c")
    .replace(/>/g, "\\u003e")
    .replace(/&/g, "\\u0026")
    .replace(/\u2028/g, "\\u2028")
    .replace(/\u2029/g, "\\u2029");
}
