import Link from "next/link";
import {
  AlertTriangle,
  ArrowDownRight,
  CheckCircle2,
  Database,
  GitCompare,
  HelpCircle,
  Info,
  ListChecks,
  ShieldAlert,
} from "lucide-react";
import { NutritionScoreGauge } from "@/components/product/NutritionScoreGauge";
import { Badge } from "@/components/ui/badge";
import { buttonVariants } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import {
  formatScoringSummary,
  type FormattedDataQualitySummary,
  type FormattedProvenanceSummary,
} from "@/lib/formatters";
import {
  buildGaugeDisplayModel,
  buildNutritionHighlights,
  buildSafetyVerificationIndicators,
  buildScoreInterpretation,
  formatCacheStatusLabel,
  formatIsoTimestamp,
  formatTagLabel,
  type NutritionHighlightTile,
} from "@/lib/product-view";
import type { ProductResponse } from "@/lib/types";

interface LabelVerificationSummaryProps {
  product: ProductResponse;
  dataQuality: FormattedDataQualitySummary;
  provenance: FormattedProvenanceSummary;
}

const WARNING_LABELS: Readonly<Record<string, string>> = {
  sodium_derived_from_salt: "Sodium derived from reported salt (salt ÷ 2.5).",
  energy_kj_derived_from_kcal: "Energy (kJ) derived from reported kcal (kcal × 4.184).",
  protein_capped_high_negative_points:
    "Protein positive points capped because negative points (N) ≥ 11.",
  total_sugars_unavailable_for_added_sugars_crosscheck:
    "Total sugars were unavailable to cross-check added sugars upper bound.",
};

function HighlightCard({ tile }: { tile: NutritionHighlightTile }) {
  const containerClass =
    tile.tone === "danger"
      ? "border-danger-border/80 bg-danger-bg/40"
      : tile.tone === "warning"
        ? "border-warning-border/80 bg-warning-bg/40"
        : "border-border bg-card";

  const valueClass =
    tile.tone === "danger"
      ? "text-danger-fg font-sans"
      : tile.tone === "warning"
        ? "text-warning-fg font-sans"
        : tile.tone === "muted"
          ? "text-muted-foreground font-sans font-medium italic"
          : "text-foreground font-mono";

  return (
    <div
      className={`flex min-w-0 flex-col justify-between gap-1.5 rounded-2xl border px-3.5 py-3 ${containerClass}`}
    >
      <span className="text-xs font-semibold text-muted-foreground wrap-anywhere">
        {tile.label}
      </span>

      <div className="space-y-0.5">
        <div className="flex flex-wrap items-center gap-1.5">
          <p className={`text-base font-bold tabular-nums wrap-anywhere sm:text-lg ${valueClass}`}>
            {tile.valueText}
          </p>
          {tile.tone === "zero" && (
            <Badge variant="outline" className="px-2 py-0 text-[10px]">
              Declared 0
            </Badge>
          )}
        </div>
        {tile.secondaryText && (
          <p className="font-mono text-[11px] text-muted-foreground tabular-nums wrap-anywhere">
            {tile.secondaryText}
          </p>
        )}
        {!tile.secondaryText && tile.originLabel && tile.tone !== "zero" && (
          <p className="text-[11px] text-muted-foreground wrap-anywhere">
            {tile.originLabel}
          </p>
        )}
      </div>
    </div>
  );
}

