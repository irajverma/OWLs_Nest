import Link from "next/link";
import {
  AlertTriangle,
  ArrowLeft,
  Barcode,
  CheckCircle2,
  GitCompare,
  Globe2,
  PackageCheck,
  Scale,
  ShieldAlert,
} from "lucide-react";
import { ProductImage } from "@/components/product/ProductImage";
import { Badge } from "@/components/ui/badge";
import { buttonVariants } from "@/components/ui/button";
import { Card, CardContent, CardHeader } from "@/components/ui/card";
import {
  formatAllergensSummary,
  formatBasisLabel,
  formatDisplayDecimal,
  formatNutritionRow,
  type FormattedDataQualitySummary,
  type FormattedNutritionRow,
  type FormattedProvenanceSummary,
} from "@/lib/formatters";
import { formatTagLabel } from "@/lib/product-view";
import type { NutritionBasis, ProductResponse } from "@/lib/types";

interface ProductIdentityCardProps {
  product: ProductResponse;
  dataQuality: FormattedDataQualitySummary;
  provenance: FormattedProvenanceSummary;
}

const SNAPSHOT_NUTRIENTS: readonly { key: string; label: string }[] = [
  { key: "energy_kcal", label: "Energy" },
  { key: "sugars", label: "Sugars" },
  { key: "saturated_fat", label: "Sat. fat" },
  { key: "salt", label: "Salt" },
];

function getSnapshotBasis(product: ProductResponse): NutritionBasis | null {
  const scoringBasis = product.scoring?.basis;
  if (
    scoringBasis &&
    product.nutrition.facts.some((f) => f.basis === scoringBasis)
  ) {
    return scoringBasis;
  }
  for (const basis of ["100g", "100ml", "serving"] as const) {
    if (product.nutrition.facts.some((f) => f.basis === basis)) {
      return basis;
    }
  }
  return null;
}

function renderSnapshotMetric(row: FormattedNutritionRow | undefined) {
  if (!row) {
    return { text: "Unknown", tone: "muted" as const };
  }
  if (row.isAvailable && row.value !== null) {
    const clean = formatDisplayDecimal(row.value) ?? row.value;
    return {
      text: `${clean}${row.unit ? ` ${row.unit}` : ""}`,
      tone: "normal" as const,
      isZero: row.isZero,
    };
  }
  if (row.isConflicting) {
    return { text: "Conflicting", tone: "warning" as const };
  }
  if (row.isInvalid) {
    return { text: "Rejected", tone: "danger" as const };
  }
  return {
    text: row.unavailableLabel ?? "Unknown",
    tone: "muted" as const,
  };
}

