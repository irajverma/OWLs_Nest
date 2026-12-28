import { AlertCircle, ListTree } from "lucide-react";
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
  formatDisplayDecimal,
  formatIngredients,
  isDecimalZeroString,
  type FormattedIngredientNode,
  type FormattedIngredientStatement,
} from "@/lib/formatters";
import type { IngredientParseStatus, ProductIngredientResponse } from "@/lib/types";

interface IngredientsSectionProps {
  ingredients: readonly ProductIngredientResponse[];
}

const PARSE_STATUS_BADGES: Readonly<
  Record<
    IngredientParseStatus,
    { label: string; variant: "success" | "secondary" | "warning" | "outline" }
  >
> = {
  parsed: { label: "Structured tree", variant: "success" },
  raw_only: { label: "Raw text only", variant: "secondary" },
  unparseable: { label: "Unparseable structure", variant: "warning" },
  not_declared: { label: "Not declared", variant: "outline" },
  unknown: { label: "Unknown", variant: "outline" },
};

interface PercentageBadgeInfo {
  label: string;
  variant: "secondary" | "outline" | "warning";
}

function formatPercentageBadge(
  node: FormattedIngredientNode
): PercentageBadgeInfo | null {
  const contradictory =
    node.hasPercentConflict || node.hasContradictorySiblingGroup;

  if (node.percent !== null) {
    const clean = formatDisplayDecimal(node.percent) ?? node.percent;
    return {
      label: contradictory
        ? `Declared: ${clean}% (conflicting)`
        : `Declared: ${clean}%`,
      variant: contradictory ? "warning" : "secondary",
    };
  }
  if (
    node.percentEstimate !== null &&
    !isDecimalZeroString(node.percentEstimate)
  ) {
    if (contradictory) {
      return null;
    }
    const clean = formatDisplayDecimal(node.percentEstimate) ?? node.percentEstimate;
    return {
      label: `Est. ~${clean}%`,
      variant: "outline",
    };
  }
  if (!contradictory && (node.percentMin !== null || node.percentMax !== null)) {
    if (node.percentMin !== null && node.percentMax !== null) {
      return {
        label: `Est. ${node.percentMin}%–${node.percentMax}%`,
        variant: "outline",
      };
    }
    return {
      label:
        node.percentMin !== null
          ? `Est. >= ${node.percentMin}%`
          : `Est. <= ${node.percentMax}%`,
      variant: "outline",
    };
  }
  return null;
}

function countTotalNodes(nodes: readonly FormattedIngredientNode[]): number {
  let count = 0;
  for (const node of nodes) {
    count += 1;
    if (node.subIngredients.length > 0) {
      count += countTotalNodes(node.subIngredients);
    }
  }
  return count;
}

function IngredientTree({
  nodes,
  depth = 0,
}: {
  nodes: readonly FormattedIngredientNode[];
  depth?: number;
}) {
  return (
    <ol
      className={
        depth === 0
          ? "divide-y divide-border/70 rounded-xl border border-border bg-card"
          : "mt-2 space-y-1.5 border-l-2 border-border/80 pl-3.5"
      }
    >
      {nodes.map((node, index) => {
        const label = node.text?.trim() || node.id || "Unnamed ingredient";
        const pctBadge = formatPercentageBadge(node);

        return (
          <li
            key={`${depth}-${node.position}-${node.id ?? index}`}
            className={depth === 0 ? "px-3.5 py-2.5 text-sm" : "text-xs sm:text-sm text-foreground"}
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex min-w-0 flex-wrap items-baseline gap-2">
                <span className="font-mono text-xs text-muted-foreground tabular-nums">
                  {node.position}.
                </span>
                <span className="font-medium text-foreground wrap-anywhere">
                  {label}
                </span>
                {node.isInTaxonomy === false && (
                  <Badge variant="warning" className="text-[11px]">
                    Unrecognized
                  </Badge>
                )}
              </div>

              <div className="flex flex-wrap items-center gap-1.5">
                {node.quantity && (
                  <Badge variant="outline" className="font-mono text-[11px] tabular-nums">
                    Code / Qty: {node.quantity}
                  </Badge>
                )}
                {pctBadge && (
                  <Badge
                    variant={pctBadge.variant}
                    className="font-mono text-[11px] tabular-nums"
                  >
                    {pctBadge.label}
                  </Badge>
                )}
                {node.vegan && (
                  <span className="text-[11px] text-muted-foreground">
                    Vegan: {node.vegan}
                  </span>
                )}
                {node.vegetarian && (
                  <span className="text-[11px] text-muted-foreground">
                    · Veg: {node.vegetarian}
                  </span>
                )}
                {node.fromPalmOil && node.fromPalmOil !== "no" && (
                  <Badge variant="outline" className="text-[11px]">
                    Palm oil: {node.fromPalmOil}
                  </Badge>
                )}
              </div>
            </div>

            {node.subIngredients.length > 0 && (
              <IngredientTree nodes={node.subIngredients} depth={depth + 1} />
            )}
          </li>
        );
      })}
    </ol>
  );
}

