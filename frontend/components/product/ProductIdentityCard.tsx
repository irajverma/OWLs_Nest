import Link from "next/link";
import {
  AlertTriangle,
  ArrowLeft,
  Barcode,
  GitCompare,
  PackageCheck,
  Scale,
} from "lucide-react";
import { ProductImage } from "@/components/product/ProductImage";
import { Badge } from "@/components/ui/badge";
import { buttonVariants } from "@/components/ui/button";
import { Card, CardHeader } from "@/components/ui/card";
import {
  formatCategoryTagsForDisplay,
  formatDisplayDecimal,
  type FormattedDataQualitySummary,
  type FormattedProvenanceSummary,
} from "@/lib/formatters";
import type { ProductResponse } from "@/lib/types";

interface ProductIdentityCardProps {
  product: ProductResponse;
  dataQuality: FormattedDataQualitySummary;
  provenance: FormattedProvenanceSummary;
}

export function ProductIdentityCard({
  product,
  dataQuality,
  provenance,
}: ProductIdentityCardProps) {
  const { identity } = product;
  const hasReportedName = Boolean(identity.name?.trim());
  const displayName = hasReportedName
    ? identity.name!.trim().replace(/\b([a-z])/g, (_, ch: string) => ch.toUpperCase())
    : "Unnamed food product";
  const displayBrand = identity.brand?.trim() || "Community listing";

  const servingDisplay =
    identity.serving_size_text?.trim() ||
    (identity.serving_quantity !== null
      ? `${formatDisplayDecimal(identity.serving_quantity) ?? identity.serving_quantity}${
          identity.serving_quantity_unit ? ` ${identity.serving_quantity_unit}` : ""
        }`
      : null);

  const categoryLabels = formatCategoryTagsForDisplay(identity.categories_tags);

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2">
          <Link
            href="/"
            className={buttonVariants({ variant: "outline", size: "sm" })}
          >
            <ArrowLeft className="size-3.5" aria-hidden="true" />
            Home
          </Link>
          <Link
            href={`/compare?a=${encodeURIComponent(product.barcode)}`}
            className={buttonVariants({ variant: "secondary", size: "sm" })}
          >
            <GitCompare className="size-3.5" aria-hidden="true" />
            Compare
          </Link>
          <nav
            aria-label="Report sections"
            className="hidden items-center gap-1 pl-1 text-xs text-muted-foreground md:flex"
          >
            <a
              href="#verification-summary"
              className="rounded-full px-2.5 py-1 transition-colors hover:bg-card hover:text-foreground"
            >
              Rating &amp; Alerts
            </a>
            <a
              href="#ingredients"
              className="rounded-full px-2.5 py-1 transition-colors hover:bg-card hover:text-foreground"
            >
              Ingredients
            </a>
            <a
              href="#allergens"
              className="rounded-full px-2.5 py-1 transition-colors hover:bg-card hover:text-foreground"
            >
              Allergens
            </a>
            <a
              href="#nutrition"
              className="rounded-full px-2.5 py-1 transition-colors hover:bg-card hover:text-foreground"
            >
              Nutrition
            </a>
            <a
              href="#provenance"
              className="rounded-full px-2.5 py-1 transition-colors hover:bg-card hover:text-foreground"
            >
              Source
            </a>
          </nav>
        </div>

        <Badge
          variant={
            provenance.freshnessWarning || dataQuality.errors.length > 0
              ? "warning"
              : "outline"
          }
          className="text-xs"
        >
          {provenance.freshnessWarning || dataQuality.errors.length > 0
            ? "Check package label"
            : "Community food record"}
        </Badge>
      </div>

      {provenance.freshnessWarning && (
        <div
          role="status"
          className="flex items-start gap-2.5 rounded-2xl border border-warning-border bg-warning-bg px-4 py-3 text-sm text-warning-fg"
        >
          <AlertTriangle className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
          <div>
            <p className="font-semibold text-foreground">
              Product details may be older
            </p>
            <p className="text-xs leading-relaxed text-foreground/85 wrap-anywhere">
              This listing hasn&apos;t been updated recently. Check the physical
              package to confirm current ingredients and nutrition.
            </p>
          </div>
        </div>
      )}

      <Card className="min-w-0">
        <CardHeader className="py-5">
          <div className="flex flex-col gap-5 sm:flex-row sm:items-center">
            <div className="mx-auto shrink-0 rounded-2xl border border-border bg-surface-subtle p-2.5 sm:mx-0">
              <ProductImage
                key={`${identity.image_url ?? ""}|${identity.image_thumb_url ?? ""}`}
                imageUrl={identity.image_url}
                thumbUrl={identity.image_thumb_url}
                alt={displayName}
                priority
                className="border-0 bg-card shadow-none"
              />
            </div>

            <div className="flex min-w-0 flex-1 flex-col gap-2.5">
              <div className="space-y-1">
                <p className="text-xs font-bold tracking-wider text-primary uppercase wrap-anywhere">
                  {displayBrand}
                </p>
                <h1 className="text-2xl font-extrabold tracking-tight text-foreground sm:text-3xl wrap-anywhere">
                  {displayName}
                </h1>
                {!hasReportedName && (
                  <p className="text-xs text-muted-foreground">
                    Product name isn&apos;t listed yet in Open Food Facts.
                  </p>
                )}
              </div>

              <div className="flex flex-wrap items-center gap-x-5 gap-y-2 text-xs text-muted-foreground sm:text-sm">
                <span className="inline-flex items-center gap-1.5">
                  <Barcode className="size-4" aria-hidden="true" />
                  <span className="font-mono font-semibold text-foreground tabular-nums">
                    {product.barcode}
                  </span>
                </span>
                {identity.quantity_text?.trim() && (
                  <span className="inline-flex items-center gap-1.5">
                    <PackageCheck className="size-4" aria-hidden="true" />
                    <span className="font-medium text-foreground wrap-anywhere">
                      {identity.quantity_text.trim()}
                    </span>
                  </span>
                )}
                {servingDisplay && (
                  <span className="inline-flex items-center gap-1.5">
                    <Scale className="size-4" aria-hidden="true" />
                    <span className="wrap-anywhere">Serving: {servingDisplay}</span>
                  </span>
                )}
              </div>

              {categoryLabels.length > 0 && (
                <div className="flex flex-wrap items-center gap-1.5 pt-0.5">
                  {categoryLabels.map((cat) => (
                    <Badge key={cat} variant="outline" className="text-[11px] font-medium">
                      {cat}
                    </Badge>
                  ))}
                </div>
              )}
            </div>
          </div>
        </CardHeader>
      </Card>
    </div>
  );
}
