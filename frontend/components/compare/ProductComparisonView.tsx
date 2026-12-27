import Link from "next/link";
import { AlertTriangle, CheckCircle2, HelpCircle, Info, ShieldAlert } from "lucide-react";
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
  buildPairwiseComparison,
  type SideComparisonSnapshot,
} from "@/lib/compare";
import type { FormattedNutritionRow, FormattedScoringSummary } from "@/lib/formatters";
import type { ProductRouteViewModel } from "@/lib/product-view";

interface ProductComparisonViewProps {
  left: ProductRouteViewModel | null;
  right: ProductRouteViewModel | null;
}

function renderCellValue(row: FormattedNutritionRow | null): string {
  if (!row) {
    return "Not reported";
  }
  if (row.isAvailable && row.value !== null) {
    return row.unit ? `${row.value} ${row.unit}` : row.value;
  }
  if (row.isConflicting && row.reportedValue !== null) {
    return `Conflicting (${row.reportedValue}${row.unit ? ` ${row.unit}` : ""})`;
  }
  return row.unavailableLabel ?? row.stateLabel;
}

function ScoringPillSummary({ scoring }: { scoring: FormattedScoringSummary }) {
  if (scoring.status === "unavailable") {
    return <Badge variant="secondary">Score unavailable</Badge>;
  }
  if (scoring.status === "withheld") {
    return (
      <Badge variant="warning" title={scoring.withholding?.description}>
        Withheld ({scoring.withholding?.code ?? "unknown"})
      </Badge>
    );
  }
  return (
    <Badge variant="success" className="font-mono">
      {scoring.scoreHeadline} · {scoring.gradeHeadline}
    </Badge>
  );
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
      <Card className="min-w-0 border-dashed bg-muted/15">
        <CardHeader className="min-w-0">
          <CardTitle className="text-base">{slotLabel}</CardTitle>
          <CardDescription>
            No barcode entered for {slotLabel.toLowerCase()} yet.
          </CardDescription>
        </CardHeader>
      </Card>
    );
  }

  if (view.kind === "error") {
    return (
      <Card className="min-w-0 border-destructive/30 bg-destructive/5">
        <CardHeader className="min-w-0">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <CardTitle className="text-base">{slotLabel}</CardTitle>
            <Badge variant="destructive" className="font-mono wrap-anywhere">
              {view.presentation.code}
            </Badge>
          </div>
          <CardDescription className="wrap-anywhere text-destructive">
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
  const displayName = product.identity.name?.trim() || "Unnamed food product";
  const displayBrand = product.identity.brand?.trim() || "Brand not reported";

  return (
    <Card className="min-w-0">
      <CardHeader className="min-w-0 space-y-2">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span className="text-xs font-medium text-muted-foreground">{slotLabel}</span>
          <Badge variant="outline" className="font-mono wrap-anywhere">
            {product.barcode}
          </Badge>
        </div>
        <CardTitle className="text-base wrap-anywhere">{displayName}</CardTitle>
        <CardDescription className="wrap-anywhere">{displayBrand}</CardDescription>
      </CardHeader>
      <CardContent className="flex flex-wrap items-center justify-between gap-3 pt-0">
        {product.provenance.freshness_warning && (
          <Badge variant="warning">Stale cache</Badge>
        )}
        <Link
          href={`/product/${encodeURIComponent(product.barcode)}`}
          className={buttonVariants({ variant: "outline", size: "sm" })}
        >
          View full report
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
    <div className="min-w-0 space-y-2 rounded-xl border border-border bg-muted/20 p-3.5 text-xs">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="font-semibold text-foreground">{label}</p>
        <Badge variant="outline" className="font-mono">
          {side.dataQuality.sourceCompletenessPercentLabel ?? "Completeness N/A"}
        </Badge>
      </div>
      <div className="min-w-0 space-y-1 text-muted-foreground wrap-anywhere">
        <p>
          <strong className="text-foreground">Contains:</strong>{" "}
          {side.allergens.contains.length > 0
            ? side.allergens.contains.map((a) => a.allergenName).join(", ")
            : "None listed"}
        </p>
        <p>
          <strong className="text-foreground">May contain:</strong>{" "}
          {side.allergens.mayContain.length > 0
            ? side.allergens.mayContain.map((a) => a.allergenName).join(", ")
            : side.allergens.isSafeToTreatAsFreeFrom
              ? "None declared"
              : "Not reported / unconfirmed"}
        </p>
        <p>
          <strong className="text-foreground">Status notice:</strong>{" "}
          {side.allergens.hasAnyUnknown || side.allergens.hasUnknownFallback
            ? "Contains unknown allergen fields — not verified allergen-free."
            : side.allergens.isSafeToTreatAsFreeFrom
              ? "Manufacturer declared free-from entries only."
              : side.allergens.mayContain.length === 0
                ? "Trace disclosures missing — do not assume free from cross-contact traces."
                : "Review full product report before dietary reliance."}
        </p>
        {side.allergens.conflicts.length > 0 && (
          <p className="font-medium text-destructive">
            Allergen conflicts present ({side.allergens.conflicts.length}).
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
      <div className="grid gap-4 md:grid-cols-2">
        <SideSummarySlot slotLabel="Product A" view={left} />
        <SideSummarySlot slotLabel="Product B" view={right} />
      </div>

      {comparison === null && (left !== null || right !== null) && (
        <div
          role="status"
          className="flex items-start gap-2.5 rounded-xl border border-border bg-muted/25 px-4 py-3 text-xs text-muted-foreground"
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
              className="flex items-start gap-2.5 rounded-xl border border-border bg-muted/25 px-4 py-3 text-xs text-foreground"
            >
              <Info className="mt-0.5 size-4 shrink-0 text-muted-foreground" aria-hidden="true" />
              <p>
                Both barcodes resolve to the same normalized product (GTIN-14{" "}
                <span className="font-mono">{comparison.left.product.gtin14}</span>).
              </p>
            </div>
          )}

          {comparison.hasBasisMismatch && comparison.basisMismatchReason && (
            <div
              role="alert"
              className="flex items-start gap-2.5 rounded-xl border border-amber-600/35 bg-amber-500/10 px-4 py-3 text-sm text-foreground"
            >
              <AlertTriangle className="mt-0.5 size-4 shrink-0 text-amber-700" aria-hidden="true" />
              <div>
                <p className="font-semibold">Measurement basis mismatch</p>
                <p className="mt-0.5 text-xs leading-relaxed text-muted-foreground">
                  {comparison.basisMismatchReason}
                </p>
              </div>
            </div>
          )}

          <Card className="min-w-0">
            <CardHeader className="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between">
              <div className="space-y-1">
                <CardTitle className="text-base">Scoring Summary Comparison</CardTitle>
                <CardDescription>
                  Provisional quality-gated scores are never interpolated across withheld states or incompatible bases.
                </CardDescription>
              </div>
              <Link
                href="/about/scoring"
                className="inline-flex items-center gap-1 text-xs font-medium text-muted-foreground underline underline-offset-4 hover:text-foreground"
              >
                <HelpCircle className="size-3.5" aria-hidden="true" />
                Methodology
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
                    className="min-w-0 space-y-2 rounded-xl border border-border bg-muted/20 p-3.5"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="text-xs font-semibold text-muted-foreground">
                        {title}
                      </span>
                      <ScoringPillSummary scoring={side.scoring} />
                    </div>
                    <p className="wrap-anywhere text-xs text-muted-foreground">
                      {side.scoring.status === "withheld" && side.scoring.withholding
                        ? side.scoring.withholding.description
                        : side.scoring.status === "unavailable"
                          ? side.scoring.unavailableReasonNotice
                          : side.scoring.profileLabel ?? "Active scoring profile"}
                    </p>
                  </div>
                ))}
              </div>

              {!comparison.hasBasisMismatch && comparison.scoresDirectlyComparable ? (
                <div className="flex items-center gap-2 text-xs text-emerald-800 dark:text-emerald-300">
                  <CheckCircle2 className="size-4 shrink-0" aria-hidden="true" />
                  <span>
                    Both items share a compatible measurement basis ({comparison.left.scoring.basisLabel}) and pass scoring quality gates.
                  </span>
                </div>
              ) : (
                <div className="flex items-center gap-2 text-xs text-muted-foreground">
                  <ShieldAlert className="size-4 shrink-0" aria-hidden="true" />
                  <span>
                    Direct score comparison is unavailable when bases differ or either product is withheld/unscored.
                  </span>
                </div>
              )}

              {(comparison.left.scoring.disclaimer || comparison.right.scoring.disclaimer) && (
                <p className="border-t border-border pt-3 text-[11px] leading-relaxed text-muted-foreground">
                  {comparison.left.scoring.disclaimer ?? comparison.right.scoring.disclaimer}
                </p>
              )}
            </CardContent>
          </Card>

          <Card className="min-w-0">
            <CardHeader>
              <CardTitle className="text-base">Side-by-Side Nutrition Matrix</CardTitle>
              <CardDescription>
                Exact reported Decimal strings preserved; zero values remain distinct from unknown or conflicting entries.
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
                  <tbody className="divide-y divide-border">
                    {comparison.nutritionRows.map((row) => (
                      <tr key={row.nutrientKey}>
                        <td className="py-2.5 pr-4 font-medium text-foreground">
                          {row.label}
                        </td>
                        <td className="px-4 py-2.5 font-mono text-xs text-foreground">
                          {renderCellValue(row.left)}
                        </td>
                        <td className="pl-4 py-2.5 font-mono text-xs text-foreground">
                          {renderCellValue(row.right)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              {/* Mobile stacked rows (no horizontal overflow at 375px) */}
              <div className="divide-y divide-border md:hidden">
                {comparison.nutritionRows.map((row) => (
                  <div key={row.nutrientKey} className="space-y-1.5 px-4 py-3 text-xs">
                    <p className="font-semibold text-foreground">{row.label}</p>
                    <div className="grid grid-cols-2 gap-3">
                      <div className="min-w-0">
                        <span className="block text-[11px] text-muted-foreground">
                          A ({comparison.left.primaryBasis ?? "N/A"})
                        </span>
                        <span className="font-mono wrap-anywhere text-foreground">
                          {renderCellValue(row.left)}
                        </span>
                      </div>
                      <div className="min-w-0">
                        <span className="block text-[11px] text-muted-foreground">
                          B ({comparison.right.primaryBasis ?? "N/A"})
                        </span>
                        <span className="font-mono wrap-anywhere text-foreground">
                          {renderCellValue(row.right)}
                        </span>
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            </CardContent>
          </Card>

          <Card className="min-w-0">
            <CardHeader>
              <CardTitle className="text-base">Allergens &amp; Source Completeness</CardTitle>
              <CardDescription className="wrap-anywhere">
                {comparison.left.dataQuality.sourceCompletenessNotice}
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
