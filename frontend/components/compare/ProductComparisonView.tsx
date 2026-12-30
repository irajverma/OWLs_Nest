import Link from "next/link";
import {
  AlertTriangle,
  ArrowUpRight,
  CheckCircle2,
  HelpCircle,
  Info,
  ShieldAlert,
} from "lucide-react";
import { ConsumerWarningsList } from "@/components/product/ConsumerWarningsList";
import { ProductImage } from "@/components/product/ProductImage";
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
  buildPairwiseComparison,
  type SideComparisonSnapshot,
} from "@/lib/compare";
import {
  formatDisplayDecimal,
  formatScoringSummary,
  PROVISIONAL_SCORING_DISCLOSURE,
  resolveComparisonScoreBadgeClass,
  type FormattedNutritionRow,
  type FormattedScoringSummary,
} from "@/lib/formatters";
import type { ProductRouteViewModel } from "@/lib/product-view";
import { buildConsumerWarnings } from "@/lib/warnings";

interface ProductComparisonViewProps {
  left: ProductRouteViewModel | null;
  right: ProductRouteViewModel | null;
}

function renderCellDisplay(row: FormattedNutritionRow | null): {
  text: string;
  tone: "available" | "conflicting" | "invalid" | "missing";
} {
  if (!row) {
    return { text: "Information unavailable", tone: "missing" };
  }
  const nbUnit = row.unit ? `\u00A0${row.unit}` : "";
  if (row.isAvailable && row.value !== null) {
    const clean = formatDisplayDecimal(row.value) ?? row.value;
    return {
      text: `${clean}${nbUnit}`,
      tone: "available",
    };
  }
  if (row.isConflicting) {
    const reported = row.reportedValue
      ? formatDisplayDecimal(row.reportedValue) ?? row.reportedValue
      : null;
    return {
      text: reported
        ? `Conflicting (${reported}${nbUnit})`
        : "Conflicting",
      tone: "conflicting",
    };
  }
  if (row.isInvalid) {
    return { text: "Invalid value", tone: "invalid" };
  }
  return {
    text: row.consumerUnavailableLabel ?? "Information unavailable",
    tone: "missing",
  };
}

function getRelativePairWidths(
  left: FormattedNutritionRow | null,
  right: FormattedNutritionRow | null,
  hasBasisMismatch: boolean
): { leftPct: number; rightPct: number } | null {
  if (
    hasBasisMismatch ||
    !left?.isAvailable ||
    !right?.isAvailable ||
    left.value === null ||
    right.value === null
  ) {
    return null;
  }
  if ((left.unit ?? "") !== (right.unit ?? "")) {
    return null;
  }
  const lv = Number(left.value);
  const rv = Number(right.value);
  if (!Number.isFinite(lv) || !Number.isFinite(rv) || lv < 0 || rv < 0) {
    return null;
  }
  const max = Math.max(lv, rv);
  if (max <= 0) {
    return null;
  }
  return {
    leftPct: lv === 0 ? 0 : Math.max(4, Math.round((lv / max) * 100)),
    rightPct: rv === 0 ? 0 : Math.max(4, Math.round((rv / max) * 100)),
  };
}

function ScoringPillSummary({ scoring }: { scoring: FormattedScoringSummary }) {
  if (scoring.status === "unavailable" || scoring.status === "withheld") {
    const isOutOfScope = scoring.unavailabilityKind === "out_of_scope";
    return (
      <Badge
        variant={isOutOfScope ? "secondary" : "outline"}
        title={scoring.withholding?.description ?? undefined}
        className="max-w-full whitespace-normal text-left wrap-anywhere"
      >
        {scoring.scoreHeadline}
      </Badge>
    );
  }
  const pillClasses =
    resolveComparisonScoreBadgeClass(scoring) ??
    "border border-border bg-surface-subtle text-foreground";
  return (
    <span
      className={`inline-flex max-w-full items-center rounded-full px-2.5 py-0.5 font-mono text-xs font-bold tabular-nums wrap-anywhere ${pillClasses}`}
    >
      {scoring.scoreHeadline} · {scoring.gradeHeadline}
    </span>
  );
}

