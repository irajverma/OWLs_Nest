import { AlertCircle, Clock, Database, FileCheck2 } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import type {
  FormattedDataQualitySummary,
  FormattedProvenanceSummary,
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

export function DataQualityProvenanceSection({
  dataQuality,
  provenance,
  rawProvenance,
  missingNutritionCount,
}: DataQualityProvenanceSectionProps) {
  const fieldStateEntries = Object.entries(dataQuality.fieldStates);

  return (
    <div className="grid gap-6 lg:grid-cols-2">
      <Card className="min-w-0">
        <CardHeader>
          <div className="flex items-center gap-2">
            <FileCheck2 className="size-4 text-muted-foreground" aria-hidden="true" />
            <CardTitle>Data quality &amp; completeness</CardTitle>
          </div>
          <CardDescription>
            Normalization diagnostics, field coverage states, and upstream
            completeness indicators.
          </CardDescription>
        </CardHeader>

        <CardContent className="space-y-4">
          <div className="rounded-xl border border-border bg-muted/20 p-4 space-y-2">
            <div className="flex flex-wrap items-baseline justify-between gap-2">
              <span className="text-xs font-medium text-muted-foreground">
                Source listing completeness
              </span>
              <span className="font-mono text-base font-semibold tabular-nums text-foreground">
                {dataQuality.sourceCompletenessPercentLabel ?? "Not reported"}
              </span>
            </div>

            {dataQuality.sourceCompletenessScore !== null && (
              <p className="font-mono text-xs text-muted-foreground">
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
            <div className="flex items-center justify-between text-xs">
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
                    className="flex min-w-0 items-center justify-between gap-2 rounded-lg border border-border bg-background px-3 py-2 text-xs"
                  >
                    <dt className="font-medium text-muted-foreground">
                      {formatTagLabel(field)}
                    </dt>
                    <dd className="font-mono text-foreground wrap-anywhere">{state}</dd>
                  </div>
                ))}
              </dl>
            )}
          </div>

          {dataQuality.errors.length > 0 && (
            <div className="min-w-0 space-y-1.5 rounded-xl border border-destructive/30 bg-destructive/10 p-3 text-xs text-destructive">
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

          {dataQuality.warnings.length > 0 && (
            <div className="min-w-0 space-y-1.5 rounded-xl border border-amber-600/30 bg-amber-500/10 p-3 text-xs text-amber-950">
              <p className="flex items-center gap-1.5 font-semibold">
                <AlertCircle className="size-3.5 shrink-0 text-amber-700" aria-hidden="true" />
                Data quality warnings ({dataQuality.warnings.length})
              </p>
              <ul className="list-disc space-y-1 pl-5 wrap-anywhere">
                {dataQuality.warnings.map((warning, idx) => (
                  <li key={`${idx}-${warning}`}>{warning}</li>
                ))}
              </ul>
            </div>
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
              <Database className="size-4 text-muted-foreground" aria-hidden="true" />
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
            <div className="rounded-xl border border-amber-600/30 bg-amber-500/10 px-3 py-2.5 text-xs text-amber-950">
              <span className="font-semibold">Provisional cached data:</span>{" "}
              {provenance.staleMessage}
            </div>
          )}

          <dl className="grid gap-3 text-xs sm:grid-cols-2">
            <div className="min-w-0 space-y-0.5 rounded-lg border border-border bg-background p-3">
              <dt className="text-muted-foreground">Source &amp; API version</dt>
              <dd className="font-medium text-foreground wrap-anywhere">
                {formatTagLabel(provenance.sourceName)} ({provenance.sourceApiVersion})
              </dd>
            </div>

            <div className="min-w-0 space-y-0.5 rounded-lg border border-border bg-background p-3">
              <dt className="text-muted-foreground">Source product ID</dt>
              <dd className="font-mono font-medium text-foreground wrap-anywhere">
                {provenance.sourceProductId}
              </dd>
            </div>

            <div className="space-y-0.5 rounded-lg border border-border bg-background p-3">
              <dt className="text-muted-foreground">Source record status</dt>
              <dd className="font-medium text-foreground">
                {formatSourceStatusLabel(provenance.sourceStatus)}
              </dd>
            </div>

            <div className="space-y-0.5 rounded-lg border border-border bg-background p-3">
              <dt className="text-muted-foreground">Last refresh status</dt>
              <dd className="font-medium text-foreground">
                {formatRefreshStatusLabel(provenance.lastRefreshStatus)}
              </dd>
            </div>

            <div className="space-y-0.5 rounded-lg border border-border bg-background p-3">
              <dt className="flex items-center gap-1 text-muted-foreground">
                <Clock className="size-3" aria-hidden="true" />
                Retrieved from source
              </dt>
              <dd className="font-mono text-foreground">
                {formatIsoTimestamp(provenance.retrievedAt) ?? "Unknown"}
              </dd>
            </div>

            <div className="space-y-0.5 rounded-lg border border-border bg-background p-3">
              <dt className="flex items-center gap-1 text-muted-foreground">
                <Clock className="size-3" aria-hidden="true" />
                Cache expires
              </dt>
              <dd className="font-mono text-foreground">
                {formatIsoTimestamp(provenance.expiresAt) ?? "Unknown"}
              </dd>
            </div>

            <div className="space-y-0.5 rounded-lg border border-border bg-background p-3">
              <dt className="text-muted-foreground">Normalized at</dt>
              <dd className="font-mono text-foreground">
                {formatIsoTimestamp(provenance.normalizedAt) ?? "Unknown"}
              </dd>
            </div>

            <div className="space-y-0.5 rounded-lg border border-border bg-background p-3">
              <dt className="text-muted-foreground">Upstream last modified</dt>
              <dd className="font-mono text-foreground">
                {formatIsoTimestamp(provenance.sourceLastModifiedAt) ?? "Not reported"}
              </dd>
            </div>
          </dl>

          {(rawProvenance.source_language ||
            rawProvenance.source_schema_version !== null) && (
            <div className="flex flex-wrap gap-2 text-xs text-muted-foreground">
              {rawProvenance.source_language && (
                <span>
                  Source language:{" "}
                  <span className="font-mono uppercase text-foreground">
                    {rawProvenance.source_language}
                  </span>
                </span>
              )}
              {rawProvenance.source_schema_version !== null && (
                <span>
                  Schema v{rawProvenance.source_schema_version}
                </span>
              )}
            </div>
          )}

          <div className="space-y-1.5 rounded-xl border border-border bg-muted/25 p-3 text-xs leading-relaxed text-muted-foreground">
            <p className="font-medium text-foreground">{provenance.attribution}</p>
            <p>{provenance.disclaimer}</p>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
