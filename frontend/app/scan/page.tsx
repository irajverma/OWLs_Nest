import Link from "next/link";
import type { Metadata } from "next";
import { ArrowLeft } from "lucide-react";
import { BarcodeScanner } from "@/components/scanner/BarcodeScanner";
import { buttonVariants } from "@/components/ui/button";

export const metadata: Metadata = {
  title: "Scan Barcode",
  description:
    "Scan packaged food barcodes privately using your camera, or enter the digits manually.",
};

export default function ScanPage() {
  return (
    <main className="mx-auto w-full max-w-6xl px-4 py-8 sm:px-6 sm:py-10">
      <div className="mx-auto flex max-w-4xl flex-col gap-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <Link
            href="/"
            className={buttonVariants({ variant: "outline", size: "sm" })}
          >
            <ArrowLeft className="size-3.5" aria-hidden="true" />
            Back to home
          </Link>
        </div>

        <section className="space-y-2">
          <p className="text-xs font-semibold tracking-wider text-primary uppercase">
            Camera barcode scanner
          </p>
          <h1 className="text-2xl font-bold tracking-tight text-foreground sm:text-3xl">
            Scan a packaged food barcode
          </h1>
          <p className="max-w-2xl text-sm leading-relaxed text-muted-foreground">
            Point your camera at a barcode to see its nutrition rating, warnings,
            ingredients, and allergens—or switch to typing the numbers instead.
          </p>
        </section>

        <BarcodeScanner />
      </div>
    </main>
  );
}