export function ProductIdentityCard({
  product,
  dataQuality,
  provenance,
}: ProductIdentityCardProps) {
  const { identity } = product;
  const displayName = identity.name?.trim() || "Unnamed food product";
  const hasReportedName = Boolean(identity.name?.trim());
  const displayBrand = identity.brand?.trim() || "Brand not reported";

  const servingDisplay =
    identity.serving_size_text?.trim() ||
    (identity.serving_quantity !== null
      ? `${formatDisplayDecimal(identity.serving_quantity) ?? identity.serving_quantity}${
          identity.serving_quantity_unit ? ` ${identity.serving_quantity_unit}` : ""
        }`
      : null);

  const snapshotBasis = getSnapshotBasis(product);
  const snapshotMap = new Map<string, FormattedNutritionRow>();
  if (snapshotBasis) {
    for (const fact of product.nutrition.facts) {
      if (fact.basis === snapshotBasis) {
        snapshotMap.set(fact.nutrient_key, formatNutritionRow(fact));
      }
    }
  }

  const allergenSummary = formatAllergensSummary(product.allergens);
  const containsNames = allergenSummary.contains.map((a) => a.allergenName);
  const mayContainNames = allergenSummary.mayContain.map((a) => a.allergenName);
  const conflictOrInvalidCount = product.nutrition.facts.filter(
    (f) => f.data_state === "conflicting" || f.data_state === "invalid"
  ).length;

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2">
          <Link
            href="/"
            className={buttonVariants({ variant: "outline", size: "sm" })}
          >
            <ArrowLeft className="size-3.5" aria-hidden="true" />
            Home
          </Link>
          <Link
            href={`/compare?a=${encodeURIComponent(product.barcode)}`}
            className={buttonVariants({ variant: "secondary", size: "sm" })}
          >
            <GitCompare className="size-3.5" aria-hidden="true" />
            Compare
          </Link>
          <nav
            aria-label="Report sections"
            className="hidden items-center gap-1 pl-1 text-xs text-muted-foreground md:flex"
          >
            <a
              href="#nutrition"
              className="rounded-full px-2.5 py-1 transition-colors hover:bg-card hover:text-foreground"
            >
              Nutrition
            </a>
            <a
              href="#ingredients"
              className="rounded-full px-2.5 py-1 transition-colors hover:bg-card hover:text-foreground"
            >
              Ingredients
            </a>
            <a
              href="#allergens"
              className="rounded-full px-2.5 py-1 transition-colors hover:bg-card hover:text-foreground"
            >
              Allergens
            </a>
            <a
              href="#provenance"
              className="rounded-full px-2.5 py-1 transition-colors hover:bg-card hover:text-foreground"
            >
              Provenance
            </a>
          </nav>
        </div>

        <div className="flex flex-wrap items-center gap-1.5">
          {product.barcode_format && (
            <Badge variant="outline" className="font-mono">
              {product.barcode_format}
            </Badge>
          )}
          <Badge variant={provenance.freshnessWarning ? "warning" : "success"}>
            {provenance.freshnessWarning ? "Stale cache snapshot" : "Cached / Live record"}
          </Badge>
        </div>
      </div>

      {provenance.freshnessWarning && provenance.staleMessage && (
        <div
          role="status"
          className="flex items-start gap-2.5 rounded-2xl border border-warning-border bg-warning-bg px-4 py-3 text-sm text-warning-fg"
        >
          <AlertTriangle className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
          <div>
            <p className="font-semibold text-foreground">Freshness notice</p>
            <p className="text-xs leading-relaxed text-foreground/85">
              {provenance.staleMessage}
            </p>
          </div>
        </div>
      )}

      {dataQuality.errors.length > 0 && (
        <div
          role="status"
          className="flex items-start gap-2.5 rounded-2xl border border-danger-border bg-danger-bg px-4 py-3 text-sm text-danger-fg"
        >
          <AlertTriangle className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
          <div>
            <p className="font-semibold">Source quality alerts reported</p>
            <p className="text-xs opacity-90">
              Review the Data Quality &amp; Provenance section below for{" "}
              {dataQuality.errors.length} upstream quality error
              {dataQuality.errors.length === 1 ? "" : "s"}.
            </p>
          </div>
        </div>
      )}

      <div className="grid gap-5 lg:grid-cols-[1.45fr_0.75fr] lg:items-stretch">
        <Card className="min-w-0">
          <CardHeader className="pb-4">
            <div className="flex flex-col gap-5 sm:flex-row sm:items-start">
              <div className="mx-auto shrink-0 rounded-2xl border border-border bg-surface-subtle p-2.5 sm:mx-0">
                <ProductImage
                  key={`${identity.image_url ?? ""}|${identity.image_thumb_url ?? ""}`}
                  imageUrl={identity.image_url}
                  thumbUrl={identity.image_thumb_url}
                  alt={displayName}
                  priority
                  className="border-0 bg-card shadow-none"
                />
              </div>

              <div className="flex min-w-0 flex-1 flex-col gap-3">
                <div className="space-y-1">
                  <p className="text-xs font-bold tracking-wider text-primary uppercase wrap-anywhere">
                    {displayBrand}
                  </p>
                  <h1 className="text-2xl font-extrabold tracking-tight text-foreground sm:text-3xl wrap-anywhere">
                    {displayName}
                  </h1>
                  {!hasReportedName && (
                    <p className="text-xs text-muted-foreground">
                      Product title was not reported in the Open Food Facts record.
                    </p>
                  )}
                  {identity.generic_name?.trim() && (
                    <p className="text-sm text-muted-foreground wrap-anywhere">
                      {identity.generic_name.trim()}
                    </p>
                  )}
                </div>

                <div className="flex flex-wrap items-center gap-x-5 gap-y-1.5 text-xs sm:text-sm">
                  <div className="inline-flex items-center gap-1.5">
                    <Barcode className="size-4 text-muted-foreground" aria-hidden="true" />
                    <span className="text-muted-foreground">Barcode:</span>
                    <span className="font-mono font-semibold text-foreground tabular-nums">
                      {product.barcode}
                    </span>
                  </div>
                  <div className="inline-flex items-center gap-1.5">
                    <span className="text-muted-foreground">GTIN-14:</span>
                    <span className="font-mono text-xs text-foreground tabular-nums">
                      {product.gtin14}
                    </span>
                  </div>
                </div>

                {snapshotBasis && (
                  <div className="pt-1">
                    <p className="mb-1.5 text-[11px] font-bold tracking-wide text-muted-foreground uppercase">
                      Quick snapshot ({formatBasisLabel(snapshotBasis)})
                    </p>
                    <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
                      {SNAPSHOT_NUTRIENTS.map((item) => {
                        const metric = renderSnapshotMetric(
                          snapshotMap.get(item.key)
                        );
                        return (
                          <div
                            key={item.key}
                            className="min-w-0 rounded-xl border border-border bg-surface-subtle/85 px-3 py-2"
                          >
                            <span className="block text-[11px] text-muted-foreground">
                              {item.label}
                            </span>
                            <span
                              className={`mt-0.5 block font-mono text-xs font-bold tabular-nums wrap-anywhere sm:text-sm ${
                                metric.tone === "danger"
                                  ? "text-danger-fg"
                                  : metric.tone === "warning"
                                    ? "text-warning-fg"
                                    : metric.tone === "muted"
                                      ? "font-sans font-normal italic text-muted-foreground"
                                      : "text-foreground"
                              }`}
                            >
                              {metric.text}
                            </span>
                          </div>
                        );
                      })}
                    </div>
                  </div>
                )}
              </div>
            </div>
          </CardHeader>

          <CardContent className="border-t border-border/80 pt-4">
            <dl className="grid grid-cols-2 gap-4 lg:grid-cols-4">
              <div className="min-w-0 space-y-1">
                <dt className="flex items-center gap-1.5 text-xs font-medium text-muted-foreground">
                  <PackageCheck className="size-3.5" aria-hidden="true" />
                  Net quantity
                </dt>
                <dd className="text-sm font-semibold text-foreground wrap-anywhere">
                  {identity.quantity_text?.trim() || (
                    <span className="font-normal text-muted-foreground">Not reported</span>
                  )}
                </dd>
              </div>

              <div className="min-w-0 space-y-1">
                <dt className="flex items-center gap-1.5 text-xs font-medium text-muted-foreground">
                  <Scale className="size-3.5" aria-hidden="true" />
                  Serving size
                </dt>
                <dd className="text-sm font-semibold text-foreground wrap-anywhere">
                  {servingDisplay || (
                    <span className="font-normal text-muted-foreground">Not reported</span>
                  )}
                </dd>
              </div>

              <div className="min-w-0 space-y-1">
                <dt className="flex items-center gap-1.5 text-xs font-medium text-muted-foreground">
                  <Globe2 className="size-3.5" aria-hidden="true" />
                  Primary language
                </dt>
                <dd className="text-sm font-semibold text-foreground">
                  {identity.primary_lang?.trim() ? (
                    <span className="font-mono uppercase">{identity.primary_lang.trim()}</span>
                  ) : (
                    <span className="font-normal text-muted-foreground">Not specified</span>
                  )}
                </dd>
              </div>

              <div className="min-w-0 space-y-1">
                <dt className="text-xs font-medium text-muted-foreground">
                  Countries / Regions
                </dt>
                <dd className="flex flex-wrap gap-1.5">
                  {identity.countries_tags.length > 0 ? (
                    identity.countries_tags.slice(0, 4).map((tag) => (
                      <Badge key={tag} variant="outline" title={tag}>
                        {formatTagLabel(tag)}
                      </Badge>
                    ))
                  ) : (
                    <span className="text-sm text-muted-foreground">Not specified</span>
                  )}
                  {identity.countries_tags.length > 4 && (
                    <Badge variant="secondary">
                      +{identity.countries_tags.length - 4} more
                    </Badge>
                  )}
                </dd>
              </div>
            </dl>

            {identity.languages_tags.length > 0 && (
              <div className="mt-4 flex flex-wrap items-center gap-1.5 border-t border-border/80 pt-3">
                <span className="text-xs font-medium text-muted-foreground">
                  Label languages:
                </span>
                {identity.languages_tags.map((tag) => (
                  <Badge key={tag} variant="secondary" title={tag}>
                    {formatTagLabel(tag)}
                  </Badge>
                ))}
              </div>
            )}
          </CardContent>
        </Card>

        {/* Factual Key Facts Summary Panel */}
        <Card className="flex min-w-0 flex-col justify-between border-primary/20 bg-accent/55">
          <CardHeader className="pb-3">
            <p className="text-xs font-bold tracking-wider text-primary uppercase">
              Label Verification Summary
            </p>
            <h2 className="text-lg font-extrabold tracking-tight text-foreground">
              Key Facts at a Glance
            </h2>
          </CardHeader>
          <CardContent className="flex flex-1 flex-col justify-between gap-4">
            <ul className="space-y-2.5 text-xs leading-relaxed text-foreground">
              <li className="flex items-start gap-2">
                <CheckCircle2
                  className="mt-0.5 size-4 shrink-0 text-primary"
                  aria-hidden="true"
                />
                <span className="wrap-anywhere">
                  <strong>Source:</strong> {formatTagLabel(provenance.sourceName)} (
                  {provenance.sourceApiVersion})
                </span>
              </li>

              <li className="flex items-start gap-2">
                <ShieldAlert
                  className={`mt-0.5 size-4 shrink-0 ${
                    containsNames.length > 0
                      ? "text-danger-fg"
                      : "text-warning-fg"
                  }`}
                  aria-hidden="true"
                />
                <span className="wrap-anywhere">
                  <strong>Allergens:</strong>{" "}
                  {containsNames.length > 0
                    ? `Contains ${containsNames.join(", ")}`
                    : allergenSummary.hasAnyUnknown || allergenSummary.hasUnknownFallback
                      ? "Unknown / unconfirmed — do not assume allergen-free"
                      : "None explicitly listed in Contains"}
                </span>
              </li>

              {mayContainNames.length > 0 && (
                <li className="flex items-start gap-2">
                  <AlertTriangle
                    className="mt-0.5 size-4 shrink-0 text-warning-fg"
                    aria-hidden="true"
                  />
                  <span className="wrap-anywhere">
                    <strong>Traces:</strong> May contain {mayContainNames.join(", ")}
                  </span>
                </li>
              )}

              {conflictOrInvalidCount > 0 && (
                <li className="flex items-start gap-2">
                  <AlertTriangle
                    className="mt-0.5 size-4 shrink-0 text-warning-fg"
                    aria-hidden="true"
                  />
                  <span>
                    <strong>Nutrition notices:</strong> {conflictOrInvalidCount}{" "}
                    nutrient reading{conflictOrInvalidCount === 1 ? "" : "s"} withheld
                    for conflict or invalid unit bounds
                  </span>
                </li>
              )}

              {dataQuality.sourceCompletenessPercentLabel && (
                <li className="flex items-start gap-2">
                  <Scale
                    className="mt-0.5 size-4 shrink-0 text-primary"
                    aria-hidden="true"
                  />
                  <span>
                    <strong>OFF listing completeness:</strong>{" "}
                    <span className="font-mono font-semibold">
                      {dataQuality.sourceCompletenessPercentLabel}
                    </span>
                  </span>
                </li>
              )}
            </ul>

            <div className="space-y-2 pt-2">
              <Link
                href={`/compare?a=${encodeURIComponent(product.barcode)}`}
                className={buttonVariants({
                  variant: "default",
                  size: "lg",
                  className: "w-full rounded-full",
                })}
              >
                <GitCompare className="size-4" aria-hidden="true" />
                Compare with another product
              </Link>
              <a
                href="#nutrition"
                className={buttonVariants({
                  variant: "outline",
                  size: "default",
                  className: "w-full rounded-full bg-card",
                })}
              >
                Jump to full nutrition table
              </a>
            </div>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
