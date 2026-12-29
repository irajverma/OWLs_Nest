"use client";

import { useState } from "react";
import { AlertTriangle, Info, Scale } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { SegmentedControl, type SegmentedOption } from "@/components/ui/segmented-control";
import { DisclosureSection } from "@/components/ui/disclosure";
import {
  formatDisplayDecimal,
  formatNutrientLabel,
  formatNutritionStatusBadge,
  type FormattedNutritionRow,
} from "@/lib/formatters";
import { buildNutritionBasisSections } from "@/lib/product-view";
import type {
  NutritionBasis,
  ProductIdentityResponse,
  ProductNutritionResponse,
  ProductScoringResponse,
} from "@/lib/types";

interface NutritionSectionProps {
  nutrition: ProductNutritionResponse;
  identity: ProductIdentityResponse;
  scoring?: ProductScoringResponse | null;
}

type BasisTabValue = NutritionBasis | "all";

function getMicroBarPercent(
  row: FormattedNutritionRow,
  basis: NutritionBasis
): number | null {
  if (basis !== "100g" && basis !== "100ml") {
    return null;
  }
  if (!row.isAvailable || row.value === null) {
    return null;
  }
  const n = Number(row.value);
  if (!Number.isFinite(n) || n <= 0) {
    return null;
  }
  if (row.unit === "g" && n >= 3 && n <= 100) {
    return Math.min(100, Math.round(n));
  }
  if (row.unit === "kcal" && n >= 27 && n <= 900) {
    return Math.min(100, Math.round((n / 900) * 100));
  }
  return null;
}

function renderNormalizedValueCell(
  row: FormattedNutritionRow,
  basis: NutritionBasis
) {
  if (row.isAvailable && row.value !== null) {
    const cleanValue = formatDisplayDecimal(row.value) ?? row.value;
    const barPct = getMicroBarPercent(row, basis);
    return (
      <div className="space-y-1.5">
        <div className="flex flex-wrap items-baseline gap-2">
          <span className="font-mono text-sm font-semibold tabular-nums text-foreground">
            {cleanValue}
            {row.unit ? ` ${row.unit}` : ""}
          </span>
          {row.isZero && (
            <Badge variant="outline" className="text-[11px]">
              Declared 0
            </Badge>
          )}
        </div>
        {barPct !== null && (
          <div
            aria-hidden="true"
            className="h-1.5 w-28 overflow-hidden rounded-full bg-muted"
          >
            <div
              className="h-full rounded-full bg-primary/70"
              style={{ width: `${barPct}%` }}
            />
          </div>
        )}
      </div>
    );
  }

  if (row.isConflicting) {
    const reported = row.reportedValue
      ? formatDisplayDecimal(row.reportedValue) ?? row.reportedValue
      : null;
    return (
      <div className="space-y-0.5">
        <p className="text-sm font-semibold text-warning-fg">
          Conflicting information
        </p>
        {reported !== null && (
          <p className="font-mono text-xs tabular-nums text-muted-foreground">
            Reported: {reported}
            {row.unit ? ` ${row.unit}` : ""}
          </p>
        )}
      </div>
    );
  }

  if (row.isInvalid) {
    return (
      <span className="text-sm font-semibold text-danger-fg">
        Not accepted
      </span>
    );
  }

  return (
    <span className="text-sm italic text-muted-foreground">
      {row.consumerUnavailableLabel ?? "Information unavailable"}
    </span>
  );
}

function renderSimpleNote(row: FormattedNutritionRow) {
  const issueText = row.issueLabel ?? row.issue;
  if (issueText) {
    return (
      <p className="flex items-start gap-1.5 text-xs font-medium text-warning-fg wrap-anywhere">
        <AlertTriangle className="mt-0.5 size-3.5 shrink-0" aria-hidden="true" />
        <span>{issueText}</span>
      </p>
    );
  }
  if (row.valueOrigin === "derived") {
    return <span className="text-xs text-muted-foreground">Calculated</span>;
  }
  if (row.isZero) {
    return <span className="text-xs text-muted-foreground">Declared 0</span>;
  }
  if (row.isMissingOrUnavailable) {
    return (
      <span className="text-xs text-muted-foreground">
        Information unavailable
      </span>
    );
  }
  return <span className="text-xs text-muted-foreground">—</span>;
}

