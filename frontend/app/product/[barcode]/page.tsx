import { Suspense } from "react";
import type { Metadata } from "next";
import { AllergensSection } from "@/components/product/AllergensSection";
import { DataQualityProvenanceSection } from "@/components/product/DataQualityProvenanceSection";
import { IngredientsSection } from "@/components/product/IngredientsSection";
import { NutritionScoreSection } from "@/components/product/NutritionScoreSection";
import { NutritionSection } from "@/components/product/NutritionSection";
import { ProductDetailSkeleton } from "@/components/product/ProductDetailSkeleton";
import { ProductErrorView } from "@/components/product/ProductErrorView";
import { ProductIdentityCard } from "@/components/product/ProductIdentityCard";
import {
  formatDataQualitySummary,
  formatProvenanceSummary,
} from "@/lib/formatters";
import { loadProductForRoute } from "@/lib/product-view";

export const metadata: Metadata = {
  title: "Product Details",
  description:
    "Inspect normalized food product nutrition facts, ingredient lists, allergen disclosures, data quality, and Open Food Facts provenance.",
};

interface ProductPageProps {
  params: Promise<{ barcode: string }>;
}

async function ProductLookupContent({
  params,
}: {
  params: Promise<{ barcode: string }>;
}) {
  const { barcode } = await params;
  const view = await loadProductForRoute(barcode);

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

  return (
    <div className="flex flex-col gap-6">
      <ProductIdentityCard
        product={product}
        dataQuality={dataQuality}
        provenance={provenance}
      />

      <NutritionScoreSection scoring={product.scoring} />

      <NutritionSection
        nutrition={product.nutrition}
        identity={product.identity}
      />

      <div className="grid gap-6 lg:grid-cols-2 lg:items-start">
        <IngredientsSection ingredients={product.ingredients} />
        <AllergensSection allergens={product.allergens} />
      </div>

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
    <main className="mx-auto flex w-full max-w-5xl flex-col gap-6 px-4 py-8 sm:px-6 sm:py-10">
      <Suspense fallback={<ProductDetailSkeleton />}>
        <ProductLookupContent params={params} />
      </Suspense>
    </main>
  );
}
