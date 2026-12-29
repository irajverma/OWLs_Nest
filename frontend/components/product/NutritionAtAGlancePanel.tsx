"use client";

import { useState } from "react";
import { AlertTriangle, ArrowDownRight, Scale } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { SegmentedControl, type SegmentedOption } from "@/components/ui/segmented-control";
import type {
  NutritionAtAGlanceViewModel,
  NutritionHighlightTile,
} from "@/lib/product-view";

interface NutritionAtAGlancePanelProps {
  glance: NutritionAtAGlanceViewModel;
}

type GlanceMode = "serving" | "per100";

function GlanceTile({ tile }: { tile: NutritionHighlightTile }) {
  const containerClass =
    tile.tone === "danger"
      ? "border-danger-border/80 bg-danger-bg/40"
      : tile.tone === "warning"
        ? "border-warning-border/80 bg-warning-bg/40"
        : "border-border/85 bg-card";

  const valueClass =
    tile.tone === "danger"
      ? "text-danger-fg font-sans text-xs font-bold"
      : tile.tone === "warning"
        ? "text-warning-fg font-sans text-xs font-bold"
        : tile.tone === "muted"
          ? "text-muted-foreground font-sans text-xs font-medium italic"
          : "text-foreground font-mono text-sm font-extrabold sm:text-[15px]";

  const displayValue =
    tile.tone === "muted" ? "Not listed" : tile.valueText;

  return (
    <div
      className={`flex min-w-0 flex-col justify-between gap-0.5 rounded-xl border px-2.5 py-2 ${containerClass}`}
    >
      <div className="flex items-center justify-between gap-1">
        <span className="text-[11px] font-semibold text-muted-foreground wrap-anywhere">
          {tile.label}
        </span>
        {tile.tone === "zero" && (
          <span className="shrink-0 rounded-full border border-border bg-surface-subtle px-1.5 py-0 text-[9px] font-semibold text-muted-foreground">
            0
          </span>
        )}
      </div>

      <div className="flex flex-wrap items-baseline justify-between gap-x-1.5">
        <span className={`tabular-nums wrap-anywhere ${valueClass}`}>
          {displayValue}
        </span>
        {tile.secondaryText && (
          <span className="font-mono text-[10px] text-muted-foreground tabular-nums">
            {tile.secondaryText}
          </span>
        )}
      </div>
    </div>
  );
}

export function NutritionAtAGlancePanel({ glance }: NutritionAtAGlancePanelProps) {
  const { servingPlan } = glance;
  const hasServingView =
    servingPlan.canCalculatePerServing && glance.perServingTiles.length > 0;
  const hasPer100View = glance.per100Tiles.length > 0;

  const [mode, setMode] = useState<GlanceMode>(
    hasServingView ? "serving" : "per100"
  );

  const activeMode: GlanceMode =
    mode === "serving" && hasServingView ? "serving" : "per100";

  const activeTiles =
    activeMode === "serving" ? glance.perServingTiles : glance.per100Tiles;

  const tabOptions: SegmentedOption<GlanceMode>[] = [];
  if (hasServingView) {
    tabOptions.push({
      value: "serving",
      label: servingPlan.packageSummary.isMultipack ? "1 packet" : "Per serving",
    });
  }
  if (hasPer100View && glance.per100BasisLabel) {
    tabOptions.push({
      value: "per100",
      label: glance.per100BasisLabel,
    });
  }

  return (
    <section
      aria-label="Nutrition at a Glance"
      className="flex min-w-0 flex-col gap-2.5 rounded-2xl border border-border bg-surface-subtle/60 p-3.5 sm:p-4"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-xs font-bold tracking-wider text-primary uppercase">
          Nutrition at a Glance
        </h2>
        {activeMode === "serving" ? (
          <Badge
            variant={
              servingPlan.source === "owl_estimated" ? "warning" : "secondary"
            }
            className="text-[10px]"
          >
            {servingPlan.source === "owl_estimated"
              ? "OWL Estimate"
              : "Label Serving"}
          </Badge>
        ) : glance.per100BasisLabel ? (
          <Badge variant="outline" className="text-[10px]">
            {glance.per100BasisLabel}
          </Badge>
        ) : null}
      </div>

      {tabOptions.length > 1 && (
        <SegmentedControl
          value={activeMode}
          onValueChange={setMode}
          options={tabOptions}
          ariaLabel="Nutrition at a glance measurement basis"
          className="w-fit"
        />
      )}

      {activeMode === "serving" && servingPlan.servingLabel && (
        <p className="flex items-start gap-1.5 text-[11px] leading-snug text-muted-foreground wrap-anywhere">
          <Scale className="mt-0.5 size-3.5 shrink-0 text-primary" aria-hidden="true" />
          <span>
            Showing{" "}
            <strong className="font-semibold text-foreground">
              {servingPlan.servingLabel}
            </strong>
            {servingPlan.servingsPerPackText
              ? ` · ${servingPlan.servingsPerPackText}`
              : ""}
            {servingPlan.source === "owl_estimated"
              ? " (estimated portion)"
              : ""}
          </span>
        </p>
      )}

      {!hasServingView && (
        <p className="text-[11px] leading-snug text-muted-foreground wrap-anywhere">
          {servingPlan.unavailableReason ??
            "Serving size information unavailable; showing per-100 nutrition."}
        </p>
      )}

      {glance.caffeineAlert && (
        <div
          role="note"
          className={`flex items-start gap-2 rounded-xl border px-2.5 py-2 text-[11px] ${
            glance.caffeineAlert.level === "high"
              ? "border-warning-border bg-warning-bg/70 text-warning-fg"
              : "border-border bg-card text-foreground"
          }`}
        >
          <AlertTriangle
            className="mt-0.5 size-3.5 shrink-0 text-warning-fg"
            aria-hidden="true"
          />
          <div className="min-w-0 space-y-0.5">
            <p className="font-bold wrap-anywhere">
              {glance.caffeineAlert.badgeLabel}
            </p>
            <p className="text-muted-foreground wrap-anywhere">
              {glance.caffeineAlert.detailText}
            </p>
          </div>
        </div>
      )}

      {activeTiles.length > 0 ? (
        <div className="grid grid-cols-2 gap-2">
          {activeTiles.map((tile) => (
            <GlanceTile key={`${activeMode}:${tile.key}`} tile={tile} />
          ))}
        </div>
      ) : (
        <div className="rounded-xl border border-border bg-card px-3 py-2.5 text-xs text-muted-foreground">
          No nutrition figures were reported for this product. Missing values are
          never treated as zero.
        </div>
      )}

      <div className="flex items-center justify-between gap-2 border-t border-border/70 pt-2 text-[11px]">
        <span className="text-muted-foreground wrap-anywhere">
          {hasServingView && activeMode === "serving" && glance.per100BasisLabel
            ? `Switch tab to compare ${glance.per100BasisLabel.toLowerCase()}`
            : "Missing figures are never zero"}
        </span>
        <a
          href="#nutrition"
          className="inline-flex shrink-0 items-center gap-1 font-semibold text-primary underline underline-offset-4 hover:opacity-80"
        >
          Full breakdown
          <ArrowDownRight className="size-3" aria-hidden="true" />
        </a>
      </div>
    </section>
  );
}
