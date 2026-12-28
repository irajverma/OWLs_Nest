import Link from "next/link";
import {
  AlertTriangle,
  ArrowDownRight,
  GitCompare,
  HelpCircle,
  Info,
} from "lucide-react";
import { ConsumerWarningsList } from "@/components/product/ConsumerWarningsList";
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
import { DisclosureSection } from "@/components/ui/disclosure";
import {
  formatScoringSummary,
  type FormattedDataQualitySummary,
  type FormattedProvenanceSummary,
} from "@/lib/formatters";
import {
  buildGaugeDisplayModel,
  buildNutritionHighlights,
  buildScoreInterpretation,
  type NutritionHighlightTile,
} from "@/lib/product-view";
import type { ProductResponse } from "@/lib/types";
import { buildConsumerWarnings } from "@/lib/warnings";

interface LabelVerificationSummaryProps {
  product: ProductResponse;
  dataQuality: FormattedDataQualitySummary;
  provenance: FormattedProvenanceSummary;
}

const WARNING_LABELS: Readonly<Record<string, string>> = {
  sodium_derived_from_salt: "Sodium calculated from reported salt (salt ÷ 2.5).",
  energy_kj_derived_from_kcal: "Energy (kJ) calculated from calories (kcal × 4.184).",
  protein_capped_high_negative_points:
    "Protein points capped because negative points (N) reached the limit (N ≥ 11).",
  total_sugars_unavailable_for_added_sugars_crosscheck:
    "Total sugars were unavailable to verify added sugars.",
  added_sugars_bounded_by_total_sugars:
    "Added sugars were not listed separately, so total sugars bounded the range.",
  plain_water_reference_profile:
    "Plain drinking water receives OWL's clean-hydration 8.0 / 10 baseline.",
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
          <p
            className={`text-base font-bold tabular-nums wrap-anywhere sm:text-lg ${valueClass}`}
          >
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
  const consumerWarnings = buildConsumerWarnings(product);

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
              Nutrition &amp; Safety Snapshot
            </p>
            <CardTitle
              id="verification-summary-heading"
              className="text-xl font-extrabold tracking-tight sm:text-2xl"
            >
              Score, Warnings &amp; Key Nutrients
            </CardTitle>
            <CardDescription className="text-xs sm:text-sm wrap-anywhere">
              Simple 0–10 rating, evidence-based warnings, and key label facts.
            </CardDescription>
          </div>

          <div className="flex flex-wrap items-center gap-2">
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
            <Link
              href="/about/scoring"
              className="inline-flex shrink-0 items-center gap-1.5 text-xs font-semibold text-primary underline underline-offset-4 hover:opacity-80"
            >
              <HelpCircle className="size-3.5" aria-hidden="true" />
              How scoring works
            </Link>
          </div>
        </CardHeader>

        <CardContent className="space-y-6 pt-6">
          <div className="grid min-w-0 gap-6 lg:grid-cols-[minmax(280px,0.9fr)_1.3fr] lg:items-start">
            {/* Left Zone: Simple 0-10 Gauge + Everyday Interpretation */}
            <div className="flex min-w-0 flex-col gap-4 rounded-2xl border border-border bg-surface-subtle/55 p-4 sm:p-5">
              <div className="flex items-center justify-between gap-2 text-xs">
                <span className="font-semibold text-foreground">
                  OWL Nutrition Score
                </span>
                <span className="font-mono text-[11px] text-muted-foreground">
                  0–10 scale
                </span>
              </div>

              <NutritionScoreGauge model={gaugeModel} />

              <div
                className={`space-y-1.5 rounded-xl border p-3.5 ${
                  scoringSummary.status === "withheld" ||
                  scoringSummary.status === "unavailable"
                    ? "border-border bg-card"
                    : "border-border bg-card"
                }`}
              >
                <p className="text-sm font-bold text-foreground wrap-anywhere">
                  {interpretation.headline}
                </p>
                <p className="text-xs leading-relaxed text-muted-foreground wrap-anywhere">
                  {interpretation.body}
                </p>
              </div>

              <p className="flex items-start gap-2 rounded-xl border border-border/80 bg-card/70 px-3 py-2.5 text-[11px] leading-relaxed text-muted-foreground">
                <Info className="mt-0.5 size-3.5 shrink-0 text-primary" aria-hidden="true" />
                <span>
                  Provisional OWL rating for general food guidance only — not medical
                  advice or an official front-of-pack label.
                </span>
              </p>

              {(hasPointsBreakdown ||
                interpretation.withholdingCode ||
                scoringSummary.warnings.length > 0) && (
                <DisclosureSection
                  title="View technical scoring details"
                  subtitle="Internal points, engine version, and eligibility notes"
                  defaultOpen={false}
                >
                  <div className="space-y-3 text-xs">
                    {scoringSummary.profileLabel && (
                      <p className="text-muted-foreground">
                        Profile:{" "}
                        <span className="font-medium text-foreground">
                          {scoringSummary.profileLabel}
                        </span>
                      </p>
                    )}
                    {scoringSummary.engineLabel && (
                      <p className="text-muted-foreground">
                        Engine:{" "}
                        <span className="font-mono text-foreground">
                          {scoringSummary.engineLabel}
                        </span>
                      </p>
                    )}
                    {interpretation.withholdingCode && (
                      <p className="text-muted-foreground">
                        Withholding code:{" "}
                        <span className="font-mono text-foreground">
                          {interpretation.withholdingCode}
                        </span>
                      </p>
                    )}
                    {hasPointsBreakdown && (
                      <dl className="grid grid-cols-3 gap-2 rounded-lg border border-border bg-card p-2.5 text-center">
                        <div className="min-w-0">
                          <dt className="text-[11px] text-muted-foreground">Negative (N)</dt>
                          <dd className="font-mono font-bold text-foreground">
                            {scoringSummary.negativePoints ?? "N/A"}
                          </dd>
                        </div>
                        <div className="min-w-0 border-x border-border px-1">
                          <dt className="text-[11px] text-muted-foreground">Positive (P)</dt>
                          <dd className="font-mono font-bold text-foreground">
                            {positivePointsText}
                          </dd>
                        </div>
                        <div className="min-w-0">
                          <dt className="text-[11px] text-muted-foreground">Protein cap</dt>
                          <dd className="font-semibold text-foreground">
                            {scoringSummary.proteinCapped ? "Yes (N ≥ 11)" : "No"}
                          </dd>
                        </div>
                      </dl>
                    )}
                    {scoringSummary.warnings.length > 0 && (
                      <ul className="list-inside list-disc space-y-1 text-muted-foreground">
                        {scoringSummary.warnings.map((w) => (
                          <li key={w}>{WARNING_LABELS[w] ?? w.replace(/_/g, " ")}</li>
                        ))}
                      </ul>
                    )}
                  </div>
                </DisclosureSection>
              )}
            </div>

            {/* Right Zone: Important Consumer Warnings + Key Nutrition Highlights */}
            <div className="flex min-w-0 flex-col gap-5">
              <div className="space-y-2.5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h3 className="text-sm font-bold tracking-wide text-foreground uppercase">
                    Important Warnings &amp; Cautions
                  </h3>
                  <Badge variant="outline" className="text-[11px]">
                    {consumerWarnings.length === 0
                      ? "No alerts"
                      : `${consumerWarnings.length} item${consumerWarnings.length === 1 ? "" : "s"}`}
                  </Badge>
                </div>
                <ConsumerWarningsList warnings={consumerWarnings} />
              </div>

              <div className="space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <h3 className="text-sm font-bold tracking-wide text-foreground uppercase">
                      Key Nutrition Highlights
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
                    View full nutrition details
                    <ArrowDownRight className="size-3.5" aria-hidden="true" />
                  </a>
                </div>

                <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-3 sm:gap-3">
                  {highlights.tiles.map((tile) => (
                    <HighlightCard key={tile.key} tile={tile} />
                  ))}
                </div>

                {(dataQuality.errors.length > 0 || provenance.freshnessWarning) && (
                  <p className="flex items-center gap-1.5 text-xs text-muted-foreground">
                    <AlertTriangle className="size-3.5 text-warning-fg" aria-hidden="true" />
                    Source information may be incomplete — check the original packaging.
                  </p>
                )}
              </div>
            </div>
          </div>
        </CardContent>
      </Card>
    </section>
  );
}