export function NutritionSection({
  nutrition,
  identity,
  scoring = null,
}: NutritionSectionProps) {
  const sections = buildNutritionBasisSections(nutrition);
  const statusBadge = formatNutritionStatusBadge(scoring);

  const defaultBasis: BasisTabValue =
    scoring?.basis && sections.some((s) => s.basis === scoring.basis)
      ? scoring.basis
      : (sections[0]?.basis ?? "all");

  const [selectedTab, setSelectedTab] = useState<BasisTabValue>(defaultBasis);

  const tabOptions: SegmentedOption<BasisTabValue>[] =
    sections.length > 1
      ? [
          ...sections.map((section) => ({
            value: section.basis as BasisTabValue,
            label: section.basisLabel,
            badge: section.rows.length,
          })),
          {
            value: "all" as const,
            label: "All bases",
          },
        ]
      : [];

  const visibleSections =
    selectedTab === "all" || sections.length <= 1
      ? sections
      : sections.filter((section) => section.basis === selectedTab);

  return (
    <section id="nutrition" aria-labelledby="nutrition-heading">
      <Card className="min-w-0">
        <CardHeader className="space-y-2">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <Scale className="size-4 text-primary" aria-hidden="true" />
              <CardTitle id="nutrition-heading">Nutrition overview</CardTitle>
            </div>
            <Badge variant={statusBadge.variant}>{statusBadge.label}</Badge>
          </div>

          <CardDescription>
            Full nutrition numbers per 100 g, 100 ml, or serving. Missing facts are
            clearly marked as information unavailable.
          </CardDescription>
        </CardHeader>

        <CardContent className="space-y-4">
          <DisclosureSection
            title="View full nutrition details"
            subtitle="Complete nutrition facts across available serving sizes"
            defaultOpen={scoring === null || !scoring.scoreable}
          >
            <div className="space-y-5 pt-1">
              {tabOptions.length > 0 && (
                <SegmentedControl
                  value={selectedTab}
                  onValueChange={setSelectedTab}
                  options={tabOptions}
                  ariaLabel="Nutrition measurement basis"
                />
              )}

              {sections.length === 0 ? (
            <div className="rounded-xl border border-border bg-surface-subtle p-4 text-sm text-muted-foreground">
              No nutrition facts or nutrient-basis records were reported for this
              product. Missing nutrition values should not be treated as zero.
            </div>
          ) : (
            visibleSections.map((section) => (
              <section
                key={section.basis}
                aria-label={section.basisLabel}
                className="space-y-3 rounded-2xl border border-border bg-surface-subtle/40 p-3.5 sm:p-4"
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
                  <>
                    {/* Desktop & tablet precision table */}
                    <div className="hidden overflow-x-auto md:block">
                      <table className="w-full border-collapse text-left text-sm">
                        <thead>
                          <tr className="border-b border-border text-xs font-medium text-muted-foreground">
                            <th className="py-2 pr-4">Nutrient</th>
                            <th className="py-2 pr-4">Amount</th>
                            <th className="py-2">Notes</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-border/70">
                          {section.rows.map((row) => (
                            <tr
                              key={`${section.basis}:${row.nutrientKey}`}
                              className="hover:bg-card/80"
                            >
                              <td className="py-2.5 pr-4 align-top font-medium text-foreground">
                                {row.label}
                              </td>
                              <td className="py-2.5 pr-4 align-top">
                                {renderNormalizedValueCell(row, section.basis)}
                              </td>
                              <td className="py-2.5 align-top">
                                {renderSimpleNote(row)}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>

                    {/* Mobile zero-overflow stacked rows */}
                    <div className="divide-y divide-border rounded-xl border border-border bg-card md:hidden">
                      {section.rows.map((row) => (
                        <div
                          key={`${section.basis}:${row.nutrientKey}`}
                          className="space-y-1.5 p-3 text-xs"
                        >
                          <div className="flex items-start justify-between gap-3">
                            <span className="font-semibold text-foreground wrap-anywhere">
                              {row.label}
                            </span>
                            <div className="shrink-0 text-right">
                              {renderNormalizedValueCell(row, section.basis)}
                            </div>
                          </div>

                          {renderSimpleNote(row)}
                        </div>
                      ))}
                    </div>
                  </>
                ) : (
                  <p className="text-sm text-muted-foreground">
                    No nutrient readings were available for {section.basisLabel.toLowerCase()}.
                  </p>
                )}

                {section.missingKeys.length > 0 && (
                  <div className="flex items-start gap-2 rounded-xl border border-border bg-card px-3 py-2.5 text-xs text-muted-foreground">
                    <Info className="mt-0.5 size-3.5 shrink-0" aria-hidden="true" />
                    <div className="wrap-anywhere">
                      <span className="font-medium text-foreground">
                        Information unavailable ({section.basisLabel}):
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
            </div>
          </DisclosureSection>
        </CardContent>
      </Card>
    </section>
  );
}
