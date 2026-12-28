import Link from "next/link";
import { AlertTriangle, HelpCircle, ShieldAlert, Sparkles } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { formatScoringSummary, type FormattedScoringSummary } from "@/lib/formatters";
import { formatIsoTimestamp } from "@/lib/product-view";
import type { GradeBand, ProductScoringResponse } from "@/lib/types";

interface NutritionScoreSectionProps {
  scoring: ProductScoringResponse | null;
}

const GRADE_MEDALLION_CLASSES: Readonly<Record<GradeBand, string>> = {
  A: "bg-[#15803D] ring-[#15803D]/25",
  B: "bg-[#65A30D] ring-[#65A30D]/25",
  C: "bg-[#D97706] ring-[#D97706]/25",
  D: "bg-[#EA580C] ring-[#EA580C]/25",
  E: "bg-[#DC2626] ring-[#DC2626]/25",
};

const REFERENCE_BANDS = ["A", "B", "C", "D", "E"] as const;

const WARNING_LABELS: Readonly<Record<string, string>> = {
  sodium_derived_from_salt: "Sodium derived from reported salt (salt ÷ 2.5).",
  energy_kj_derived_from_kcal: "Energy (kJ) derived from reported kcal (kcal × 4.184).",
  protein_capped_high_negative_points:
    "Protein positive points capped because negative points (N) ≥ 11.",
  total_sugars_unavailable_for_added_sugars_crosscheck:
    "Total sugars were unavailable to cross-check added sugars upper bound.",
};

function formatWarningLabel(code: string): string {
  return WARNING_LABELS[code] ?? code.replace(/_/g, " ");
}

function clampScorePercent(raw: string | null): number {
  if (!raw) {
    return 0;
  }
  const parsed = Number(raw);
  if (!Number.isFinite(parsed)) {
    return 0;
  }
  return Math.min(100, Math.max(0, parsed));
}

function ScorePointsSummary({ summary }: { summary: FormattedScoringSummary }) {
  const hasAnyPoints =
    summary.negativePoints !== null ||
    summary.positivePointsMin !== null ||
    summary.positivePointsMax !== null;
  if (!hasAnyPoints) {
    return null;
  }

  const positiveText =
    summary.positivePointsMin !== null && summary.positivePointsMax !== null
      ? summary.positivePointsMin === summary.positivePointsMax
        ? `${summary.positivePointsMin}`
        : `${summary.positivePointsMin}–${summary.positivePointsMax}`
      : "N/A";

  return (
    <dl className="grid gap-3 rounded-xl border border-border bg-surface-subtle/80 p-3.5 sm:grid-cols-3">
      <div>
        <dt className="text-xs text-muted-foreground">Negative points (N)</dt>
        <dd className="mt-0.5 font-mono text-sm font-semibold text-foreground tabular-nums">
          {summary.negativePoints ?? "N/A"}
        </dd>
      </div>
      <div>
        <dt className="text-xs text-muted-foreground">Positive points (P)</dt>
        <dd className="mt-0.5 font-mono text-sm font-semibold text-foreground tabular-nums">
          {positiveText}
        </dd>
      </div>
      <div>
        <dt className="text-xs text-muted-foreground">Protein cap rule (N ≥ 11)</dt>
        <dd className="mt-0.5 text-sm font-medium text-foreground">
          {summary.proteinCapped ? "Active (protein points excluded)" : "Not triggered"}
        </dd>
      </div>
    </dl>
  );
}

