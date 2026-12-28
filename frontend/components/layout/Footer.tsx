import Link from "next/link";
import { HealthStatusIndicator } from "@/components/lookup/HealthStatusIndicator";
import { OwlsNestStackedLogo } from "@/components/ui/owl-mark";

export function Footer() {
  return (
    <footer className="mt-auto border-t border-border bg-surface-subtle/90">
      <div className="mx-auto flex max-w-6xl flex-col gap-5 px-4 py-7 text-xs text-muted-foreground sm:flex-row sm:items-start sm:justify-between sm:gap-8 sm:px-6">
        <Link
          href="/"
          aria-label="OWL's Nest home"
          className="inline-flex w-fit shrink-0 items-center rounded-lg outline-none focus-visible:ring-2 focus-visible:ring-ring"
        >
          <OwlsNestStackedLogo className="h-16 w-auto sm:h-[72px]" />
        </Link>

        <div className="flex min-w-0 flex-1 flex-col gap-3">
          <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
            <p className="font-medium text-foreground/90">
              Product data sourced from Open Food Facts (ODbL 1.0 / DbCL 1.0;
              product images CC-BY-SA).
            </p>
            <HealthStatusIndicator compact />
          </div>

          <p className="leading-relaxed">
            Crowdsourced records are not automatically manufacturer-verified.
            Missing or unknown nutrient and allergen information must never be
            treated as zero or allergen-free. Nutrition scoring visibility is
            feature-gated per deployment and provisional where enabled; read the{" "}
            <Link
              href="/about/scoring"
              className="font-semibold text-foreground underline underline-offset-4 hover:text-primary"
            >
              scoring methodology &amp; limitations
            </Link>
            .
          </p>
        </div>
      </div>
    </footer>
  );
}
