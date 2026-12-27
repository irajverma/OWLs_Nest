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
  emptyNote,
}: {
  title: string;
  items: readonly FormattedAllergenItem[];
  badgeVariant: "destructive" | "warning" | "success" | "outline";
  emptyNote?: string;
}) {
  if (items.length === 0 && !emptyNote) {
    return null;
  }

  return (
    <div className="space-y-2 rounded-xl border border-border bg-background p-4">
      <h3 className="text-sm font-semibold text-foreground">{title}</h3>
      {items.length === 0 ? (
        <p className="text-xs text-muted-foreground">{emptyNote}</p>
      ) : (
        <ul className="space-y-2">
          {items.map((item) => (
            <li
              key={`${item.status}:${item.allergenTag}:${item.source}`}
              className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-border/80 bg-muted/20 px-3 py-2 text-sm"
            >
              <div className="flex flex-wrap items-center gap-2">
                <Badge variant={badgeVariant}>{item.statusLabel}</Badge>
                <span className="font-medium text-foreground">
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
                  <span className="font-mono text-[11px] wrap-anywhere">{item.rawTag}</span>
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
    <Card className="min-w-0">
      <CardHeader>
        <div className="flex items-center gap-2">
          <ShieldAlert className="size-4 text-muted-foreground" aria-hidden="true" />
          <CardTitle>Allergens &amp; safety disclosures</CardTitle>
        </div>
        <CardDescription>
          Categorizes declared, tag-based, and inferred allergen findings while
          preserving conflicting and unknown statuses.
        </CardDescription>
      </CardHeader>

      <CardContent className="space-y-4">
        <div className="rounded-xl border border-border bg-muted/30 px-4 py-3 text-xs leading-relaxed text-muted-foreground">
          <span className="font-semibold text-foreground">Important notice:</span>{" "}
          Open Food Facts records are not manufacturer-verified medical
          guarantees. Always inspect the physical product label before
          consumption, especially for severe allergies.
        </div>

        {summary.conflicts.length > 0 && (
          <div
            role="status"
            className="space-y-2 rounded-xl border border-amber-600/35 bg-amber-500/10 p-4 text-sm text-amber-950"
          >
            <div className="flex items-center gap-2 font-semibold">
              <AlertTriangle className="size-4 text-amber-700" aria-hidden="true" />
              Conflicting allergen claims detected
            </div>
            <p className="text-xs leading-relaxed text-amber-900">
              Different fields in the upstream record made conflicting allergen
              claims. Both statuses are preserved below without choosing one:
            </p>
            <ul className="space-y-1.5 text-xs">
              {summary.conflicts.map((conflict) => (
                <li
                  key={conflict.allergenTag}
                  className="rounded-lg border border-amber-600/25 bg-background/80 px-3 py-2"
                >
                  <span className="font-semibold text-foreground">
                    {conflict.allergenName}:
                  </span>{" "}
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
            className="flex items-start gap-2.5 rounded-xl border border-border bg-muted/40 px-4 py-3 text-sm text-foreground"
          >
            <AlertTriangle
              className="mt-0.5 size-4 shrink-0 text-amber-700"
              aria-hidden="true"
            />
            <div className="space-y-0.5 text-xs leading-relaxed">
              <p className="font-semibold text-foreground">
                Unknown allergen status — do not assume allergen-free
              </p>
              <p className="text-muted-foreground">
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
            className="flex items-start gap-2.5 rounded-xl border border-amber-600/30 bg-amber-500/10 px-4 py-3 text-sm text-amber-950"
          >
            <AlertTriangle
              className="mt-0.5 size-4 shrink-0 text-amber-700"
              aria-hidden="true"
            />
            <div className="space-y-0.5 text-xs leading-relaxed">
              <p className="font-semibold">
                Trace &amp; cross-contamination information not reported — do not assume allergen-free
              </p>
              <p className="text-amber-900">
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
          />

          <AllergenGroupList
            title="May contain traces"
            items={summary.mayContain}
            badgeVariant="warning"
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
              emptyNote="Allergen presence is unknown for this product."
            />
          )}
        </div>
      </CardContent>
    </Card>
  );
}
