import { Suspense } from "react";
import Link from "next/link";
import { HeaderNav } from "@/components/layout/HeaderNav";
import {
  HeaderNavList,
  type HeaderNavItem,
} from "@/components/layout/HeaderNavList";
import { OwlsNestHorizontalLogo } from "@/components/ui/owl-mark";
import { ThemeToggle } from "@/components/ui/theme-toggle";

const HEADER_NAV_ITEMS: readonly HeaderNavItem[] = [
  {
    href: "/",
    label: "Home",
    matchExact: true,
    matchPrefixes: ["/product"],
  },
  {
    href: "/scan",
    label: "Scan",
    matchPrefixes: ["/scan"],
  },
  {
    href: "/compare",
    label: "Compare",
    matchPrefixes: ["/compare"],
  },
  {
    href: "/about/scoring",
    label: "How it works",
    shortLabel: "Guide",
    matchPrefixes: ["/about/scoring"],
  },
];

export function Header() {
  return (
    <header className="sticky top-0 z-30 border-b border-border/80 bg-background/92 backdrop-blur-md">
      <div className="mx-auto flex h-14 max-w-6xl items-center justify-between gap-1 px-2.5 sm:h-16 sm:gap-4 sm:px-6">
        <Link
          href="/"
          aria-label="OWL's Nest home"
          className="inline-flex shrink-0 items-center rounded-lg py-1 outline-none focus-visible:ring-2 focus-visible:ring-ring"
        >
          <OwlsNestHorizontalLogo className="h-8 w-auto sm:h-10" />
        </Link>

        <div className="flex min-w-0 items-center gap-1 sm:gap-2">
          <Suspense
            fallback={<HeaderNavList items={HEADER_NAV_ITEMS} pathname={null} />}
          >
            <HeaderNav items={HEADER_NAV_ITEMS} />
          </Suspense>

          <ThemeToggle className="ml-0.5 rounded-full" />
        </div>
      </div>
    </header>
  );
}
