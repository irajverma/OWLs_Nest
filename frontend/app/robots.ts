import type { MetadataRoute } from "next";
import { resolveSiteBaseUrl } from "../lib/metadata";

export default function robots(): MetadataRoute.Robots {
  const siteOrigin = resolveSiteBaseUrl().origin;
  return {
    rules: [
      {
        userAgent: "*",
        allow: ["/", "/scan", "/compare", "/about/scoring", "/product/"],
        disallow: ["/api/"],
      },
    ],
    sitemap: `${siteOrigin}/sitemap.xml`,
  };
}