function ScoringMedallionBadge({ scoring }: { scoring: FormattedScoringSummary }) {
  if (scoring.status === "point" || scoring.status === "interval") {
    const pillClasses =
      resolveComparisonScoreBadgeClass(scoring) ??
      "border border-border bg-surface-subtle text-foreground";
    return (
      <div className="inline-flex items-center gap-2">
        <span
          className={`inline-flex h-8 items-center justify-center rounded-full px-3 font-mono text-xs font-extrabold tabular-nums ${pillClasses}`}
        >
          {scoring.scoreHeadline}
        </span>
        <span className="text-xs font-semibold text-foreground wrap-anywhere">
          {scoring.gradeHeadline}
        </span>
      </div>
    );
  }
  return <ScoringPillSummary scoring={scoring} />;
}

function SideSummarySlot({
  slotLabel,
  view,
}: {
  slotLabel: string;
  view: ProductRouteViewModel | null;
}) {
  if (view === null) {
    return (
      <Card className="min-w-0 border-dashed bg-surface-subtle/70">
        <CardHeader className="min-w-0">
          <CardTitle className="text-base">{slotLabel}</CardTitle>
          <CardDescription>
            Enter a barcode above for {slotLabel.toLowerCase()} to begin comparing.
          </CardDescription>
        </CardHeader>
      </Card>
    );
  }

  if (view.kind === "error") {
    return (
      <Card className="min-w-0 border-danger-border bg-danger-bg/50">
        <CardHeader className="min-w-0">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <CardTitle className="text-base">{slotLabel}</CardTitle>
            <Badge variant="destructive" className="font-mono wrap-anywhere">
              {view.presentation.code}
            </Badge>
          </div>
          <CardDescription className="wrap-anywhere text-danger-fg font-medium">
            {view.presentation.title}
          </CardDescription>
        </CardHeader>
        <CardContent className="min-w-0 space-y-2 text-xs text-muted-foreground">
          <p className="font-mono wrap-anywhere">Barcode: {view.submittedBarcode}</p>
          <p className="wrap-anywhere">{view.presentation.description}</p>
          <p className="wrap-anywhere">{view.presentation.guidance}</p>
        </CardContent>
      </Card>
    );
  }

  const { product } = view;
  const displayName = product.identity.name?.trim()
    ? product.identity.name.trim().replace(/\b([a-z])/g, (_, ch: string) => ch.toUpperCase())
    : "Unnamed food product";
  const displayBrand = product.identity.brand?.trim() || "Community listing";
  const scoringSummary = formatScoringSummary(product.scoring);

  return (
    <Card className="min-w-0">
      <CardHeader className="min-w-0 pb-3">
        <div className="flex items-start gap-4">
          <div className="shrink-0 rounded-2xl border border-border bg-surface-subtle p-1.5">
            <ProductImage
              key={`${product.identity.image_url ?? ""}|${product.identity.image_thumb_url ?? ""}`}
              imageUrl={product.identity.image_url}
              thumbUrl={product.identity.image_thumb_url}
              alt={displayName}
              size="sm"
              priority
              className="size-20 border-0 bg-card shadow-none"
            />
          </div>
          <div className="min-w-0 flex-1 space-y-1">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="text-[11px] font-bold tracking-wide text-primary uppercase">
                {slotLabel}
              </span>
              <Badge variant="outline" className="font-mono text-[11px] wrap-anywhere tabular-nums">
                {product.barcode}
              </Badge>
            </div>
            <CardTitle className="text-base leading-snug wrap-anywhere">
              {displayName}
            </CardTitle>
            <CardDescription className="text-xs wrap-anywhere">
              {displayBrand}
              {product.identity.quantity_text ? ` · ${product.identity.quantity_text}` : ""}
            </CardDescription>
          </div>
        </div>
      </CardHeader>
      <CardContent className="flex flex-wrap items-center justify-between gap-3 border-t border-border/70 pt-3">
        <div className="flex flex-wrap items-center gap-2">
          {product.provenance.freshness_warning && (
            <Badge variant="warning">Information may be outdated</Badge>
          )}
          <ScoringMedallionBadge scoring={scoringSummary} />
          {scoringSummary.status !== "unavailable" && (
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
          )}
          {scoringSummary.rangeHeadline && (
            <Badge variant="outline" className="font-mono text-[11px] tabular-nums">
              Est. range {scoringSummary.rangeHeadline}
            </Badge>
          )}
          {scoringSummary.policyCapBadgeLabel && (
            <Badge variant="warning" className="text-[11px]">
              {scoringSummary.policyCapBadgeLabel}
            </Badge>
          )}
        </div>
        <Link
          href={`/product/${encodeURIComponent(product.barcode)}`}
          className={buttonVariants({
            variant: "outline",
            size: "sm",
            className: "rounded-full",
          })}
        >
          Full report
          <ArrowUpRight className="size-3.5" aria-hidden="true" />
        </Link>
      </CardContent>
    </Card>
  );
}

