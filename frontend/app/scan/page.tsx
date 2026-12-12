import Link from "next/link";
import type { Metadata } from "next";
import { ArrowLeft } from "lucide-react";
import { BarcodeScanner } from "@/components/scanner/BarcodeScanner";
import { buttonVariants } from "@/components/ui/button";

export const metadata: Metadata = {
  title: "Scan Barcode",
  description:
    "Scan EAN-8, UPC-A, or EAN-13 packaged food barcodes on-device using your camera, or enter a barcode manually.",
};

export default function ScanPage() {
  return (
    <main className="mx-auto flex w-full max-w-4xl flex-col gap-6 px-4 py-8 sm:px-6 sm:py-10">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Link
          href="/"
          className={buttonVariants({ variant: "outline", size: "sm" })}
        >
          <ArrowLeft className="size-3.5" aria-hidden="true" />
          Back to barcode lookup
        </Link>
      </div>

      <section className="space-y-2">
        <p className="text-xs font-semibold tracking-wider text-muted-foreground uppercase">
          On-device camera scanner
        </p>
        <h1 className="text-2xl font-bold tracking-tight text-foreground sm:text-3xl">
          Scan a packaged food barcode
        </h1>
        <p className="max-w-2xl text-sm text-muted-foreground leading-relaxed">
          Start your camera to scan an EAN-8, UPC-A, or EAN-13 barcode and jump
          straight to its normalized nutrition, ingredient, and allergen
          details.
        </p>
      </section>

      <BarcodeScanner />
    </main>
  );
}
