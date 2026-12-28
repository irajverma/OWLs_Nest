"use client";

import { Suspense } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { cn } from "cn";
import { OwlMark } from "@/components/ui/owl-mark";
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
    label: "Lookup",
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
      className="flex items-center gap-0.5 sm:gap-1"
    >
      {NAV_ITEMS.map((item) => {
        const active = pathname !== null && item.isActive(pathname);
        return (
          <Link
            key={item.href}
            href={item.href}
            aria-current={active ? "page" : undefined}
            className={cn(
              "whitespace-nowrap rounded-lg px-1.5 py-1 text-[11px] font-medium transition-colors outline-none focus-visible:ring-2 focus-visible:ring-ring sm:px-3 sm:py-1.5 sm:text-sm",
              active
                ? "bg-accent text-accent-foreground font-semibold"
                : "text-muted-foreground hover:bg-muted/70 hover:text-foreground"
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
    <header className="sticky top-0 z-30 border-b border-border/90 bg-background/90 backdrop-blur-md">
      <div className="mx-auto flex h-14 max-w-6xl items-center justify-between gap-1.5 px-2.5 sm:h-16 sm:gap-4 sm:px-6">
        <Link
          href="/"
          className="inline-flex shrink-0 items-center gap-1.5 rounded-lg py-1 outline-none focus-visible:ring-2 focus-visible:ring-ring sm:gap-2"
        >
          <span
            aria-hidden="true"
            className="inline-flex size-7 items-center justify-center rounded-lg border border-primary/20 bg-accent text-primary shadow-2xs sm:size-9"
          >
            <OwlMark className="size-4 sm:size-5" />
          </span>
          <div className="flex flex-col leading-none">
            <span className="font-heading text-[13px] font-bold tracking-tight text-foreground sm:text-base">
              OWL&apos;s Nest
            </span>
            <span className="hidden text-[11px] text-muted-foreground sm:block">
              Nutrition &amp; Label Intelligence
            </span>
          </div>
        </Link>

        <div className="flex min-w-0 items-center gap-1 sm:gap-2">
          <Suspense fallback={<NavLinkList pathname={null} />}>
            <ActiveNavLinks />
          </Suspense>

          <ThemeToggle className="ml-0.5" />
        </div>
      </div>
    </header>
  );
}
