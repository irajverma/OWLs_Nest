import type { MetadataRoute } from "next";
import { resolveSiteBaseUrl } from "../lib/metadata";

const PUBLIC_STATIC_PATHS = [
  { path: "/", changeFrequency: "weekly" as const, priority: 1.0 },
  { path: "/scan", changeFrequency: "monthly" as const, priority: 0.8 },
  { path: "/compare", changeFrequency: "monthly" as const, priority: 0.8 },
  { path: "/about/scoring", changeFrequency: "monthly" as const, priority: 0.7 },
  { path: "/product/8901058003017", changeFrequency: "weekly" as const, priority: 0.6 },
  { path: "/product/89080795", changeFrequency: "weekly" as const, priority: 0.6 },
  { path: "/product/8901414000056", changeFrequency: "weekly" as const, priority: 0.6 },
];

export default function sitemap(): MetadataRoute.Sitemap {
  const siteOrigin = resolveSiteBaseUrl().origin;
  return PUBLIC_STATIC_PATHS.map((entry) => ({
    url: `${siteOrigin}${entry.path}`,
    changeFrequency: entry.changeFrequency,
    priority: entry.priority,
  }));
}
