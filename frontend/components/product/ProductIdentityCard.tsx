import Link from "next/link";
import {
  AlertTriangle,
  ArrowLeft,
  Barcode,
  GitCompare,
  Globe2,
  PackageCheck,
  Scale,
} from "lucide-react";
import { ProductImage } from "@/components/product/ProductImage";
import { Badge } from "@/components/ui/badge";
import { buttonVariants } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardHeader,
} from "@/components/ui/card";
import type { FormattedDataQualitySummary, FormattedProvenanceSummary } from "@/lib/formatters";
import { formatTagLabel } from "@/lib/product-view";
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
  const displayName = identity.name?.trim() || "Unnamed food product";
  const hasReportedName = Boolean(identity.name?.trim());
  const displayBrand = identity.brand?.trim() || "Brand not reported";

  const servingDisplay =
    identity.serving_size_text?.trim() ||
    (identity.serving_quantity !== null
      ? `${identity.serving_quantity}${identity.serving_quantity_unit ? ` ${identity.serving_quantity_unit}` : ""}`
      : null);

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2">
          <Link
            href="/"
            className={buttonVariants({ variant: "outline", size: "sm" })}
          >
            <ArrowLeft className="size-3.5" aria-hidden="true" />
            Back to barcode lookup
          </Link>
          <Link
            href={`/compare?a=${encodeURIComponent(product.barcode)}`}
            className={buttonVariants({ variant: "outline", size: "sm" })}
          >
            <GitCompare className="size-3.5" aria-hidden="true" />
            Compare product
          </Link>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Badge variant="secondary">Food product</Badge>
          {product.barcode_format && (
            <Badge variant="outline" className="font-mono">
              {product.barcode_format}
            </Badge>
          )}
          <Badge
            variant={provenance.freshnessWarning ? "warning" : "success"}
          >
            {provenance.freshnessWarning ? "Stale cache snapshot" : "Cached / Live record"}
          </Badge>
        </div>
      </div>

      {provenance.freshnessWarning && provenance.staleMessage && (
        <div
          role="status"
          className="flex items-start gap-2.5 rounded-xl border border-amber-600/30 bg-amber-500/10 px-4 py-3 text-sm text-amber-950"
        >
          <AlertTriangle className="mt-0.5 size-4 shrink-0 text-amber-700" aria-hidden="true" />
          <div>
            <p className="font-medium">Freshness notice</p>
            <p className="text-amber-900/90">{provenance.staleMessage}</p>
          </div>
        </div>
      )}

      {dataQuality.errors.length > 0 && (
        <div
          role="status"
          className="flex items-start gap-2.5 rounded-xl border border-destructive/30 bg-destructive/10 px-4 py-3 text-sm text-destructive"
        >
          <AlertTriangle className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
          <div>
            <p className="font-medium">Source quality alerts reported</p>
            <p className="text-xs text-destructive/90">
              Review the Data Quality &amp; Provenance section below for{" "}
              {dataQuality.errors.length} upstream quality error
              {dataQuality.errors.length === 1 ? "" : "s"}.
            </p>
          </div>
        </div>
      )}

      <Card>
        <CardHeader className="pb-4">
          <div className="flex flex-col gap-5 sm:flex-row sm:items-start">
            <ProductImage
              key={`${identity.image_url ?? ""}|${identity.image_thumb_url ?? ""}`}
              imageUrl={identity.image_url}
              thumbUrl={identity.image_thumb_url}
              alt={displayName}
            />

            <div className="flex flex-1 min-w-0 flex-col gap-3">
              <div className="space-y-1">
                <p className="text-xs font-medium tracking-wide text-muted-foreground uppercase wrap-anywhere">
                  {displayBrand}
                </p>
                <h1 className="text-2xl font-bold tracking-tight text-foreground sm:text-3xl wrap-anywhere">
                  {displayName}
                </h1>
                {!hasReportedName && (
                  <p className="text-xs text-muted-foreground">
                    Product title was not reported in the Open Food Facts record.
                  </p>
                )}
                {identity.generic_name?.trim() && (
                  <p className="text-sm text-muted-foreground">
                    {identity.generic_name.trim()}
                  </p>
                )}
              </div>

              <div className="flex flex-wrap items-center gap-x-5 gap-y-2 border-t border-border pt-3 text-sm">
                <div className="flex items-center gap-1.5">
                  <Barcode className="size-4 text-muted-foreground" aria-hidden="true" />
                  <span className="text-muted-foreground">Barcode:</span>
                  <span className="font-mono font-medium text-foreground">
                    {product.barcode}
                  </span>
                </div>
                <div className="flex items-center gap-1.5">
                  <span className="text-muted-foreground">GTIN-14:</span>
                  <span className="font-mono text-xs text-foreground">
                    {product.gtin14}
                  </span>
                </div>
              </div>
            </div>
          </div>
        </CardHeader>

        <CardContent className="border-t border-border pt-4">
          <dl className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <div className="min-w-0 space-y-1">
              <dt className="flex items-center gap-1.5 text-xs font-medium text-muted-foreground">
                <PackageCheck className="size-3.5" aria-hidden="true" />
                Net quantity
              </dt>
              <dd className="text-sm font-medium text-foreground">
                {identity.quantity_text?.trim() || (
                  <span className="font-normal text-muted-foreground">Not reported</span>
                )}
              </dd>
            </div>

            <div className="space-y-1">
              <dt className="flex items-center gap-1.5 text-xs font-medium text-muted-foreground">
                <Scale className="size-3.5" aria-hidden="true" />
                Serving size
              </dt>
              <dd className="text-sm font-medium text-foreground">
                {servingDisplay || (
                  <span className="font-normal text-muted-foreground">Not reported</span>
                )}
              </dd>
            </div>

            <div className="space-y-1">
              <dt className="flex items-center gap-1.5 text-xs font-medium text-muted-foreground">
                <Globe2 className="size-3.5" aria-hidden="true" />
                Primary language
              </dt>
              <dd className="text-sm font-medium text-foreground">
                {identity.primary_lang?.trim() ? (
                  <span className="font-mono uppercase">{identity.primary_lang.trim()}</span>
                ) : (
                  <span className="font-normal text-muted-foreground">Not specified</span>
                )}
              </dd>
            </div>

            <div className="space-y-1">
              <dt className="text-xs font-medium text-muted-foreground">
                Countries / Regions
              </dt>
              <dd className="flex flex-wrap gap-1.5">
                {identity.countries_tags.length > 0 ? (
                  identity.countries_tags.map((tag) => (
                    <Badge key={tag} variant="outline" title={tag}>
                      {formatTagLabel(tag)}
                    </Badge>
                  ))
                ) : (
                  <span className="text-sm text-muted-foreground">Not specified</span>
                )}
              </dd>
            </div>
          </dl>

          {identity.languages_tags.length > 0 && (
            <div className="mt-4 flex flex-wrap items-center gap-1.5 border-t border-border pt-3">
              <span className="text-xs font-medium text-muted-foreground">
                Label languages:
              </span>
              {identity.languages_tags.map((tag) => (
                <Badge key={tag} variant="secondary" title={tag}>
                  {formatTagLabel(tag)}
                </Badge>
              ))}
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
