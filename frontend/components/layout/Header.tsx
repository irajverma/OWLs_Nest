import Link from "next/link";
import { ShieldCheck } from "lucide-react";

export function Header() {
  return (
    <header className="sticky top-0 z-20 border-b border-border bg-background/95 backdrop-blur-xs">
      <div className="mx-auto flex max-w-4xl items-center justify-between gap-4 px-4 py-3.5 sm:px-6">
        <Link
          href="/"
          className="inline-flex items-center gap-2.5 rounded-md outline-none focus-visible:ring-3 focus-visible:ring-ring/50"
        >
          <span
            aria-hidden="true"
            className="inline-flex size-9 items-center justify-center rounded-lg border border-border bg-secondary text-lg"
          >
            🦉
          </span>
          <div className="flex flex-col">
            <span className="text-base font-semibold tracking-tight text-foreground">
              OWL&apos;s Nest
            </span>
            <span className="text-xs text-muted-foreground">
              Packaged Food Fact Explorer
            </span>
          </div>
        </Link>

        <nav
          aria-label="Primary navigation"
          className="flex flex-wrap items-center gap-1.5 sm:gap-2.5"
        >
          <span className="hidden items-center gap-1.5 text-xs text-muted-foreground md:inline-flex">
            <ShieldCheck className="size-3.5 text-foreground/70" aria-hidden="true" />
            Provenance-first nutrition lookup
          </span>
          <Link
            href="/"
            className="rounded-md px-2.5 py-1.5 text-sm font-medium text-muted-foreground transition-colors hover:bg-muted hover:text-foreground focus-visible:outline-none focus-visible:ring-3 focus-visible:ring-ring/50"
          >
            Lookup
          </Link>
          <Link
            href="/scan"
            className="rounded-md px-2.5 py-1.5 text-sm font-medium text-muted-foreground transition-colors hover:bg-muted hover:text-foreground focus-visible:outline-none focus-visible:ring-3 focus-visible:ring-ring/50"
          >
            Scan
          </Link>
          <Link
            href="/compare"
            className="rounded-md px-2.5 py-1.5 text-sm font-medium text-muted-foreground transition-colors hover:bg-muted hover:text-foreground focus-visible:outline-none focus-visible:ring-3 focus-visible:ring-ring/50"
          >
            Compare
          </Link>
          <Link
            href="/about/scoring"
            className="rounded-md px-2.5 py-1.5 text-sm font-medium text-muted-foreground transition-colors hover:bg-muted hover:text-foreground focus-visible:outline-none focus-visible:ring-3 focus-visible:ring-ring/50"
          >
            Methodology
          </Link>
        </nav>
      </div>
    </header>
  );
}
