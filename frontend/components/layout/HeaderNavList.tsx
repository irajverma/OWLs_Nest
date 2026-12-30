import Link from "next/link";
import { cn } from "cn";

export interface HeaderNavItem {
  href: string;
  label: string;
  shortLabel?: string;
  matchExact?: boolean;
  matchPrefixes?: readonly string[];
}

function isNavItemActive(item: HeaderNavItem, pathname: string): boolean {
  if (item.matchExact && pathname === item.href) {
    return true;
  }
  return Boolean(
    item.matchPrefixes?.some((prefix) => pathname.startsWith(prefix))
  );
}

export function HeaderNavList({
  items,
  pathname,
}: {
  items: readonly HeaderNavItem[];
  pathname: string | null;
}) {
  return (
    <nav
      aria-label="Primary navigation"
      className="flex items-center gap-0.5 sm:gap-1.5"
    >
      {items.map((item) => {
        const active = pathname !== null && isNavItemActive(item, pathname);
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
