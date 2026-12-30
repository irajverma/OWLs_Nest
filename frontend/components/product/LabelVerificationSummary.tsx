import Link from "next/link";
import {
  CheckCircle2,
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
import {
  formatScoringSummary,
  PROVISIONAL_SCORING_DISCLOSURE,
  type FormattedDataQualitySummary,
  type FormattedProvenanceSummary,
} from "@/lib/formatters";
import {
  buildGaugeDisplayModel,
  buildScoreInterpretation,
} from "@/lib/product-view";
import type { ProductResponse } from "@/lib/types";
import { buildConsumerWarnings, buildPositiveHighlights } from "@/lib/warnings";

interface LabelVerificationSummaryProps {
  product: ProductResponse;
  dataQuality: FormattedDataQualitySummary;
  provenance: FormattedProvenanceSummary;
}

export function LabelVerificationSummary({
  product,
  dataQuality,
  provenance,
}: LabelVerificationSummaryProps) {
  const scoringSummary = formatScoringSummary(product.scoring);
  const gaugeModel = buildGaugeDisplayModel(scoringSummary);
  const interpretation = buildScoreInterpretation(scoringSummary);
  const positiveHighlights = buildPositiveHighlights(product);
  const consumerWarnings = buildConsumerWarnings(product);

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
              Quick Summary
            </p>
            <CardTitle
              id="verification-summary-heading"
              className="text-xl font-extrabold tracking-tight sm:text-2xl"
            >
              Nutrition Rating &amp; Key Alerts
            </CardTitle>
            <CardDescription className="text-xs sm:text-sm wrap-anywhere">
              At-a-glance verdict, what&apos;s good, what to watch out for, and key numbers.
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
              How ratings work
            </Link>
          </div>
        </CardHeader>

        <CardContent className="space-y-6 pt-6">
          <div className="grid min-w-0 gap-6 lg:grid-cols-[minmax(280px,0.88fr)_1.32fr] lg:items-stretch">
            {/* Left Zone: Simple 0-10 Gauge + Everyday Verdict */}
            <div className="flex min-w-0 flex-col justify-between gap-4 rounded-2xl border border-border bg-surface-subtle/55 p-4 sm:p-5">
              <div className="space-y-4">
                <div className="flex items-center justify-between gap-2 text-xs">
                  <span className="font-semibold text-foreground">
                    OWL Nutrition Score
                  </span>
                  <span className="font-mono text-[11px] text-muted-foreground">
                    Out of 10
                  </span>
                </div>

                <NutritionScoreGauge model={gaugeModel} />

                {scoringSummary.status !== "unavailable" && (
                  <div className="flex flex-wrap items-center justify-center gap-2 text-xs">
                    <Badge
                      variant={
                        scoringSummary.scoreabilityTier === "partial"
                          ? "warning"
                          : scoringSummary.scoreabilityTier === "reliable"
                            ? "secondary"
                            : "outline"
                      }
                    >
                      {scoringSummary.scoreabilityLabel}
                    </Badge>
                    {scoringSummary.coverageBadgeLabel && (
                      <Badge
                        variant={
                          scoringSummary.isPartialData || scoringSummary.usesProxyData
                            ? "warning"
                            : "secondary"
                        }
                      >
                        {scoringSummary.coverageBadgeLabel}
                      </Badge>
                    )}
                    {scoringSummary.rangeHeadline && (
                      <Badge variant="outline" className="font-mono tabular-nums">
                        Est. range {scoringSummary.rangeHeadline}
                      </Badge>
                    )}
                    {scoringSummary.policyCapBadgeLabel && (
                      <Badge variant="warning">
                        {scoringSummary.policyCapBadgeLabel}
                      </Badge>
                    )}
                  </div>
                )}
              </div>

              <div className="space-y-3">
                <div className="space-y-1.5 rounded-xl border border-border bg-card p-3.5">
                  <p className="text-sm font-bold text-foreground wrap-anywhere">
                    {interpretation.headline}
                  </p>
                  <p className="text-xs leading-relaxed text-muted-foreground wrap-anywhere">
                    {interpretation.body}
                  </p>
                  {scoringSummary.isAiAssisted &&
                    scoringSummary.aiEvaluationDisclosure && (
                      <p className="border-t border-border/60 pt-1.5 text-[11px] leading-relaxed text-muted-foreground wrap-anywhere">
                        {scoringSummary.aiEvaluationDisclosure}
                      </p>
                    )}
                  {Object.keys(scoringSummary.dimensionBreakdown).length > 0 && (
                    <div className="flex flex-wrap gap-1.5 pt-1.5">
                      {Object.entries(scoringSummary.dimensionBreakdown).map(([dim, status]) => {
                        const labelMap: Record<string, string> = {
                          energy: "Energy",
                          saturated_fat: "Sat. fat",
                          sugars_metric: "Sugars",
                          sodium: "Sodium",
                          fiber: "Fiber",
                          proteins: "Protein",
                        };
                        const statusMap: Record<string, string> = {
                          direct_label: "Direct",
                          derived_from_label: "Derived",
                          proxy_substituted: "Proxy",
                          missing: "Missing",
                          excluded_unreliable: "Estimated only",
                          rejected_conflicting: "Conflicting",
                        };
                        const badgeVariant =
                          status === "direct_label" || status === "derived_from_label"
                            ? "secondary"
                            : status === "rejected_conflicting"
                              ? "destructive"
                              : status === "proxy_substituted" || status === "excluded_unreliable"
                                ? "warning"
                                : "outline";
                        return (
                          <Badge key={dim} variant={badgeVariant} className="text-[10px]">
                            {labelMap[dim] ?? dim}: {statusMap[status] ?? status}
                          </Badge>
                        );
                      })}
                    </div>
                  )}
                </div>

                <p className="flex items-start gap-2 rounded-xl border border-border/80 bg-card/70 px-3 py-2.5 text-[11px] leading-relaxed text-muted-foreground">
                  <Info className="mt-0.5 size-3.5 shrink-0 text-primary" aria-hidden="true" />
                  <span>
                    {scoringSummary.disclaimer ?? PROVISIONAL_SCORING_DISCLOSURE}
                  </span>
                </p>
              </div>
            </div>

            {/* Right Zone: Positives + Things to Watch Out For */}
            <div className="flex min-w-0 flex-col gap-5">
              {positiveHighlights.length > 0 && (
                <div className="space-y-2.5">
                  <h3 className="text-sm font-bold tracking-wide text-foreground uppercase">
                    What&apos;s Good About It
                  </h3>
                  <ul
                    aria-label="Positive nutrition highlights"
                    className="grid gap-2 sm:grid-cols-2"
                  >
                    {positiveHighlights.map((item) => (
                      <li
                        key={item.id}
                        className="flex min-w-0 items-start gap-2 rounded-2xl border border-success-border/75 bg-success-bg/45 px-3.5 py-2.5 text-xs"
                      >
                        <CheckCircle2
                          className="mt-0.5 size-4 shrink-0 text-success-fg"
                          aria-hidden="true"
                        />
                        <div className="min-w-0 space-y-0.5">
                          <p className="font-bold text-foreground wrap-anywhere">
                            {item.title}
                          </p>
                          <p className="text-muted-foreground wrap-anywhere">
                            {item.detail}
                          </p>
                        </div>
                      </li>
                    ))}
                  </ul>
                </div>
              )}

              <div className="space-y-2.5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h3 className="text-sm font-bold tracking-wide text-foreground uppercase">
                    What to Watch Out For
                  </h3>
                  <Badge variant="outline" className="text-[11px]">
                    {consumerWarnings.length === 0
                      ? "No alerts"
                      : `${consumerWarnings.length} alert${consumerWarnings.length === 1 ? "" : "s"}`}
                  </Badge>
                </div>
                <ConsumerWarningsList warnings={consumerWarnings} />
              </div>
            </div>
          </div>

          {(dataQuality.errors.length > 0 || provenance.freshnessWarning) && (
            <p className="border-t border-border/80 pt-3 text-xs text-muted-foreground">
              Some source details may be incomplete — check the package label.
            </p>
          )}
        </CardContent>
      </Card>
    </section>
  );
}
