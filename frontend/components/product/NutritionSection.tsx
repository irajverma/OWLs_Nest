import { AlertTriangle, Info, Scale } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import {
  formatNutrientLabel,
  formatNutritionStatusBadge,
  type FormattedNutritionRow,
} from "@/lib/formatters";
import { buildNutritionBasisSections } from "@/lib/product-view";
import type {
  ProductIdentityResponse,
  ProductNutritionResponse,
  ProductScoringResponse,
} from "@/lib/types";

interface NutritionSectionProps {
  nutrition: ProductNutritionResponse;
  identity: ProductIdentityResponse;
  scoring?: ProductScoringResponse | null;
}

function getOriginBadgeVariant(
  origin: FormattedNutritionRow["valueOrigin"]
): "default" | "secondary" | "outline" {
  switch (origin) {
    case "declared":
      return "default";
    case "derived":
    case "inferred":
      return "secondary";
    case "none":
      return "outline";
  }
}

function getStateBadgeVariant(
  row: FormattedNutritionRow
): "success" | "warning" | "destructive" | "outline" {
  if (row.isAvailable) {
    return "success";
  }
  if (row.isConflicting) {
    return "warning";
  }
  if (row.isInvalid) {
    return "destructive";
  }
  return "outline";
}

function renderNormalizedValueCell(row: FormattedNutritionRow) {
  if (row.isAvailable && row.value !== null) {
    return (
      <div className="flex flex-wrap items-baseline gap-2">
        <span className="font-mono text-sm font-semibold tabular-nums text-foreground">
          {row.value}
          {row.unit ? ` ${row.unit}` : ""}
        </span>
        {row.isZero && (
          <Badge variant="outline" className="text-[11px]">
            Declared 0
          </Badge>
        )}
      </div>
    );
  }

  if (row.isConflicting) {
    return (
      <div className="space-y-0.5">
        <p className="text-sm font-medium text-amber-900">
          Withheld (conflict)
        </p>
        {row.reportedValue !== null && (
          <p className="font-mono text-xs tabular-nums text-muted-foreground">
            Reported: {row.reportedValue}
            {row.unit ? ` ${row.unit}` : ""}
          </p>
        )}
      </div>
    );
  }

  if (row.isInvalid) {
    return (
      <span className="text-sm font-medium text-destructive">
        Not accepted
      </span>
    );
  }

  return (
    <span className="text-sm italic text-muted-foreground">
      {row.unavailableLabel ?? "Unavailable"}
    </span>
  );
}

export function NutritionSection({
  nutrition,
  identity,
  scoring = null,
}: NutritionSectionProps) {
  const sections = buildNutritionBasisSections(nutrition);
  const statusBadge = formatNutritionStatusBadge(scoring);

  return (
    <Card className="min-w-0">
      <CardHeader>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <Scale className="size-4 text-muted-foreground" aria-hidden="true" />
            <CardTitle>Nutrition information</CardTitle>
          </div>
          <Badge variant={statusBadge.variant}>{statusBadge.label}</Badge>
        </div>
        <CardDescription>
          Normalized Open Food Facts values separated by measurement basis.
          Missing values remain explicitly unknown rather than zero, and
          conflicting readings are disclosed rather than silently replaced.
        </CardDescription>
      </CardHeader>

      <CardContent className="space-y-6">
        {sections.length === 0 ? (
          <div className="rounded-xl border border-border bg-muted/25 p-4 text-sm text-muted-foreground">
            No nutrition facts or nutrient-basis records were reported for this
            product. Missing nutrition values should not be treated as zero.
          </div>
        ) : (
          sections.map((section) => (
            <section
              key={section.basis}
              aria-label={section.basisLabel}
              className="space-y-3 rounded-xl border border-border bg-background p-4"
            >
              <div className="flex flex-wrap items-baseline justify-between gap-2 border-b border-border pb-2.5">
                <h3 className="text-base font-semibold text-foreground">
                  {section.basisLabel}
                </h3>
                {section.basis === "serving" && identity.serving_size_text && (
                  <span className="text-xs text-muted-foreground">
                    Declared serving size:{" "}
                    <span className="font-medium text-foreground">
                      {identity.serving_size_text}
                    </span>
                  </span>
                )}
              </div>

              {section.rows.length > 0 ? (
                <div className="overflow-x-auto">
                  <table className="w-full min-w-[540px] border-collapse text-left text-sm">
                    <thead>
                      <tr className="border-b border-border text-xs font-medium text-muted-foreground">
                        <th className="py-2 pr-4">Nutrient</th>
                        <th className="py-2 pr-4">Normalized value</th>
                        <th className="py-2 pr-4">State &amp; origin</th>
                        <th className="py-2">Source notes</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-border/70">
                      {section.rows.map((row) => (
                        <tr key={`${section.basis}:${row.nutrientKey}`}>
                          <td className="py-2.5 pr-4 font-medium text-foreground align-top">
                            {row.label}
                          </td>
                          <td className="py-2.5 pr-4 align-top">
                            {renderNormalizedValueCell(row)}
                          </td>
                          <td className="py-2.5 pr-4 align-top">
                            <div className="flex flex-wrap gap-1.5">
                              <Badge variant={getStateBadgeVariant(row)}>
                                {row.stateLabel}
                              </Badge>
                              <Badge variant={getOriginBadgeVariant(row.valueOrigin)}>
                                {row.originLabel}
                              </Badge>
                            </div>
                          </td>
                          <td className="py-2.5 text-xs text-muted-foreground align-top">
                            {(row.issueLabel ?? row.issue) && (
                              <p className="flex items-start gap-1 text-foreground">
                                <AlertTriangle
                                  className="mt-0.5 size-3.5 shrink-0 text-amber-700"
                                  aria-hidden="true"
                                />
                                <span>{row.issueLabel ?? row.issue}</span>
                              </p>
                            )}
                            {(row.rawSourceLabel !== null || row.rawValueText !== null) && (
                              <p className="font-mono">
                                {row.rawSourceLabel ??
                                  `Raw: ${row.rawValueText}${row.rawUnit ? ` ${row.rawUnit}` : ""}`}
                              </p>
                            )}
                            {!(row.issueLabel ?? row.issue) &&
                              row.rawSourceLabel === null &&
                              row.rawValueText === null && (
                                <span>{row.sourceName}</span>
                              )}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : (
                <p className="text-sm text-muted-foreground">
                  No nutrient readings were available for {section.basisLabel.toLowerCase()}.
                </p>
              )}

              {section.missingKeys.length > 0 && (
                <div className="flex items-start gap-2 rounded-lg border border-border bg-muted/30 px-3 py-2.5 text-xs text-muted-foreground">
                  <Info className="mt-0.5 size-3.5 shrink-0" aria-hidden="true" />
                  <div>
                    <span className="font-medium text-foreground">
                      Missing fields ({section.basisLabel}):
                    </span>{" "}
                    {section.missingKeys
                      .map((key) => formatNutrientLabel(key))
                      .join(", ")}
                  </div>
                </div>
              )}
            </section>
          ))
        )}
      </CardContent>
    </Card>
  );
}