function AllergenSnapshotCard({
  label,
  side,
}: {
  label: string;
  side: SideComparisonSnapshot;
}) {
  return (
    <div className="min-w-0 space-y-3 rounded-2xl border border-border bg-surface-subtle/75 p-4 text-xs">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-sm font-bold text-foreground">{label}</p>
        <Badge variant="outline">
          {side.allergens.isSafeToTreatAsFreeFrom
            ? "Free-from listed"
            : side.allergens.hasAnyUnknown || side.allergens.hasUnknownFallback
              ? "May be incomplete"
              : "Label alerts"}
        </Badge>
      </div>

      <div className="space-y-2">
        <div className="space-y-1">
          <span className="font-medium text-muted-foreground">Contains</span>
          <div className="flex flex-wrap gap-1.5">
            {side.allergens.contains.length > 0 ? (
              side.allergens.contains.map((a) => (
                <Badge key={a.allergenTag} variant="destructive">
                  {a.allergenName}
                </Badge>
              ))
            ) : (
              <span className="text-muted-foreground">None listed</span>
            )}
          </div>
        </div>

        <div className="space-y-1">
          <span className="font-medium text-muted-foreground">May contain traces</span>
          <div className="flex flex-wrap gap-1.5">
            {side.allergens.mayContain.length > 0 ? (
              side.allergens.mayContain.map((a) => (
                <Badge key={a.allergenTag} variant="warning">
                  {a.allergenName}
                </Badge>
              ))
            ) : (
              <span className="text-muted-foreground">
                {side.allergens.isSafeToTreatAsFreeFrom
                  ? "None listed"
                  : "Information unavailable"}
              </span>
            )}
          </div>
        </div>
      </div>

      <div className="space-y-1 border-t border-border/80 pt-2.5 text-muted-foreground wrap-anywhere">
        <p>
          {side.allergens.hasAnyUnknown || side.allergens.hasUnknownFallback
            ? "Allergen details may be incomplete — check the package label."
            : side.allergens.isSafeToTreatAsFreeFrom
              ? "Label lists free-from information."
              : side.allergens.mayContain.length === 0
                ? "Trace info not listed — check the pack for severe allergies."
                : "Always verify allergens on the package before eating."}
        </p>
        {side.allergens.conflicts.length > 0 && (
          <p className="font-semibold text-danger-fg">
            Conflicting allergen details ({side.allergens.conflicts.length}).
          </p>
        )}
      </div>
    </div>
  );
}

