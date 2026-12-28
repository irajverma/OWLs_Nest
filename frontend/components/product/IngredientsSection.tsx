import { ListTree } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { DisclosureSection } from "@/components/ui/disclosure";
import { formatDisplayDecimal, formatIngredients, isDecimalZeroString, type FormattedIngredientNode, type FormattedIngredientStatement } from "@/lib/formatters";
import type { ProductIngredientResponse } from "@/lib/types";

interface IngredientsSectionProps {
  ingredients: readonly ProductIngredientResponse[];
}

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
  if (statement.isUnknown || statement.parseStatus === "not_declared") {
    return (
      <p className="text-xs text-muted-foreground">
        Ingredient details weren&apos;t listed for this product yet.
      </p>
    );
  }

  if (statement.isUnparseable || statement.hasQualityWarnings) {
    return (
      <p className="text-xs text-muted-foreground">
        Shown directly from the package ingredient list; check the original pack for exact percentages.
      </p>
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
            Ingredients listed on the product label.
          </CardDescription>
        </CardHeader>

        <CardContent className="space-y-4">
          {statements.length === 0 ? (
            <div className="rounded-xl border border-border bg-surface-subtle p-4 text-sm text-muted-foreground">
              Ingredient information isn&apos;t available for this product yet.
            </div>
          ) : (
            statements.map((statement, idx) => {
              const totalNodes = countTotalNodes(statement.nodes);

              return (
                <div
                  key={`${statement.language}-${statement.parseStatus}-${idx}`}
                  className="space-y-3 rounded-2xl border border-border bg-surface-subtle/50 p-4"
                >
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

                  <StatementNotice statement={statement} />

                  {statement.hasStructuredTree && statement.nodes.length > 0 && (
                    <DisclosureSection
                      defaultOpen={false}
                      title="View ingredient breakdown"
                      subtitle="Item-by-item list from Open Food Facts"
                      badge={
                        <Badge variant="outline" className="font-mono tabular-nums">
                          {totalNodes} items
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