function StatementNotice({
  statement,
}: {
  statement: FormattedIngredientStatement;
}) {
  if (statement.isRawOnly) {
    return (
      <p className="text-xs text-muted-foreground">
        Only raw ingredient text was available; OWL&apos;s Nest preserves the
        original statement instead of guessing ingredient splits.
      </p>
    );
  }
  if (statement.isUnparseable) {
    return (
      <div className="flex items-start gap-2 rounded-xl border border-warning-border bg-warning-bg px-3.5 py-2.5 text-xs text-warning-fg">
        <AlertCircle className="mt-0.5 size-3.5 shrink-0" aria-hidden="true" />
        <span className="text-foreground/90">
          Structured ingredient data could not be parsed cleanly. Review the
          original statement below and confirm against the package label.
        </span>
      </div>
    );
  }
  if (statement.isUnknown || statement.parseStatus === "not_declared") {
    return (
      <p className="text-xs text-muted-foreground">
        {statement.parseStatus === "not_declared"
          ? "Ingredient statement was marked not declared in the upstream record."
          : "Ingredient information was missing or could not be determined from the upstream record."}
      </p>
    );
  }

  const qualityNotes: string[] = [];
  if (statement.hasContaminatedNodes) {
    qualityNotes.push(
      "Upstream ingredient hierarchy includes non-ingredient packaging, distributor, or malformed tokens; rank-based percentage estimates are withheld—refer to the Original ingredient statement."
    );
  } else if (statement.hasUnrecognizedNodes) {
    qualityNotes.push(
      "Some items are unrecognized by Open Food Facts (such as pack text, OCR noise, or merged ingredients) and are preserved verbatim."
    );
  }
  if (statement.hasPercentContradiction) {
    qualityNotes.push(
      "Upstream ingredient percentages or estimates conflict or exceed 100%; synthetic estimates at conflicting levels are withheld."
    );
  }

  if (qualityNotes.length > 0 && statement.hasStructuredTree) {
    return (
      <div className="flex items-start gap-2 rounded-xl border border-warning-border bg-warning-bg px-3.5 py-2.5 text-xs text-warning-fg">
        <AlertCircle className="mt-0.5 size-3.5 shrink-0" aria-hidden="true" />
        <div className="space-y-1 text-foreground/90">
          <p className="font-semibold text-foreground">
            Unverified structured ingredient tree
          </p>
          {qualityNotes.map((note) => (
            <p key={note}>{note}</p>
          ))}
        </div>
      </div>
    );
  }
  return null;
}

export function IngredientsSection({ ingredients }: IngredientsSectionProps) {
  const statements = formatIngredients(ingredients);

  return (
    <section id="ingredients" aria-labelledby="ingredients-heading">
      <Card className="min-w-0">
        <CardHeader>
          <div className="flex items-center gap-2">
            <ListTree className="size-4 text-primary" aria-hidden="true" />
            <CardTitle id="ingredients-heading">Ingredients</CardTitle>
          </div>
          <CardDescription>
            Preserves the original Open Food Facts ingredient statement alongside
            parsed sub-ingredients when structured nodes are present.
          </CardDescription>
        </CardHeader>

        <CardContent className="space-y-4">
          {statements.length === 0 ? (
            <div className="rounded-xl border border-border bg-surface-subtle p-4 text-sm text-muted-foreground">
              Ingredient information was not reported for this product.
            </div>
          ) : (
            statements.map((statement, idx) => {
              const badge =
                statement.parseStatus === "parsed" && statement.hasQualityWarnings
                  ? {
                      label: "Structured tree (unverified quality)",
                      variant: "warning" as const,
                    }
                  : PARSE_STATUS_BADGES[statement.parseStatus];

              const totalNodes = countTotalNodes(statement.nodes);
              const collapseTreeByDefault =
                statement.hasContaminatedNodes || totalNodes > 10;

              return (
                <div
                  key={`${statement.language}-${statement.parseStatus}-${idx}`}
                  className="space-y-3 rounded-2xl border border-border bg-surface-subtle/50 p-4"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-2">
                      <Badge variant={badge.variant}>{badge.label}</Badge>
                      <Badge variant="outline" className="font-mono uppercase">
                        {statement.language === "und"
                          ? "Lang: Undetermined"
                          : `Lang: ${statement.language}`}
                      </Badge>
                    </div>
                    <span className="text-xs text-muted-foreground">
                      Source: {statement.sourceName}
                    </span>
                  </div>

                  <StatementNotice statement={statement} />

                  {statement.rawText !== null &&
                    statement.rawText.trim() !== "" && (
                      <div className="space-y-1.5 rounded-xl border border-border border-l-3 border-l-primary/50 bg-card p-3.5">
                        <p className="text-[11px] font-semibold tracking-wide text-muted-foreground uppercase">
                          Original ingredient statement
                        </p>
                        <p className="text-sm leading-relaxed text-foreground wrap-anywhere">
                          {statement.rawText}
                        </p>
                      </div>
                    )}

                  {statement.hasStructuredTree && statement.nodes.length > 0 && (
                    <DisclosureSection
                      defaultOpen={!collapseTreeByDefault}
                      title="Parsed ingredient hierarchy"
                      subtitle={
                        collapseTreeByDefault
                          ? "Expanded view hidden by default due to verbose or noisy upstream parsing"
                          : "Structured breakdown extracted from Open Food Facts"
                      }
                      badge={
                        <Badge variant="outline" className="font-mono tabular-nums">
                          {statement.nodes.length} top-level · {totalNodes} total
                        </Badge>
                      }
                    >
                      <IngredientTree nodes={statement.nodes} />
                    </DisclosureSection>
                  )}
                </div>
              );
            })
          )}
        </CardContent>
      </Card>
    </section>
  );
}