export function ProductComparisonView({ left, right }: ProductComparisonViewProps) {
  const comparison = buildPairwiseComparison(left, right);

  return (
    <div className="min-w-0 space-y-6">
      <div className="grid gap-4 md:grid-cols-[1fr_auto_1fr] md:items-center">
        <SideSummarySlot slotLabel="Product A" view={left} />
        <div className="flex justify-center">
          <span
            aria-hidden="true"
            className="inline-flex size-10 items-center justify-center rounded-full border border-border bg-accent font-heading text-xs font-extrabold tracking-wider text-accent-foreground shadow-2xs"
          >
            VS
          </span>
        </div>
        <SideSummarySlot slotLabel="Product B" view={right} />
      </div>

      {comparison === null && (left !== null || right !== null) && (
        <div
          role="status"
          className="flex items-start gap-2.5 rounded-2xl border border-border bg-surface-subtle px-4 py-3 text-xs text-muted-foreground"
        >
          <Info className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
          <p>
            Provide two valid food products above to unlock side-by-side nutrition,
            scoring, and allergen comparison.
          </p>
        </div>
      )}

      {comparison !== null && (
        <>
          {comparison.sameProduct && (
            <div
              role="status"
              className="flex items-start gap-2.5 rounded-2xl border border-border bg-surface-subtle px-4 py-3 text-xs text-foreground"
            >
              <Info className="mt-0.5 size-4 shrink-0 text-muted-foreground" aria-hidden="true" />
              <p>
                Both barcodes point to the same food product.
              </p>
            </div>
          )}

          {comparison.hasBasisMismatch && comparison.basisMismatchReason && (
            <div
              role="alert"
              className="flex items-start gap-2.5 rounded-2xl border border-warning-border bg-warning-bg px-4 py-3 text-sm text-warning-fg"
            >
              <AlertTriangle className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
              <div>
                <p className="font-semibold text-foreground">
                  Different measurement units
                </p>
                <p className="mt-0.5 text-xs leading-relaxed text-foreground/85">
                  {comparison.basisMismatchReason}
                </p>
              </div>
            </div>
          )}

          <Card className="min-w-0">
            <CardHeader className="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between">
              <div className="space-y-1">
                <CardTitle className="text-base">Rating &amp; Warning Comparison</CardTitle>
                <CardDescription>
                  Ratings can be compared directly when both products are measured on the same scale (per 100 g or per 100 ml).
                </CardDescription>
              </div>
              <Link
                href="/about/scoring"
                className="inline-flex items-center gap-1 text-xs font-semibold text-primary underline underline-offset-4 hover:opacity-80"
              >
                <HelpCircle className="size-3.5" aria-hidden="true" />
                How ratings work
              </Link>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="grid gap-3 md:grid-cols-2">
                {(
                  [
                    ["Product A", comparison.left],
                    ["Product B", comparison.right],
                  ] as const
                ).map(([title, side]) => (
                  <div
                    key={title}
                    className="min-w-0 space-y-2 rounded-xl border border-border bg-surface-subtle/70 p-3.5"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="text-xs font-semibold text-muted-foreground">
                        {title}
                      </span>
                      <ScoringPillSummary scoring={side.scoring} />
                    </div>
                    {(side.scoring.coverageBadgeLabel ||
                      side.scoring.rangeHeadline ||
                      side.scoring.policyCapBadgeLabel) && (
                      <div className="flex flex-wrap items-center gap-1.5">
                        {side.scoring.coverageBadgeLabel && (
                          <Badge
                            variant={
                              side.scoring.isPartialData || side.scoring.usesProxyData
                                ? "warning"
                                : "secondary"
                            }
                            className="text-[10px]"
                          >
                            {side.scoring.coverageBadgeLabel}
                          </Badge>
                        )}
                        {side.scoring.rangeHeadline && (
                          <Badge variant="outline" className="font-mono text-[10px] tabular-nums">
                            Est. range {side.scoring.rangeHeadline}
                          </Badge>
                        )}
                        {side.scoring.policyCapBadgeLabel && (
                          <Badge variant="warning" className="text-[10px]">
                            {side.scoring.policyCapBadgeLabel}
                          </Badge>
                        )}
                      </div>
                    )}
                    <p className="wrap-anywhere text-xs text-muted-foreground">
                      {side.scoring.status === "withheld"
                        ? side.scoring.explanationSummary ||
                          side.scoring.withholding?.description ||
                          "Not enough reliable data to rate out of 10."
                        : side.scoring.status === "unavailable"
                          ? side.scoring.unavailableReasonNotice
                          : side.scoring.explanationSummary ||
                            side.scoring.profileLabel ||
                            "Nutrition rating out of 10"}
                    </p>
                    {side.scoring.policyCapNotice && (
                      <p className="wrap-anywhere text-xs leading-relaxed text-warning-fg">
                        {side.scoring.policyCapNotice}
                      </p>
                    )}
                    {side.scoring.isAiAssisted &&
                      side.scoring.aiEvaluationDisclosure && (
                        <p className="wrap-anywhere text-[11px] leading-relaxed text-muted-foreground">
                          {side.scoring.aiEvaluationDisclosure}
                        </p>
                      )}
                    <DisclosureSection
                      title={`Warnings & cautions (${buildConsumerWarnings(side.product).length})`}
                      defaultOpen={buildConsumerWarnings(side.product).length > 0 && buildConsumerWarnings(side.product).length <= 3}
                    >
                      <ConsumerWarningsList
                        warnings={buildConsumerWarnings(side.product)}
                        compact
                      />
                    </DisclosureSection>
                  </div>
                ))}
              </div>

              {!comparison.hasBasisMismatch && comparison.scoresDirectlyComparable ? (
                <div className="flex items-center gap-2 text-xs text-success-fg">
                  <CheckCircle2 className="size-4 shrink-0" aria-hidden="true" />
                  <span>
                    Both items are measured on the same scale ({comparison.left.scoring.basisLabel}) for direct comparison.
                  </span>
                </div>
              ) : (
                <div className="flex items-center gap-2 text-xs text-muted-foreground">
                  <ShieldAlert className="size-4 shrink-0" aria-hidden="true" />
                  <span>
                    Direct score comparison isn&apos;t available when units differ or a rating is missing.
                  </span>
                </div>
              )}

              <p className="border-t border-border pt-3 text-[11px] leading-relaxed text-muted-foreground">
                {comparison.left.scoring.disclaimer ??
                  comparison.right.scoring.disclaimer ??
                  PROVISIONAL_SCORING_DISCLOSURE}{" "}
                Always verify ingredients and nutrition on the physical package.
              </p>
            </CardContent>
          </Card>

          <Card className="min-w-0">
            <CardHeader>
              <CardTitle className="text-base">Nutrition overview</CardTitle>
              <CardDescription>
                Compare calories, sugar, fat, sodium, and protein side by side.
              </CardDescription>
            </CardHeader>
            <CardContent className="p-0 sm:px-6 sm:pb-6">
              {/* Desktop/tablet table */}
              <div className="hidden overflow-x-auto md:block">
                <table className="w-full border-collapse text-sm">
                  <thead>
                    <tr className="border-b border-border text-left text-xs text-muted-foreground">
                      <th className="py-2.5 pr-4 font-medium">Nutrient</th>
                      <th className="px-4 py-2.5 font-medium">
                        Product A ({comparison.left.primaryBasisLabel ?? "N/A"})
                      </th>
                      <th className="pl-4 py-2.5 font-medium">
                        Product B ({comparison.right.primaryBasisLabel ?? "N/A"})
                      </th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border/80">
                    {comparison.nutritionRows.map((row) => {
                      const leftCell = renderCellDisplay(row.left);
                      const rightCell = renderCellDisplay(row.right);
                      const bars = getRelativePairWidths(
                        row.left,
                        row.right,
                        comparison.hasBasisMismatch
                      );
                      return (
                        <tr key={row.nutrientKey} className="hover:bg-surface-subtle/50">
                          <td className="py-3 pr-4 font-medium text-foreground">
                            {row.label}
                          </td>
                          {(
                            [
                              [leftCell, bars?.leftPct ?? null, "px-4"],
                              [rightCell, bars?.rightPct ?? null, "pl-4"],
                            ] as const
                          ).map(([cell, pct, pad], colIdx) => (
                            <td key={colIdx} className={`${pad} py-3 align-top`}>
                              <div className="space-y-1.5">
                                {cell.tone === "conflicting" || cell.tone === "invalid" ? (
                                  <span className="inline-flex items-center gap-1 rounded-full border border-warning-border bg-warning-bg px-2.5 py-0.5 font-mono text-xs font-medium text-warning-fg tabular-nums">
                                    <AlertTriangle className="size-3 shrink-0" aria-hidden="true" />
                                    {cell.text}
                                  </span>
                                ) : cell.tone === "missing" ? (
                                  <span className="text-xs italic text-muted-foreground">
                                    {cell.text}
                                  </span>
                                ) : (
                                  <span className="font-mono text-xs font-semibold text-foreground tabular-nums">
                                    {cell.text}
                                  </span>
                                )}
                                {pct !== null && (
                                  <div
                                    aria-hidden="true"
                                    className="h-1.5 w-36 overflow-hidden rounded-full bg-muted"
                                  >
                                    <div
                                      className="h-full rounded-full bg-primary/75"
                                      style={{ width: `${pct}%` }}
                                    />
                                  </div>
                                )}
                              </div>
                            </td>
                          ))}
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>

              {/* Mobile stacked rows (no horizontal overflow at 375px) */}
              <div className="divide-y divide-border md:hidden">
                {comparison.nutritionRows.map((row) => {
                  const leftCell = renderCellDisplay(row.left);
                  const rightCell = renderCellDisplay(row.right);
                  return (
                    <div key={row.nutrientKey} className="space-y-2.5 px-4 py-3.5 text-xs">
                      <p className="text-[13px] font-semibold text-foreground">{row.label}</p>
                      <div className="grid grid-cols-2 gap-2.5">
                        {(
                          [
                            [
                              "Product A",
                              comparison.left.primaryBasisLabel ?? "N/A",
                              leftCell,
                            ],
                            [
                              "Product B",
                              comparison.right.primaryBasisLabel ?? "N/A",
                              rightCell,
                            ],
                          ] as const
                        ).map(([sideLabel, basisText, cell]) => (
                          <div
                            key={sideLabel}
                            className="min-w-0 space-y-1 rounded-xl bg-surface-subtle/75 px-3 py-2"
                          >
                            <span className="block text-[11px] font-medium text-muted-foreground">
                              {sideLabel} · {basisText}
                            </span>
                            {cell.tone === "conflicting" || cell.tone === "invalid" ? (
                              <span className="inline-flex max-w-full items-start gap-1.5 rounded-md border border-warning-border bg-warning-bg px-2 py-1 font-mono text-[11px] font-semibold text-warning-fg wrap-anywhere tabular-nums">
                                <AlertTriangle className="mt-0.5 size-3 shrink-0" aria-hidden="true" />
                                <span>{cell.text}</span>
                              </span>
                            ) : cell.tone === "missing" ? (
                              <span className="block text-xs italic text-muted-foreground wrap-anywhere">
                                {cell.text}
                              </span>
                            ) : (
                              <span className="block font-mono text-xs font-semibold text-foreground wrap-anywhere tabular-nums">
                                {cell.text}
                              </span>
                            )}
                          </div>
                        ))}
                      </div>
                    </div>
                  );
                })}
              </div>
            </CardContent>
          </Card>

          <Card className="min-w-0">
            <CardHeader>
              <CardTitle className="text-base">Allergens &amp; Safety Notes</CardTitle>
              <CardDescription className="wrap-anywhere">
                Always verify ingredients and allergens on the package before eating.
              </CardDescription>
            </CardHeader>
            <CardContent className="grid gap-4 md:grid-cols-2">
              <AllergenSnapshotCard label="Product A" side={comparison.left} />
              <AllergenSnapshotCard label="Product B" side={comparison.right} />
            </CardContent>
          </Card>
        </>
      )}
    </div>
  );
}