export function LabelVerificationSummary({
  product,
  dataQuality,
  provenance,
}: LabelVerificationSummaryProps) {
  const scoringSummary = formatScoringSummary(product.scoring);
  const gaugeModel = buildGaugeDisplayModel(scoringSummary);
  const interpretation = buildScoreInterpretation(scoringSummary);
  const highlights = buildNutritionHighlights(product.nutrition, product.scoring);
  const safety = buildSafetyVerificationIndicators(product);

  const hasPointsBreakdown =
    scoringSummary.negativePoints !== null ||
    scoringSummary.positivePointsMin !== null ||
    scoringSummary.positivePointsMax !== null;

  const positivePointsText =
    scoringSummary.positivePointsMin !== null &&
    scoringSummary.positivePointsMax !== null
      ? scoringSummary.positivePointsMin === scoringSummary.positivePointsMax
        ? `${scoringSummary.positivePointsMin}`
        : `${scoringSummary.positivePointsMin}–${scoringSummary.positivePointsMax}`
      : "N/A";

  const conflictOrInvalidNutritionCount = product.nutrition.facts.filter(
    (f) => f.data_state === "conflicting" || f.data_state === "invalid"
  ).length;

  const computedTimestamp = formatIsoTimestamp(scoringSummary.computedAt);

  return (
    <section
      id="verification-summary"
      aria-labelledby="verification-summary-heading"
      className="scroll-mt-20"
    >
      <Card className="min-w-0 overflow-hidden border-primary/20 shadow-[0_10px_30px_-14px_rgba(20,86,74,0.14)]">
        <CardHeader className="flex flex-col gap-3 border-b border-border/80 bg-surface-subtle/50 pb-4 sm:flex-row sm:items-center sm:justify-between">
          <div className="min-w-0 space-y-1">
            <p className="text-[11px] font-bold tracking-wider text-primary uppercase">
              Label Verification Summary
            </p>
            <CardTitle
              id="verification-summary-heading"
              className="text-xl font-extrabold tracking-tight sm:text-2xl"
            >
              Nutrition &amp; Safety Snapshot
            </CardTitle>
            <CardDescription className="text-xs sm:text-sm wrap-anywhere">
              Quality-gated score overview, key macronutrients, and verified label safety signals.
            </CardDescription>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {scoringSummary.profileLabel && (
              <Badge variant="secondary" className="text-xs">
                {scoringSummary.profileLabel}
              </Badge>
            )}
            <Link
              href="/about/scoring"
              className="inline-flex shrink-0 items-center gap-1.5 text-xs font-semibold text-primary underline underline-offset-4 hover:opacity-80"
            >
              <HelpCircle className="size-3.5" aria-hidden="true" />
              Scoring methodology
            </Link>
          </div>
        </CardHeader>

        <CardContent className="space-y-6 pt-6">
          <div className="grid min-w-0 gap-6 lg:grid-cols-[minmax(290px,0.92fr)_1.28fr] lg:items-start">
            {/* Left Zone: Semicircular Gauge + Real Score Interpretation */}
            <div className="flex min-w-0 flex-col gap-4 rounded-2xl border border-border bg-surface-subtle/55 p-4 sm:p-5">
              <div className="flex items-center justify-between gap-2 text-xs">
                <span className="font-semibold text-foreground">
                  Nutrition Score Scale
                </span>
                <span className="font-mono text-[11px] text-muted-foreground">
                  {scoringSummary.engineLabel ?? "E (0) → A (100)"}
                </span>
              </div>

              <NutritionScoreGauge model={gaugeModel} />

              <div
                className={`space-y-2 rounded-xl border p-3.5 ${
                  scoringSummary.status === "withheld"
                    ? "border-warning-border bg-warning-bg/70"
                    : "border-border bg-card"
                }`}
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <p className="text-sm font-bold text-foreground wrap-anywhere">
                    {interpretation.headline}
                  </p>
                  {interpretation.withholdingCode && (
                    <Badge variant="outline" className="font-mono text-[10px]">
                      {interpretation.withholdingCode}
                    </Badge>
                  )}
                </div>
                <p className="text-xs leading-relaxed text-muted-foreground wrap-anywhere">
                  {interpretation.body}
                </p>

                {scoringSummary.missingInputLabels.length > 0 && (
                  <div className="flex flex-wrap items-center gap-1.5 pt-1">
                    <span className="text-[11px] font-medium text-muted-foreground">
                      Incomplete inputs:
                    </span>
                    {scoringSummary.missingInputLabels.map((label, idx) => (
                      <Badge
                        key={`${scoringSummary.missingInputs[idx]}-${idx}`}
                        variant="outline"
                        className="text-[11px]"
                      >
                        {label}
                      </Badge>
                    ))}
                  </div>
                )}
              </div>

              {hasPointsBreakdown && (
                <dl className="grid grid-cols-3 gap-2 rounded-xl border border-border bg-card p-3 text-center">
                  <div className="min-w-0">
                    <dt className="text-[11px] text-muted-foreground">Negative (N)</dt>
                    <dd className="mt-0.5 font-mono text-sm font-bold text-foreground tabular-nums">
                      {scoringSummary.negativePoints ?? "N/A"}
                    </dd>
                  </div>
                  <div className="min-w-0 border-x border-border/80 px-1">
                    <dt className="text-[11px] text-muted-foreground">Positive (P)</dt>
                    <dd className="mt-0.5 font-mono text-sm font-bold text-foreground tabular-nums">
                      {positivePointsText}
                    </dd>
                  </div>
                  <div className="min-w-0">
                    <dt className="text-[11px] text-muted-foreground">Protein cap</dt>
                    <dd className="mt-0.5 text-xs font-semibold text-foreground">
                      {scoringSummary.proteinCapped ? "Active (N ≥ 11)" : "Inactive"}
                    </dd>
                  </div>
                </dl>
              )}

              {scoringSummary.warnings.length > 0 && (
                <div className="space-y-1 rounded-xl border border-border bg-card px-3.5 py-2.5 text-[11px]">
                  <p className="font-semibold text-muted-foreground">Evaluation notes</p>
                  <ul className="list-inside list-disc space-y-0.5 text-foreground/90">
                    {scoringSummary.warnings.map((w) => (
                      <li key={w}>{WARNING_LABELS[w] ?? w.replace(/_/g, " ")}</li>
                    ))}
                  </ul>
                </div>
              )}
            </div>

            {/* Right Zone: Nutrition Highlights Grid + Allergen & Ingredient Indicators */}
            <div className="flex min-w-0 flex-col gap-5">
              <div className="space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <h3 className="text-sm font-bold tracking-wide text-foreground uppercase">
                      Nutrition Highlights
                    </h3>
                    {highlights.basisLabel && (
                      <Badge variant="secondary" className="text-[11px]">
                        {highlights.basisLabel}
                      </Badge>
                    )}
                  </div>
                  <a
                    href="#nutrition"
                    className="inline-flex items-center gap-1 text-xs font-semibold text-primary underline underline-offset-4 hover:opacity-80"
                  >
                    Full nutrition table
                    <ArrowDownRight className="size-3.5" aria-hidden="true" />
                  </a>
                </div>

                <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-3 sm:gap-3">
                  {highlights.tiles.map((tile) => (
                    <HighlightCard key={tile.key} tile={tile} />
                  ))}
                </div>

                {conflictOrInvalidNutritionCount > 0 && (
                  <div
                    role="status"
                    className="flex items-start gap-2 rounded-xl border border-warning-border bg-warning-bg/70 px-3.5 py-2.5 text-xs text-warning-fg"
                  >
                    <AlertTriangle className="mt-0.5 size-3.5 shrink-0" aria-hidden="true" />
                    <span className="text-foreground/90 wrap-anywhere">
                      {conflictOrInvalidNutritionCount} nutrition reading
                      {conflictOrInvalidNutritionCount === 1 ? "" : "s"} withheld or
                      rejected across reported bases for conflict or invalid unit bounds.
                    </span>
                  </div>
                )}
              </div>

              {/* Ingredients & Allergens Safety Indicators */}
              <div className="grid min-w-0 gap-3 sm:grid-cols-2">
                <div className="flex min-w-0 flex-col justify-between gap-3 rounded-2xl border border-border bg-surface-subtle/45 p-4">
                  <div className="space-y-2.5">
                    <div className="flex items-center justify-between gap-2">
                      <span className="inline-flex items-center gap-1.5 text-xs font-bold tracking-wide text-foreground uppercase">
                        <ShieldAlert
                          className={`size-4 shrink-0 ${
                            safety.containsNames.length > 0
                              ? "text-danger-fg"
                              : safety.tracesState === "declared_free_from"
                                ? "text-success-fg"
                                : "text-warning-fg"
                          }`}
                          aria-hidden="true"
                        />
                        Allergens &amp; Traces
                      </span>
                      {safety.allergenConflictCount > 0 && (
                        <Badge variant="warning" className="text-[10px]">
                          Conflict
                        </Badge>
                      )}
                    </div>

                    <div className="space-y-2 text-xs">
                      <div>
                        <span className="block text-[11px] font-medium text-muted-foreground">
                          Declared Contains
                        </span>
                        {safety.containsNames.length > 0 ? (
                          <div className="mt-1 flex flex-wrap gap-1.5">
                            {safety.containsNames.map((name) => (
                              <Badge key={name} variant="destructive">
                                Contains {name}
                              </Badge>
                            ))}
                          </div>
                        ) : (
                          <p className="mt-0.5 font-medium text-foreground">
                            None explicitly declared in Contains
                          </p>
                        )}
                      </div>

                      <div
                        className={`rounded-xl border px-2.5 py-2 ${
                          safety.tracesState === "declared_free_from"
                            ? "border-success-border bg-success-bg/60 text-success-fg"
                            : "border-warning-border bg-warning-bg/65 text-warning-fg"
                        }`}
                      >
                        <span className="block text-[10px] font-bold tracking-wide uppercase">
                          {safety.tracesState === "confirmed_traces"
                            ? "Confirmed / Inferred Traces"
                            : safety.tracesState === "declared_free_from"
                              ? "Trace Status"
                              : "Unknown Trace Coverage"}
                        </span>
                        <p className="mt-0.5 font-medium text-foreground wrap-anywhere">
                          {safety.tracesHeadline}
                        </p>
                        {safety.hasUnknownAllergens &&
                          safety.tracesState === "confirmed_traces" && (
                            <p className="mt-1 text-[11px] text-warning-fg wrap-anywhere">
                              Other allergen/trace statuses remain unconfirmed — verify label.
                            </p>
                          )}
                      </div>
                    </div>
                  </div>

                  <a
                    href="#allergens"
                    className="inline-flex items-center gap-1 text-xs font-semibold text-primary underline underline-offset-4 hover:opacity-80"
                  >
                    Review full allergen disclosures
                    <ArrowDownRight className="size-3.5" aria-hidden="true" />
                  </a>
                </div>

                <div className="flex min-w-0 flex-col justify-between gap-3 rounded-2xl border border-border bg-surface-subtle/45 p-4">
                  <div className="space-y-2.5">
                    <div className="flex items-center justify-between gap-2">
                      <span className="inline-flex items-center gap-1.5 text-xs font-bold tracking-wide text-foreground uppercase">
                        <ListChecks className="size-4 shrink-0 text-primary" aria-hidden="true" />
                        Ingredient Status
                      </span>
                      <Badge
                        variant={
                          safety.ingredientStatus === "clean_tree"
                            ? "success"
                            : safety.ingredientStatus === "warnings"
                              ? "warning"
                              : "outline"
                        }
                        className="text-[10px]"
                      >
                        {safety.ingredientStatus === "clean_tree"
                          ? "Parsed"
                          : safety.ingredientStatus === "warnings"
                            ? "Alerts"
                            : safety.ingredientStatus === "raw_only"
                              ? "Raw text"
                              : "Missing"}
                      </Badge>
                    </div>

                    <div className="space-y-1 text-xs">
                      <p className="font-semibold text-foreground wrap-anywhere">
                        {safety.ingredientHeadline}
                      </p>
                      {safety.ingredientDetail && (
                        <p className="leading-relaxed text-muted-foreground wrap-anywhere">
                          {safety.ingredientDetail}
                        </p>
                      )}
                    </div>
                  </div>

                  <a
                    href="#ingredients"
                    className="inline-flex items-center gap-1 text-xs font-semibold text-primary underline underline-offset-4 hover:opacity-80"
                  >
                    Inspect ingredients &amp; raw label
                    <ArrowDownRight className="size-3.5" aria-hidden="true" />
                  </a>
                </div>
              </div>
            </div>
          </div>

          {/* Secondary Data Provenance Strip & Primary Actions */}
          <div className="flex flex-col gap-4 border-t border-border/80 pt-4 sm:flex-row sm:items-center sm:justify-between">
            <div className="flex min-w-0 flex-wrap items-center gap-x-4 gap-y-1.5 text-xs text-muted-foreground">
              <span className="inline-flex items-center gap-1.5 font-medium text-foreground/85">
                <Database className="size-3.5 text-primary" aria-hidden="true" />
                {formatTagLabel(provenance.sourceName)} ({provenance.sourceApiVersion})
              </span>
              <span className="inline-flex items-center gap-1">
                {provenance.freshnessWarning ? (
                  <AlertTriangle className="size-3.5 text-warning-fg" aria-hidden="true" />
                ) : (
                  <CheckCircle2 className="size-3.5 text-primary" aria-hidden="true" />
                )}
                {formatCacheStatusLabel(provenance.cacheStatus)}
              </span>
              {dataQuality.sourceCompletenessPercentLabel && (
                <span>
                  Completeness:{" "}
                  <span className="font-mono font-semibold text-foreground">
                    {dataQuality.sourceCompletenessPercentLabel}
                  </span>
                </span>
              )}
              {computedTimestamp && (
                <span>
                  Scored: <span className="font-mono">{computedTimestamp}</span>
                </span>
              )}
              <span className="inline-flex items-center gap-1 wrap-anywhere">
                <Info className="size-3.5 shrink-0" aria-hidden="true" />
                Community-sourced record — verify physical label
              </span>
              <a
                href="#provenance"
                className="font-semibold text-primary underline underline-offset-4 hover:opacity-80"
              >
                Full provenance
              </a>
            </div>

            <div className="flex shrink-0 flex-wrap items-center gap-2">
              <Link
                href={`/compare?a=${encodeURIComponent(product.barcode)}`}
                className={buttonVariants({
                  variant: "default",
                  size: "sm",
                  className: "rounded-full",
                })}
              >
                <GitCompare className="size-3.5" aria-hidden="true" />
                Compare product
              </Link>
            </div>
          </div>

          {scoringSummary.disclaimer && (
            <p className="text-[11px] leading-relaxed text-muted-foreground">
              {scoringSummary.disclaimer}
            </p>
          )}
        </CardContent>
      </Card>
    </section>
  );
}
