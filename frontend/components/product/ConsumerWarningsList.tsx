import { AlertTriangle, CheckCircle2, Info, ShieldAlert } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import type { ConsumerWarning } from "@/lib/warnings";

interface ConsumerWarningsListProps {
  warnings: readonly ConsumerWarning[];
  compact?: boolean;
}

export function ConsumerWarningsList({
  warnings,
  compact = false,
}: ConsumerWarningsListProps) {
  if (warnings.length === 0) {
    return (
      <div className="flex items-start gap-2.5 rounded-2xl border border-success-border/75 bg-success-bg/45 px-3.5 py-3 text-xs">
        <CheckCircle2
          className="mt-0.5 size-4 shrink-0 text-success-fg"
          aria-hidden="true"
        />
        <div className="min-w-0 space-y-0.5">
          <p className="font-semibold text-foreground">
            No major label warnings detected
          </p>
          <p className="text-muted-foreground wrap-anywhere">
            Available fields did not trigger high sodium, sugar, saturated fat,
            allergen, or data conflict alerts. Always verify the physical label.
          </p>
        </div>
      </div>
    );
  }

  return (
    <ul className="space-y-2" aria-label="Product warnings and label cautions">
      {warnings.map((warning) => {
        const isHigh = warning.severity === "high";
        const isMedium = warning.severity === "medium";
        const containerClass = isHigh
          ? "border-danger-border bg-danger-bg/45"
          : isMedium
            ? "border-warning-border bg-warning-bg/45"
            : "border-border bg-surface-subtle/75";
        const Icon = isHigh
          ? ShieldAlert
          : isMedium
            ? AlertTriangle
            : Info;
        const iconColor = isHigh
          ? "text-danger-fg"
          : isMedium
            ? "text-warning-fg"
            : "text-primary";

        const badgeVariant =
          warning.evidenceType === "confirmed"
            ? isHigh
              ? "destructive"
              : "secondary"
            : warning.evidenceType === "incomplete_data"
              ? "warning"
              : "outline";

        return (
          <li
            key={warning.id}
            className={`flex min-w-0 items-start gap-2.5 rounded-2xl border px-3.5 ${compact ? "py-2.5" : "py-3"} ${containerClass}`}
          >
            <Icon
              className={`mt-0.5 size-4 shrink-0 ${iconColor}`}
              aria-hidden="true"
            />
            <div className="min-w-0 flex-1 space-y-1">
              <div className="flex flex-wrap items-center justify-between gap-1.5">
                <p className="text-xs font-bold text-foreground sm:text-sm wrap-anywhere">
                  {warning.title}
                </p>
                <Badge variant={badgeVariant} className="text-[10px]">
                  {warning.evidenceLabel}
                </Badge>
              </div>
              {!compact && (
                <p className="text-xs leading-relaxed text-muted-foreground wrap-anywhere">
                  {warning.detail}
                </p>
              )}
            </div>
          </li>
        );
      })}
    </ul>
  );
}
