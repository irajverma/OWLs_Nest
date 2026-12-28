import { Suspense, cache } from "react";
import type { Metadata } from "next";
import { connection } from "next/server";
import { AllergensSection } from "@/components/product/AllergensSection";
import { DataQualityProvenanceSection } from "@/components/product/DataQualityProvenanceSection";
import { IngredientsSection } from "@/components/product/IngredientsSection";
import { LabelVerificationSummary } from "@/components/product/LabelVerificationSummary";
import { NutritionSection } from "@/components/product/NutritionSection";
import { ProductDetailSkeleton } from "@/components/product/ProductDetailSkeleton";
import { ProductErrorView } from "@/components/product/ProductErrorView";
import { ProductIdentityCard } from "@/components/product/ProductIdentityCard";
import {
  formatDataQualitySummary,
  formatProvenanceSummary,
} from "@/lib/formatters";
import {
  buildProductJsonLd,
  buildProductPageMetadata,
  serializeJsonLdSafe,
} from "@/lib/metadata";
import { decodeBarcodeParam, loadProductForRoute } from "@/lib/product-view";

const loadProductCached = cache((normalizedBarcode: string) =>
  loadProductForRoute(normalizedBarcode)
);

interface ProductPageProps {
  params: Promise<{ barcode: string }>;
}

export async function generateMetadata({
  params,
}: ProductPageProps): Promise<Metadata> {
  await connection();
  const { barcode } = await params;
  const view = await loadProductCached(decodeBarcodeParam(barcode));
  return buildProductPageMetadata(view);
}

async function ProductLookupContent({
  params,
}: {
  params: Promise<{ barcode: string }>;
}) {
  await connection();
  const { barcode } = await params;
  const view = await loadProductCached(decodeBarcodeParam(barcode));

  if (view.kind === "error") {
    return (
      <ProductErrorView
        submittedBarcode={view.submittedBarcode}
        presentation={view.presentation}
      />
    );
  }

  const { product } = view;
  const dataQuality = formatDataQualitySummary(product.data_quality);
  const provenance = formatProvenanceSummary(product.provenance);
  const jsonLd = buildProductJsonLd(product);

  return (
    <div className="flex flex-col gap-6">
      <script
        type="application/ld+json"
        dangerouslySetInnerHTML={{ __html: serializeJsonLdSafe(jsonLd) }}
      />
      <ProductIdentityCard
        product={product}
        dataQuality={dataQuality}
        provenance={provenance}
      />

      <LabelVerificationSummary
        product={product}
        dataQuality={dataQuality}
        provenance={provenance}
      />

      <div className="grid gap-6 lg:grid-cols-[1.1fr_0.9fr] lg:items-start">
        <IngredientsSection ingredients={product.ingredients} />
        <AllergensSection allergens={product.allergens} />
      </div>

      <NutritionSection
        nutrition={product.nutrition}
        identity={product.identity}
        scoring={product.scoring}
      />

      <DataQualityProvenanceSection
        dataQuality={dataQuality}
        provenance={provenance}
        rawProvenance={product.provenance}
        missingNutritionCount={product.nutrition.missing_fields.length}
      />
    </div>
  );
}

export default function ProductPage({ params }: ProductPageProps) {
  return (
    <main className="mx-auto flex w-full max-w-6xl flex-col gap-6 px-4 py-8 sm:px-6 sm:py-10">
      <Suspense fallback={<ProductDetailSkeleton />}>
        <ProductLookupContent params={params} />
      </Suspense>
    </main>
  );
}
