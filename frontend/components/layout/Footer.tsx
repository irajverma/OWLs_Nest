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
              Product data from Open Food Facts, a community food database.
            </p>
            <HealthStatusIndicator compact />
          </div>

          <p className="leading-relaxed">
            Community-reported details may be incomplete and are not a substitute
            for the physical package label. Missing values are never treated as
            zero. Read{" "}
            <Link
              href="/about/scoring"
              className="font-semibold text-foreground underline underline-offset-4 hover:text-primary"
            >
              how OWL&apos;s Nest ratings work
            </Link>
            .
          </p>
        </div>
      </div>
    </footer>
  );
}
