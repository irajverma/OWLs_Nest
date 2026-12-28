import { AlertTriangle, ShieldAlert } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import {
  formatAllergensSummary,
  type FormattedAllergenItem,
} from "@/lib/formatters";
import type { ProductAllergensResponse } from "@/lib/types";

interface AllergensSectionProps {
  allergens: ProductAllergensResponse;
}

function AllergenGroupList({
  title,
  items,
  badgeVariant,
  containerTone = "neutral",
  emptyNote,
}: {
  title: string;
  items: readonly FormattedAllergenItem[];
  badgeVariant: "destructive" | "warning" | "success" | "outline";
  containerTone?: "danger" | "warning" | "success" | "neutral";
  emptyNote?: string;
}) {
  if (items.length === 0 && !emptyNote) {
    return null;
  }

  const toneClasses =
    containerTone === "danger"
      ? "border-danger-border bg-danger-bg/45"
      : containerTone === "warning"
        ? "border-warning-border bg-warning-bg/45"
        : containerTone === "success"
          ? "border-success-border bg-success-bg/45"
          : "border-border bg-surface-subtle/60";

  return (
    <div className={`space-y-2.5 rounded-xl border p-3.5 ${toneClasses}`}>
      <h3 className="text-sm font-semibold text-foreground">{title}</h3>
      {items.length === 0 ? (
        <p className="text-xs leading-relaxed text-muted-foreground">{emptyNote}</p>
      ) : (
        <ul className="space-y-2">
          {items.map((item) => (
            <li
              key={`${item.status}:${item.allergenTag}:${item.source}`}
              className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-border/80 bg-card px-3 py-2 text-sm"
            >
              <div className="flex flex-wrap items-center gap-2">
                <Badge variant={badgeVariant}>{item.statusLabel}</Badge>
                <span className="font-semibold text-foreground">
                  {item.allergenName}
                </span>
                {item.source === "inferred" && (
                  <Badge variant="outline" className="text-[11px]">
                    Inferred
                  </Badge>
                )}
                {item.source === "declared" && (
                  <Badge variant="secondary" className="text-[11px]">
                    Declared
                  </Badge>
                )}
              </div>
              <div className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
                <span>{item.sourceLabel}</span>
                {item.rawTag && (
                  <span className="font-mono text-[11px] wrap-anywhere">
                    {item.rawTag}
                  </span>
                )}
              </div>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

export function AllergensSection({ allergens }: AllergensSectionProps) {
  const summary = formatAllergensSummary(allergens);
  const hasMissingTraceInfo = summary.hasMissingTraceCoverage;
  const showAllergenUnknownBanner =
    summary.hasUnknownFallback ||
    summary.hasAnyUnknown ||
    (!summary.hasDeclaredFreeFromItems &&
      summary.contains.length === 0 &&
      summary.mayContain.length === 0);
  const showMissingTraceBanner =
    !showAllergenUnknownBanner && hasMissingTraceInfo;

  return (
    <section id="allergens" aria-labelledby="allergens-heading">
      <Card className="min-w-0">
        <CardHeader>
          <div className="flex items-center gap-2">
            <ShieldAlert className="size-4 text-primary" aria-hidden="true" />
            <CardTitle id="allergens-heading">
              Allergens &amp; safety disclosures
            </CardTitle>
          </div>
          <CardDescription>
            Categorizes declared, tag-based, and inferred allergen findings while
            preserving conflicting and unknown statuses.
          </CardDescription>
        </CardHeader>

        <CardContent className="space-y-4">
          <div className="rounded-xl border border-border bg-surface-subtle px-4 py-3 text-xs leading-relaxed text-muted-foreground">
            <span className="font-semibold text-foreground">Important notice:</span>{" "}
            Open Food Facts records are not manufacturer-verified medical
            guarantees. Always inspect the physical product label before
            consumption, especially for severe allergies.
          </div>

          {summary.conflicts.length > 0 && (
            <div
              role="status"
              className="space-y-2 rounded-xl border border-warning-border bg-warning-bg p-4 text-sm text-warning-fg"
            >
              <div className="flex items-center gap-2 font-semibold text-foreground">
                <AlertTriangle className="size-4 text-warning-fg" aria-hidden="true" />
                Conflicting allergen claims detected
              </div>
              <p className="text-xs leading-relaxed text-foreground/85">
                Different fields in the upstream record made conflicting allergen
                claims. Both statuses are preserved below without choosing one:
              </p>
              <ul className="space-y-1.5 text-xs">
                {summary.conflicts.map((conflict) => (
                  <li
                    key={conflict.allergenTag}
                    className="rounded-lg border border-warning-border/70 bg-card px-3 py-2 text-foreground"
                  >
                    <span className="font-semibold">{conflict.allergenName}:</span>{" "}
                    <span>{conflict.statusLabels.join(" vs. ")}</span>{" "}
                    <span className="text-muted-foreground">
                      (Sources: {conflict.sourceLabels.join(", ")})
                    </span>
                  </li>
                ))}
              </ul>
            </div>
          )}

          {showAllergenUnknownBanner && (
            <div
              role="status"
              className="flex items-start gap-2.5 rounded-xl border border-warning-border bg-warning-bg px-4 py-3 text-sm text-warning-fg"
            >
              <AlertTriangle
                className="mt-0.5 size-4 shrink-0"
                aria-hidden="true"
              />
              <div className="space-y-0.5 text-xs leading-relaxed">
                <p className="font-semibold text-foreground">
                  Unknown allergen status — do not assume allergen-free
                </p>
                <p className="text-foreground/85">
                  Absence of an allergen tag in Open Food Facts does not mean an
                  item is free from allergens. Unconfirmed products are explicitly
                  marked unknown.
                </p>
              </div>
            </div>
          )}

          {showMissingTraceBanner && (
            <div
              role="status"
              className="flex items-start gap-2.5 rounded-xl border border-warning-border bg-warning-bg px-4 py-3 text-sm text-warning-fg"
            >
              <AlertTriangle
                className="mt-0.5 size-4 shrink-0"
                aria-hidden="true"
              />
              <div className="space-y-0.5 text-xs leading-relaxed">
                <p className="font-semibold text-foreground">
                  Trace &amp; cross-contamination information not reported — do not assume allergen-free
                </p>
                <p className="text-foreground/85">
                  Confirmed allergen entries exist below, but no trace or
                  &ldquo;May contain&rdquo; declarations were populated in the
                  structured allergen fields. Always inspect the raw ingredient
                  statement and physical package label.
                </p>
              </div>
            </div>
          )}

          <div className="space-y-3">
            <AllergenGroupList
              title="Contains"
              items={summary.contains}
              badgeVariant="destructive"
              containerTone="danger"
            />

            <AllergenGroupList
              title="May contain traces"
              items={summary.mayContain}
              badgeVariant="warning"
              containerTone="warning"
              emptyNote={
                hasMissingTraceInfo
                  ? "Trace / cross-contamination status is unknown or not reported in Open Food Facts tags. Do not assume this product is trace-free."
                  : undefined
              }
            />

            {summary.hasDeclaredFreeFromItems && (
              <div className="space-y-2">
                <AllergenGroupList
                  title="Declared free from"
                  items={summary.freeFrom}
                  badgeVariant="success"
                  containerTone="success"
                />
                {!summary.isSafeToTreatAsFreeFrom && (
                  <p className="text-xs text-muted-foreground">
                    Note: Specific declared free-from entries appear above, but
                    other allergens, traces, conflicts, or unknown statuses remain
                    present on this product.
                  </p>
                )}
              </div>
            )}

            {(summary.unknown.length > 0 ||
              (summary.contains.length === 0 &&
                summary.mayContain.length === 0 &&
                !summary.hasDeclaredFreeFromItems)) && (
              <AllergenGroupList
                title="Unknown / unconfirmed"
                items={summary.unknown}
                badgeVariant="outline"
                containerTone="neutral"
                emptyNote="Allergen presence is unknown for this product."
              />
            )}
          </div>
        </CardContent>
      </Card>
    </section>
  );
}
