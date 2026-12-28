import { AlertCircle, CheckCircle2, Database, FileCheck2, ShieldAlert } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { DisclosureSection } from "@/components/ui/disclosure";
import {
  formatDataQualityWarningLabel,
  splitDataQualityWarnings,
  type FormattedDataQualitySummary,
  type FormattedProvenanceSummary,
} from "@/lib/formatters";
import {
  formatCacheStatusLabel,
  formatIsoTimestamp,
  formatRefreshStatusLabel,
  formatSourceStatusLabel,
  formatTagLabel,
} from "@/lib/product-view";
import type { ProvenanceResponse } from "@/lib/types";

interface DataQualityProvenanceSectionProps {
  dataQuality: FormattedDataQualitySummary;
  provenance: FormattedProvenanceSummary;
  rawProvenance: ProvenanceResponse;
  missingNutritionCount: number;
}

function getCompletenessWidthPercent(score: string | null): number | null {
  if (!score) {
    return null;
  }
  const n = Number(score);
  if (!Number.isFinite(n)) {
    return null;
  }
  return Math.min(100, Math.max(0, Math.round(n * 100)));
}

export function DataQualityProvenanceSection({
  dataQuality,
  provenance,
  rawProvenance,
  missingNutritionCount,
}: DataQualityProvenanceSectionProps) {
  const fieldStateEntries = Object.entries(dataQuality.fieldStates);
  const { actionable, offChecklist } = splitDataQualityWarnings(
    dataQuality.warnings
  );
  const completenessPct = getCompletenessWidthPercent(
    dataQuality.sourceCompletenessScore
  );

  const needsReview =
    dataQuality.errors.length > 0 ||
    actionable.length > 0 ||
    provenance.freshnessWarning;
  const mayBeIncomplete =
    missingNutritionCount > 0 ||
    (completenessPct !== null && completenessPct < 100);

  return (
    <section
      id="provenance"
      aria-label="Source information and data diagnostics"
    >
      <Card className="min-w-0">
        <CardHeader>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <Database className="size-4 text-primary" aria-hidden="true" />
              <CardTitle>Source &amp; Data Reliability</CardTitle>
            </div>
            <div className="flex flex-wrap gap-1.5">
              <Badge variant="secondary">Community-reported information</Badge>
              {needsReview ? (
                <Badge variant="warning">Source information needs review</Badge>
              ) : mayBeIncomplete ? (
                <Badge variant="outline">Some information may be incomplete</Badge>
              ) : (
                <Badge variant="success">Complete listing signals</Badge>
              )}
            </div>
          </div>
          <CardDescription>
            {provenance.attribution}
          </CardDescription>
        </CardHeader>

        <CardContent className="space-y-4">
          <div className="grid gap-3 sm:grid-cols-3">
            <div className="flex items-start gap-2.5 rounded-xl border border-border bg-surface-subtle/60 p-3.5 text-xs">
              <FileCheck2 className="mt-0.5 size-4 shrink-0 text-primary" aria-hidden="true" />
              <div className="min-w-0 space-y-0.5">
                <p className="font-semibold text-foreground">
                  Community-reported information
                </p>
                <p className="text-muted-foreground wrap-anywhere">
                  Values come from Open Food Facts contributors and open-licensed product listings.
                </p>
              </div>
            </div>

            <div className="flex items-start gap-2.5 rounded-xl border border-border bg-surface-subtle/60 p-3.5 text-xs">
              {needsReview || mayBeIncomplete ? (
                <AlertCircle className="mt-0.5 size-4 shrink-0 text-warning-fg" aria-hidden="true" />
              ) : (
                <CheckCircle2 className="mt-0.5 size-4 shrink-0 text-success-fg" aria-hidden="true" />
              )}
              <div className="min-w-0 space-y-0.5">
                <p className="font-semibold text-foreground">
                  {needsReview
                    ? "Source information needs review"
                    : mayBeIncomplete
                      ? "Some information may be incomplete"
                      : "No conflicting source fields flagged"}
                </p>
                <p className="text-muted-foreground wrap-anywhere">
                  {missingNutritionCount > 0
                    ? `${missingNutritionCount} nutrition field${missingNutritionCount === 1 ? "" : "s"} missing in the source listing.`
                    : "All core listing fields were checked."}
                </p>
              </div>
            </div>

            <div className="flex items-start gap-2.5 rounded-xl border border-border bg-surface-subtle/60 p-3.5 text-xs">
              <ShieldAlert className="mt-0.5 size-4 shrink-0 text-primary" aria-hidden="true" />
              <div className="min-w-0 space-y-0.5">
                <p className="font-semibold text-foreground">
                  Check the original packaging
                </p>
                <p className="text-muted-foreground wrap-anywhere">
                  Recipes and ingredients change. Always verify allergens and nutrition on the pack.
                </p>
              </div>
            </div>
          </div>

          <DisclosureSection
            title="View technical provenance & data diagnostics"
            subtitle="Open Food Facts API version, normalization field states, completeness metrics, and cache timestamps"
            defaultOpen={false}
          >
            <div className="space-y-4 pt-1 text-xs">
              {dataQuality.errors.length > 0 && (
                <div className="min-w-0 space-y-1.5 rounded-xl border border-danger-border bg-danger-bg p-3.5 text-danger-fg">
                  <p className="font-semibold">
                    Data quality errors ({dataQuality.errors.length})
                  </p>
                  <ul className="list-disc space-y-1 pl-5 wrap-anywhere">
                    {dataQuality.errors.map((err, idx) => (
                      <li key={`${idx}-${err}`}>{err}</li>
                    ))}
                  </ul>
                </div>
              )}

              {actionable.length > 0 && (
                <div className="min-w-0 space-y-2 rounded-xl border border-warning-border bg-warning-bg p-3.5">
                  <p className="font-semibold text-foreground">
                    Data quality alerts ({actionable.length})
                  </p>
                  <ul className="space-y-1.5">
                    {actionable.map((warning, idx) => (
                      <li
                        key={`${idx}-${warning}`}
                        className="rounded-lg border border-warning-border/60 bg-card/85 px-2.5 py-1.5 wrap-anywhere"
                      >
                        <p className="font-medium text-foreground">
                          {formatDataQualityWarningLabel(warning)}
                        </p>
                        <p className="font-mono text-[11px] text-muted-foreground">
                          {warning}
                        </p>
                      </li>
                    ))}
                  </ul>
                </div>
              )}

              <div className="grid gap-3 sm:grid-cols-2">
                <div className="space-y-1.5 rounded-xl border border-border bg-card p-3">
                  <p className="font-semibold text-foreground">
                    Source completeness:{" "}
                    <span className="font-mono">
                      {dataQuality.sourceCompletenessPercentLabel ?? "Not reported"}
                    </span>
                  </p>
                  {completenessPct !== null && (
                    <div
                      aria-hidden="true"
                      className="h-1.5 w-full overflow-hidden rounded-full bg-muted"
                    >
                      <div
                        className="h-full rounded-full bg-primary/80"
                        style={{ width: `${completenessPct}%` }}
                      />
                    </div>
                  )}
                  <p className="text-muted-foreground">
                    {dataQuality.sourceCompletenessNotice}
                  </p>
                </div>

                <div className="space-y-1 rounded-xl border border-border bg-card p-3">
                  <p className="font-semibold text-foreground">
                    Provenance snapshot
                  </p>
                  <p className="text-muted-foreground wrap-anywhere">
                    Source: {formatTagLabel(provenance.sourceName)} ({provenance.sourceApiVersion}) · ID{" "}
                    <span className="font-mono">{provenance.sourceProductId}</span>
                  </p>
                  <p className="text-muted-foreground">
                    Cache: {formatCacheStatusLabel(provenance.cacheStatus)} · Record:{" "}
                    {formatSourceStatusLabel(rawProvenance.source_status)} · Refresh:{" "}
                    {formatRefreshStatusLabel(rawProvenance.last_refresh_status)}
                  </p>
                  <p className="font-mono text-[11px] text-muted-foreground wrap-anywhere">
                    Retrieved: {formatIsoTimestamp(provenance.retrievedAt) ?? provenance.retrievedAt}
                  </p>
                </div>
              </div>

              {fieldStateEntries.length > 0 && (
                <dl className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-3">
                  {fieldStateEntries.map(([field, state]) => (
                    <div
                      key={field}
                      className="flex min-w-0 items-center justify-between gap-2 rounded-xl border border-border bg-card px-3 py-2"
                    >
                      <dt className="font-medium text-muted-foreground">
                        {formatTagLabel(field)}
                      </dt>
                      <dd className="font-mono font-medium text-foreground wrap-anywhere">
                        {state}
                      </dd>
                    </div>
                  ))}
                </dl>
              )}

              {offChecklist.length > 0 && (
                <DisclosureSection
                  title="Open Food Facts editorial checklist tags"
                  badge={
                    <Badge variant="outline" className="font-mono tabular-nums">
                      {offChecklist.length}
                    </Badge>
                  }
                >
                  <ul className="list-disc space-y-1 pl-5 font-mono text-[11px] text-muted-foreground wrap-anywhere">
                    {offChecklist.map((warning, idx) => (
                      <li key={`${idx}-${warning}`}>{warning}</li>
                    ))}
                  </ul>
                </DisclosureSection>
              )}

              <p className="text-muted-foreground">{provenance.disclaimer}</p>
            </div>
          </DisclosureSection>
        </CardContent>
      </Card>
    </section>
  );
}
