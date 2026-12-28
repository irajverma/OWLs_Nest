import { Suspense } from "react";
import type { Metadata } from "next";
import Link from "next/link";
import { connection } from "next/server";
import { ArrowLeft, HelpCircle } from "lucide-react";
import { CompareClientForm } from "@/components/compare/CompareClientForm";
import { ProductComparisonView } from "@/components/compare/ProductComparisonView";
import { buttonVariants } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { parseCompareSearchParams } from "@/lib/compare";
import { buildComparePageMetadata } from "@/lib/metadata";
import { loadProductForRoute } from "@/lib/product-view";

interface ComparePageProps {
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}

export async function generateMetadata({
  searchParams,
}: ComparePageProps): Promise<Metadata> {
  await connection();
  const rawParams = await searchParams;
  return buildComparePageMetadata(parseCompareSearchParams(rawParams));
}

function CompareLoadingSkeleton() {
  return (
    <div role="status" aria-label="Loading product comparison" className="space-y-6">
      <span className="sr-only">Loading product comparison...</span>
      <Card>
        <CardHeader className="space-y-2">
          <div className="h-5 w-48 animate-pulse rounded bg-muted" />
          <div className="h-4 w-2/3 animate-pulse rounded bg-muted" />
        </CardHeader>
        <CardContent className="h-28 animate-pulse rounded-xl bg-muted/60" />
      </Card>
      <div className="grid gap-4 md:grid-cols-2">
        <Card>
          <CardHeader className="h-32 animate-pulse rounded-2xl bg-muted/60" />
        </Card>
        <Card>
          <CardHeader className="h-32 animate-pulse rounded-2xl bg-muted/60" />
        </Card>
      </div>
    </div>
  );
}

async function CompareContent({ searchParams }: ComparePageProps) {
  await connection();
  const rawParams = await searchParams;
  const { barcodeA, barcodeB } = parseCompareSearchParams(rawParams);

  const [leftView, rightView] = await Promise.all([
    barcodeA ? loadProductForRoute(barcodeA) : Promise.resolve(null),
    barcodeB ? loadProductForRoute(barcodeB) : Promise.resolve(null),
  ]);

  return (
    <>
      <Card>
        <CardHeader className="pb-4">
          <CardTitle className="text-base">Select two products by barcode</CardTitle>
          <CardDescription>
            Both sides reuse the live product lookup API and preserve individual
            error states if one product cannot be loaded.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <CompareClientForm
            initialBarcodeA={barcodeA}
            initialBarcodeB={barcodeB}
          />
        </CardContent>
      </Card>

      <ProductComparisonView left={leftView} right={rightView} />
    </>
  );
}

export default function ComparePage({ searchParams }: ComparePageProps) {
  return (
    <main className="mx-auto flex w-full max-w-6xl flex-col gap-6 px-4 py-8 sm:px-6 sm:py-10">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Link
          href="/"
          className={buttonVariants({ variant: "outline", size: "sm" })}
        >
          <ArrowLeft className="size-3.5" aria-hidden="true" />
          Back to lookup
        </Link>
        <Link
          href="/about/scoring"
          className="inline-flex items-center gap-1.5 text-xs font-medium text-muted-foreground underline underline-offset-4 hover:text-foreground"
        >
          <HelpCircle className="size-3.5" aria-hidden="true" />
          How scoring comparison works
        </Link>
      </div>

      <section className="space-y-2">
        <p className="text-xs font-semibold tracking-wider text-primary uppercase">
          Side-by-side product check
        </p>
        <h1 className="text-2xl font-bold tracking-tight text-foreground sm:text-3xl">
          Compare Packaged Food Products
        </h1>
        <p className="max-w-2xl text-sm leading-relaxed text-muted-foreground">
          Compare reported nutrition values, provisional scores, allergen
          disclosures, and source completeness side by side without masking
          incompatible measurement bases or unknown fields.
        </p>
      </section>

      <Suspense fallback={<CompareLoadingSkeleton />}>
        <CompareContent searchParams={searchParams} />
      </Suspense>
    </main>
  );
}
