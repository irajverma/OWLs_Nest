import { AlertCircle, Clock, Database, FileCheck2 } from "lucide-react";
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

  return (
    <section
      id="provenance"
      aria-label="Data quality and source provenance"
      className="grid gap-6 lg:grid-cols-2"
    >
      <Card className="min-w-0">
        <CardHeader>
          <div className="flex items-center gap-2">
            <FileCheck2 className="size-4 text-primary" aria-hidden="true" />
            <CardTitle>Data quality &amp; completeness</CardTitle>
          </div>
          <CardDescription>
            Normalization diagnostics, field coverage states, and upstream
            completeness indicators.
          </CardDescription>
        </CardHeader>

        <CardContent className="space-y-4">
          <div className="space-y-2.5 rounded-xl border border-border bg-surface-subtle/70 p-4">
            <div className="flex flex-wrap items-baseline justify-between gap-2">
              <span className="text-xs font-medium text-muted-foreground">
                Source listing completeness
              </span>
              <span className="font-mono text-base font-bold tabular-nums text-foreground">
                {dataQuality.sourceCompletenessPercentLabel ?? "Not reported"}
              </span>
            </div>

            {completenessPct !== null && (
              <div
                aria-hidden="true"
                className="h-2 w-full overflow-hidden rounded-full bg-muted"
              >
                <div
                  className="h-full rounded-full bg-primary/80"
                  style={{ width: `${completenessPct}%` }}
                />
              </div>
            )}

            {dataQuality.sourceCompletenessScore !== null && (
              <p className="font-mono text-[11px] text-muted-foreground">
                Raw source score: {dataQuality.sourceCompletenessScore}
                {dataQuality.sourceCompletenessOrigin
                  ? ` (${formatTagLabel(dataQuality.sourceCompletenessOrigin)})`
                  : ""}
              </p>
            )}

            <p className="text-xs leading-relaxed text-muted-foreground">
              {dataQuality.sourceCompletenessNotice}
            </p>
          </div>

          <div className="space-y-2">
            <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
              <span className="font-medium text-muted-foreground">
                Field normalization states
              </span>
              {missingNutritionCount > 0 && (
                <span className="text-muted-foreground">
                  {missingNutritionCount} missing nutrition field
                  {missingNutritionCount === 1 ? "" : "s"}
                </span>
              )}
            </div>

            {fieldStateEntries.length === 0 ? (
              <p className="text-xs text-muted-foreground">
                No field state metadata reported.
              </p>
            ) : (
              <dl className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                {fieldStateEntries.map(([field, state]) => (
                  <div
                    key={field}
                    className="flex min-w-0 items-center justify-between gap-2 rounded-xl border border-border bg-card px-3 py-2 text-xs"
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
          </div>

          {dataQuality.errors.length > 0 && (
            <div className="min-w-0 space-y-1.5 rounded-xl border border-danger-border bg-danger-bg p-3.5 text-xs text-danger-fg">
              <p className="flex items-center gap-1.5 font-semibold">
                <AlertCircle className="size-3.5 shrink-0" aria-hidden="true" />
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
            <div className="min-w-0 space-y-2 rounded-xl border border-warning-border bg-warning-bg p-3.5 text-xs text-warning-fg">
              <p className="flex items-center gap-1.5 font-semibold text-foreground">
                <AlertCircle className="size-3.5 shrink-0 text-warning-fg" aria-hidden="true" />
                Data quality alerts ({actionable.length})
              </p>
              <ul className="space-y-1.5 text-foreground/90">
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

          {offChecklist.length > 0 && (
            <DisclosureSection
              title="Open Food Facts editorial checklist"
              subtitle="Upstream completeness & moderation tags preserved from Open Food Facts"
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

          {!dataQuality.hasIssues && (
            <p className="text-xs text-muted-foreground">
              No normalization warnings or errors were recorded for this payload.
            </p>
          )}
        </CardContent>
      </Card>

      <Card className="min-w-0">
        <CardHeader>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <Database className="size-4 text-primary" aria-hidden="true" />
              <CardTitle>Provenance &amp; cache freshness</CardTitle>
            </div>
            <Badge
              variant={provenance.freshnessWarning ? "warning" : "secondary"}
            >
              {formatCacheStatusLabel(provenance.cacheStatus)}
            </Badge>
          </div>
          <CardDescription>
            Source attribution, cache status, and upstream refresh timestamps.
          </CardDescription>
        </CardHeader>

        <CardContent className="space-y-4">
          {provenance.freshnessWarning && provenance.staleMessage && (
            <div className="rounded-xl border border-warning-border bg-warning-bg px-3.5 py-2.5 text-xs text-warning-fg">
              <span className="font-semibold text-foreground">
                Provisional cached data:
              </span>{" "}
              <span className="text-foreground/90">{provenance.staleMessage}</span>
            </div>
          )}

          <dl className="grid gap-3 text-xs sm:grid-cols-2">
            <div className="min-w-0 space-y-0.5 rounded-xl border border-border bg-card p-3">
              <dt className="text-muted-foreground">Source &amp; API version</dt>
              <dd className="font-medium text-foreground wrap-anywhere">
                {formatTagLabel(provenance.sourceName)} ({provenance.sourceApiVersion})
              </dd>
            </div>

            <div className="min-w-0 space-y-0.5 rounded-xl border border-border bg-card p-3">
              <dt className="text-muted-foreground">Source product ID</dt>
              <dd className="font-mono font-medium text-foreground wrap-anywhere tabular-nums">
                {provenance.sourceProductId}
              </dd>
            </div>

            <div className="space-y-0.5 rounded-xl border border-border bg-card p-3">
              <dt className="text-muted-foreground">Source record status</dt>
              <dd className="font-medium text-foreground">
                {formatSourceStatusLabel(provenance.sourceStatus)}
              </dd>
            </div>

            <div className="space-y-0.5 rounded-xl border border-border bg-card p-3">
              <dt className="text-muted-foreground">Last refresh status</dt>
              <dd className="font-medium text-foreground">
                {formatRefreshStatusLabel(provenance.lastRefreshStatus)}
              </dd>
            </div>

            <div className="space-y-0.5 rounded-xl border border-border bg-card p-3">
              <dt className="flex items-center gap-1 text-muted-foreground">
                <Clock className="size-3" aria-hidden="true" />
                Retrieved from source
              </dt>
              <dd className="font-mono text-foreground tabular-nums">
                {formatIsoTimestamp(provenance.retrievedAt) ?? "Unknown"}
              </dd>
            </div>

            <div className="space-y-0.5 rounded-xl border border-border bg-card p-3">
              <dt className="flex items-center gap-1 text-muted-foreground">
                <Clock className="size-3" aria-hidden="true" />
                Cache expires
              </dt>
              <dd className="font-mono text-foreground tabular-nums">
                {formatIsoTimestamp(provenance.expiresAt) ?? "Unknown"}
              </dd>
            </div>

            <div className="space-y-0.5 rounded-xl border border-border bg-card p-3">
              <dt className="text-muted-foreground">Normalized at</dt>
              <dd className="font-mono text-foreground tabular-nums">
                {formatIsoTimestamp(provenance.normalizedAt) ?? "Unknown"}
              </dd>
            </div>

            <div className="space-y-0.5 rounded-xl border border-border bg-card p-3">
              <dt className="text-muted-foreground">Upstream last modified</dt>
              <dd className="font-mono text-foreground tabular-nums">
                {formatIsoTimestamp(provenance.sourceLastModifiedAt) ?? "Not reported"}
              </dd>
            </div>
          </dl>

          {(rawProvenance.source_language ||
            rawProvenance.source_schema_version !== null) && (
            <div className="flex flex-wrap gap-3 text-xs text-muted-foreground">
              {rawProvenance.source_language && (
                <span>
                  Source language:{" "}
                  <span className="font-mono uppercase text-foreground">
                    {rawProvenance.source_language}
                  </span>
                </span>
              )}
              {rawProvenance.source_schema_version !== null && (
                <span>Schema v{rawProvenance.source_schema_version}</span>
              )}
            </div>
          )}

          <div className="space-y-1.5 rounded-xl border border-border bg-surface-subtle p-3.5 text-xs leading-relaxed text-muted-foreground">
            <p className="font-semibold text-foreground">{provenance.attribution}</p>
            <p>{provenance.disclaimer}</p>
          </div>
        </CardContent>
      </Card>
    </section>
  );
}
