"use client";

import { usePathname } from "next/navigation";
import { HeaderNavList, type HeaderNavItem } from "@/components/layout/HeaderNavList";

export function HeaderNav({ items }: { items: readonly HeaderNavItem[] }) {
  const pathname = usePathname() || "/";
  return <HeaderNavList items={items} pathname={pathname} />;
}
