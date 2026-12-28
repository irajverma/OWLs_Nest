"use client";

import { Suspense } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { cn } from "cn";
import { OwlsNestHorizontalLogo } from "@/components/ui/owl-mark";
import { ThemeToggle } from "@/components/ui/theme-toggle";

interface NavItem {
  href: string;
  label: string;
  shortLabel?: string;
  isActive: (pathname: string) => boolean;
}

const NAV_ITEMS: readonly NavItem[] = [
  {
    href: "/",
    label: "Home",
    isActive: (p) => p === "/" || p.startsWith("/product"),
  },
  {
    href: "/scan",
    label: "Scan",
    isActive: (p) => p.startsWith("/scan"),
  },
  {
    href: "/compare",
    label: "Compare",
    isActive: (p) => p.startsWith("/compare"),
  },
  {
    href: "/about/scoring",
    label: "Methodology",
    shortLabel: "Scoring",
    isActive: (p) => p.startsWith("/about/scoring"),
  },
];

function NavLinkList({ pathname }: { pathname: string | null }) {
  return (
    <nav
      aria-label="Primary navigation"
      className="flex items-center gap-0.5 sm:gap-1.5"
    >
      {NAV_ITEMS.map((item) => {
        const active = pathname !== null && item.isActive(pathname);
        return (
          <Link
            key={item.href}
            href={item.href}
            aria-current={active ? "page" : undefined}
            className={cn(
              "whitespace-nowrap rounded-full px-1.5 py-1 text-[11px] font-semibold transition-colors outline-none focus-visible:ring-2 focus-visible:ring-ring sm:px-3.5 sm:py-1.5 sm:text-sm",
              active
                ? "bg-accent text-accent-foreground"
                : "text-muted-foreground hover:bg-card/80 hover:text-foreground"
            )}
          >
            {item.shortLabel ? (
              <>
                <span className="sm:hidden">{item.shortLabel}</span>
                <span className="hidden sm:inline">{item.label}</span>
              </>
            ) : (
              item.label
            )}
          </Link>
        );
      })}
    </nav>
  );
}

function ActiveNavLinks() {
  const pathname = usePathname() || "/";
  return <NavLinkList pathname={pathname} />;
}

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
          <Suspense fallback={<NavLinkList pathname={null} />}>
            <ActiveNavLinks />
          </Suspense>

          <ThemeToggle className="ml-0.5 rounded-full" />
        </div>
      </div>
    </header>
  );
}
