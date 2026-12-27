import { AlertCircle, ListTree } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import {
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
    return {
      label: contradictory
        ? `Declared: ${node.percent}% (conflicting)`
        : `Declared: ${node.percent}%`,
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
    return {
      label: `Est. ~${node.percentEstimate}%`,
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
          ? "space-y-2"
          : "mt-2 space-y-1.5 border-l-2 border-border pl-4"
      }
    >
      {nodes.map((node, index) => {
        const label = node.text?.trim() || node.id || "Unnamed ingredient";
        const pctBadge = formatPercentageBadge(node);

        return (
          <li
            key={`${depth}-${node.position}-${node.id ?? index}`}
            className={
              depth === 0
                ? "rounded-lg border border-border bg-background px-3 py-2 text-sm"
                : "text-sm text-foreground"
            }
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-wrap items-baseline gap-2">
                <span className="font-mono text-xs text-muted-foreground">
                  {node.position}.
                </span>
                <span className="font-medium text-foreground wrap-anywhere">{label}</span>
                {node.isInTaxonomy === false && (
                  <Badge variant="warning" className="text-[11px]">
                    Unrecognized
                  </Badge>
                )}
              </div>

              <div className="flex flex-wrap items-center gap-1.5">
                {node.quantity && (
                  <Badge variant="outline" className="font-mono tabular-nums">
                    Code / Qty: {node.quantity}
                  </Badge>
                )}
                {pctBadge && (
                  <Badge
                    variant={pctBadge.variant}
                    className="font-mono tabular-nums"
                  >
                    {pctBadge.label}
                  </Badge>
                )}
                {node.vegan && (
                  <Badge variant="secondary">Vegan: {node.vegan}</Badge>
                )}
                {node.vegetarian && (
                  <Badge variant="secondary">Vegetarian: {node.vegetarian}</Badge>
                )}
                {node.fromPalmOil && (
                  <Badge variant="outline">Palm oil: {node.fromPalmOil}</Badge>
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
      <div className="flex items-start gap-2 rounded-lg border border-amber-600/30 bg-amber-500/10 px-3 py-2 text-xs text-amber-950">
        <AlertCircle className="mt-0.5 size-3.5 shrink-0 text-amber-700" aria-hidden="true" />
        <span>
          Structured ingredient data could not be parsed cleanly. Review the raw
          text below and confirm against the package label.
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
      <div className="flex items-start gap-2 rounded-lg border border-amber-600/30 bg-amber-500/10 px-3 py-2 text-xs text-amber-950">
        <AlertCircle className="mt-0.5 size-3.5 shrink-0 text-amber-700" aria-hidden="true" />
        <div className="space-y-1">
          <p className="font-semibold">Unverified structured ingredient tree</p>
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
    <Card className="min-w-0">
      <CardHeader>
        <div className="flex items-center gap-2">
          <ListTree className="size-4 text-muted-foreground" aria-hidden="true" />
          <CardTitle>Ingredients</CardTitle>
        </div>
        <CardDescription>
          Preserves original Open Food Facts ingredient text alongside parsed
          sub-ingredients when structured nodes are present.
        </CardDescription>
      </CardHeader>

      <CardContent className="space-y-4">
        {statements.length === 0 ? (
          <div className="rounded-xl border border-border bg-muted/25 p-4 text-sm text-muted-foreground">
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
            return (
              <div
                key={`${statement.language}-${statement.parseStatus}-${idx}`}
                className="space-y-3 rounded-xl border border-border bg-muted/15 p-4"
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
                  <div className="space-y-1 rounded-lg border border-border bg-background p-3">
                    <p className="text-xs font-medium text-muted-foreground">
                      Original ingredient statement
                    </p>
                    <p className="text-sm leading-relaxed text-foreground wrap-anywhere">
                      {statement.rawText}
                    </p>
                  </div>
                )}

                {statement.hasStructuredTree && statement.nodes.length > 0 && (
                  <div className="space-y-2">
                    <p className="text-xs font-medium text-muted-foreground">
                      Parsed ingredient hierarchy ({statement.nodes.length} top-level
                      {statement.nodes.length === 1 ? " item" : " items"})
                    </p>
                    <IngredientTree nodes={statement.nodes} />
                  </div>
                )}
              </div>
            );
          })
        )}
      </CardContent>
    </Card>
  );
}
