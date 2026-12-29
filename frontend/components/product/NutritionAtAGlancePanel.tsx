"use client";

import { useState } from "react";
import { AlertTriangle, ArrowDownRight } from "lucide-react";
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

function compactTileLabel(key: string, label: string): string {
  if (key === "carbohydrates") return "Carbs";
  if (key === "saturated_fat") return "Sat. fat";
  return label;
}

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
          ? "text-muted-foreground font-sans text-[11px] font-medium italic"
          : "text-foreground font-mono text-sm font-extrabold";

  const displayValue =
    tile.tone === "muted" ? "Not listed" : tile.valueText;

  return (
    <div
      className={`flex min-w-0 flex-col justify-between gap-0.5 rounded-xl border px-2.5 py-1.5 ${containerClass}`}
    >
      <div className="flex items-center justify-between gap-1">
        <span className="truncate text-[10px] font-semibold text-muted-foreground wrap-anywhere">
          {compactTileLabel(tile.key, tile.label)}
        </span>
        {tile.tone === "zero" && (
          <span className="shrink-0 rounded-full border border-border bg-surface-subtle px-1 py-0 text-[9px] font-semibold text-muted-foreground">
            0
          </span>
        )}
      </div>

      <div className="min-w-0">
        <p className={`leading-tight tabular-nums wrap-anywhere ${valueClass}`}>
          {displayValue}
        </p>
        {tile.secondaryText && (
          <p className="font-mono text-[9px] leading-tight text-muted-foreground tabular-nums">
            {tile.secondaryText}
          </p>
        )}
      </div>
    </div>
  );
}

export function NutritionAtAGlancePanel({ glance }: NutritionAtAGlancePanelProps) {
  const { servingPlan, urgentHeaderNotices } = glance;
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

  const visibleUrgent = urgentHeaderNotices.slice(0, 2);
  const extraUrgentCount = Math.max(0, urgentHeaderNotices.length - visibleUrgent.length);
  const hasHighUrgent = visibleUrgent.some((n) => n.tone === "danger");

  return (
    <section
      aria-label="Nutrition at a Glance"
      className="flex min-w-0 flex-col gap-2 rounded-2xl border border-border bg-surface-subtle/60 p-3 sm:p-3.5"
    >
      {/* Top Row: Heading + Source Badge + Basis Toggle */}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex min-w-0 flex-wrap items-center gap-2">
          <h2 className="text-[11px] font-bold tracking-wider text-primary uppercase">
            Nutrition at a Glance
          </h2>
          {activeMode === "serving" ? (
            <Badge
              variant={
                servingPlan.source === "owl_estimated" ? "warning" : "secondary"
              }
              className="px-2 py-0 text-[10px]"
            >
              {servingPlan.source === "owl_estimated"
                ? "OWL Estimate"
                : "Label Serving"}
            </Badge>
          ) : glance.per100BasisLabel ? (
            <Badge variant="outline" className="px-2 py-0 text-[10px]">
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
            className="p-0.5 [&_button]:px-2.5 [&_button]:py-1 [&_button]:text-xs"
          />
        )}
      </div>

      {/* 4x2 Compact Symmetric Macro Grid (2x4 on mobile) */}
      {activeTiles.length > 0 ? (
        <div className="grid grid-cols-2 gap-1.5 sm:grid-cols-4 sm:gap-2">
          {activeTiles.map((tile) => (
            <GlanceTile key={`${activeMode}:${tile.key}`} tile={tile} />
          ))}
        </div>
      ) : (
        <div className="rounded-xl border border-border bg-card px-3 py-2 text-xs text-muted-foreground">
          No nutrition figures were reported for this product. Missing values are
          never treated as zero.
        </div>
      )}

      {/* Compact Attention / Footer Strip (Caffeine, Allergens, Trans fat, NNS) */}
      {visibleUrgent.length > 0 ? (
        <div
          role="note"
          className={`flex flex-wrap items-center justify-between gap-2 rounded-xl border px-2.5 py-1.5 text-[11px] ${
            hasHighUrgent
              ? "border-danger-border/80 bg-danger-bg/50 text-danger-fg"
              : "border-warning-border/80 bg-warning-bg/55 text-warning-fg"
          }`}
        >
          <div className="flex min-w-0 flex-wrap items-center gap-x-2 gap-y-1">
            <AlertTriangle className="size-3.5 shrink-0" aria-hidden="true" />
            {visibleUrgent.map((notice) => {
              const detail =
                activeMode === "serving"
                  ? notice.detailPerServing
                  : notice.detailPer100;
              return (
                <a
                  key={notice.id}
                  href={notice.href}
                  className="inline-flex min-w-0 flex-wrap items-baseline gap-1 font-bold underline-offset-2 hover:underline wrap-anywhere"
                >
                  <span>{notice.label}</span>
                  {detail && (
                    <span className="font-mono text-[10px] font-semibold">
                      ({detail})
                    </span>
                  )}
                </a>
              );
            })}
            {extraUrgentCount > 0 && (
              <a
                href="#verification-summary"
                className="text-[10px] font-semibold underline underline-offset-2"
              >
                +{extraUrgentCount} more
              </a>
            )}
          </div>

          <a
            href="#nutrition"
            className="inline-flex shrink-0 items-center gap-1 font-semibold text-primary underline underline-offset-4 hover:opacity-80"
          >
            Full breakdown
            <ArrowDownRight className="size-3" aria-hidden="true" />
          </a>
        </div>
      ) : (
        <div className="flex flex-wrap items-center justify-between gap-2 pt-0.5 text-[11px]">
          <span className="text-muted-foreground wrap-anywhere">
            {activeMode === "serving" && servingPlan.servingLabel
              ? `Showing ${servingPlan.servingLabel} · Missing never zero`
              : servingPlan.unavailableReason ??
                "Verified per-100 nutrition · Missing never zero"}
          </span>
          <a
            href="#nutrition"
            className="inline-flex shrink-0 items-center gap-1 font-semibold text-primary underline underline-offset-4 hover:opacity-80"
          >
            Full breakdown
            <ArrowDownRight className="size-3" aria-hidden="true" />
          </a>
        </div>
      )}
    </section>
  );
}