export function NutritionScoreSection({ scoring }: NutritionScoreSectionProps) {
  const summary = formatScoringSummary(scoring);
  const computedFormatted = formatIsoTimestamp(summary.computedAt);

  return (
    <section aria-labelledby="nutrition-score-heading">
      <Card className="min-w-0">
        <CardHeader className="flex flex-col gap-2 pb-4 sm:flex-row sm:items-center sm:justify-between">
          <div className="space-y-0.5">
            <CardTitle id="nutrition-score-heading" className="flex items-center gap-2 text-base sm:text-lg">
              <Sparkles className="size-4 text-primary" aria-hidden="true" />
              Nutrition Score
            </CardTitle>
            <CardDescription className="text-xs sm:text-sm">
              Provisional quality-gated score evaluated from eligible nutrition and category provenance rules.
            </CardDescription>
          </div>
          <Link
            href="/about/scoring"
            className="inline-flex shrink-0 items-center gap-1.5 text-xs font-semibold text-primary underline underline-offset-4 hover:opacity-80"
          >
            <HelpCircle className="size-3.5" aria-hidden="true" />
            Scoring methodology
          </Link>
        </CardHeader>

        <CardContent className="space-y-4">
          {summary.status === "unavailable" && (
            <div
              role="status"
              className="flex flex-col gap-4 rounded-2xl border border-border bg-surface-subtle/75 p-4 sm:flex-row sm:items-center sm:justify-between"
            >
              <div className="flex items-start gap-3">
                <span className="inline-flex size-11 shrink-0 items-center justify-center rounded-full border border-border bg-card font-heading text-sm font-bold text-muted-foreground">
                  —
                </span>
                <div className="space-y-1">
                  <p className="text-sm font-bold text-foreground">
                    {summary.scoreHeadline}
                  </p>
                  <p className="text-xs leading-relaxed text-muted-foreground">
                    {summary.unavailableReasonNotice}
                  </p>
                </div>
              </div>

              <div className="flex shrink-0 items-center gap-1.5 self-start rounded-full border border-border bg-card px-3 py-1.5 sm:self-center">
                <span className="mr-1 text-[11px] font-medium text-muted-foreground">
                  Scale:
                </span>
                {REFERENCE_BANDS.map((letter) => (
                  <span
                    key={letter}
                    aria-hidden="true"
                    className="inline-flex size-5 items-center justify-center rounded-full bg-muted font-heading text-[10px] font-bold text-muted-foreground"
                  >
                    {letter}
                  </span>
                ))}
              </div>
            </div>
          )}

          {summary.status === "withheld" && summary.withholding && (
            <div className="space-y-3 rounded-2xl border border-warning-border bg-warning-bg p-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2.5">
                  <span className="inline-flex size-9 shrink-0 items-center justify-center rounded-full bg-card text-warning-fg shadow-2xs">
                    <ShieldAlert className="size-4.5" aria-hidden="true" />
                  </span>
                  <p className="text-sm font-bold text-foreground">
                    {summary.withholding.title}
                  </p>
                </div>
                <div className="flex flex-wrap items-center gap-1.5">
                  <Badge variant="warning">Withheld</Badge>
                  <Badge variant="outline" className="font-mono text-[11px]">
                    {summary.withholding.code}
                  </Badge>
                </div>
              </div>
              <p className="text-sm leading-relaxed text-foreground/90">
                {summary.withholding.description}
              </p>
              {summary.missingInputLabels.length > 0 && (
                <div className="flex flex-wrap items-center gap-1.5">
                  <span className="text-xs font-medium text-muted-foreground">
                    Missing / incomplete inputs:
                  </span>
                  {summary.missingInputLabels.map((label, idx) => (
                    <Badge key={`${summary.missingInputs[idx]}-${idx}`} variant="outline">
                      {label}
                    </Badge>
                  ))}
                </div>
              )}
              <ScorePointsSummary summary={summary} />
            </div>
          )}

          {(summary.status === "point" || summary.status === "interval") && (
            <div className="space-y-4">
              <div className="flex flex-col gap-4 rounded-2xl border border-border bg-surface-subtle/80 p-4 sm:flex-row sm:items-center sm:justify-between">
                <div className="flex items-center gap-4">
                  {summary.status === "point" && summary.grade ? (
                    <span
                      className={`inline-flex size-14 shrink-0 items-center justify-center rounded-full font-heading text-2xl font-extrabold text-white shadow-sm ring-4 ${GRADE_MEDALLION_CLASSES[summary.grade]}`}
                    >
                      {summary.grade}
                    </span>
                  ) : (
                    <span className="inline-flex size-14 shrink-0 items-center justify-center rounded-full bg-primary font-heading text-sm font-extrabold text-primary-foreground shadow-sm">
                      {summary.gradeMin ?? "?"}–{summary.gradeMax ?? "?"}
                    </span>
                  )}

                  <div className="space-y-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-mono text-2xl font-bold tracking-tight text-foreground tabular-nums sm:text-3xl">
                        {summary.scoreHeadline}
                      </span>
                      <Badge variant="secondary">{summary.gradeHeadline}</Badge>
                    </div>
                    <p className="text-xs text-muted-foreground">
                      {summary.profileLabel ?? "Active scoring profile"}
                      {summary.engineLabel ? ` · ${summary.engineLabel}` : ""}
                    </p>
                  </div>
                </div>

                <div className="w-full max-w-xs space-y-2">
                  <div className="flex justify-between font-mono text-[11px] text-muted-foreground tabular-nums">
                    <span>0 (E)</span>
                    <span>Quality scale</span>
                    <span>100 (A)</span>
                  </div>
                  <div className="relative h-3 w-full overflow-hidden rounded-full bg-muted">
                    {summary.status === "point" && (
                      <div
                        className="h-full rounded-full bg-primary transition-all"
                        style={{ width: `${clampScorePercent(summary.score)}%` }}
                      />
                    )}
                    {summary.status === "interval" && (
                      <div
                        className="absolute top-0 bottom-0 rounded-full bg-primary/75"
                        style={{
                          left: `${clampScorePercent(summary.scoreMin)}%`,
                          width: `${Math.max(
                            4,
                            clampScorePercent(summary.scoreMax) -
                              clampScorePercent(summary.scoreMin)
                          )}%`,
                        }}
                      />
                    )}
                  </div>
                </div>
              </div>

              {summary.status === "interval" && (
                <div className="flex items-start gap-2.5 rounded-xl border border-warning-border bg-warning-bg px-4 py-3 text-xs text-warning-fg">
                  <AlertTriangle className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
                  <div className="space-y-1">
                    <p className="font-semibold text-foreground">
                      Interval score reported due to missing optional positive nutrients
                    </p>
                    <p className="text-foreground/85">
                      Because {summary.missingInputLabels.join(" and ") || "positive nutrient values"}{" "}
                      could not be verified cleanly, OWL&apos;s Nest reports the exact possible score window rather than assuming 0 or full points.
                    </p>
                  </div>
                </div>
              )}

              <ScorePointsSummary summary={summary} />
            </div>
          )}

          {summary.warnings.length > 0 && (
            <div className="space-y-1.5 rounded-xl border border-border bg-card px-3.5 py-2.5">
              <p className="text-xs font-medium text-muted-foreground">Evaluation notes</p>
              <ul className="list-inside list-disc space-y-1 text-xs text-foreground/90">
                {summary.warnings.map((w) => (
                  <li key={w}>{formatWarningLabel(w)}</li>
                ))}
              </ul>
            </div>
          )}

          {summary.status !== "unavailable" && (
            <div className="space-y-1 border-t border-border pt-3 text-[11px] leading-relaxed text-muted-foreground">
              <div className="flex flex-wrap items-center gap-x-4 gap-y-1">
                {summary.engineVersion && (
                  <span>
                    Engine: <span className="font-mono">{summary.engineVersion}</span>
                  </span>
                )}
                {computedFormatted && (
                  <span>
                    Evaluated: <span className="font-mono">{computedFormatted}</span>
                  </span>
                )}
              </div>
              {summary.disclaimer && <p>{summary.disclaimer}</p>}
            </div>
          )}
        </CardContent>
      </Card>
    </section>
  );
}
