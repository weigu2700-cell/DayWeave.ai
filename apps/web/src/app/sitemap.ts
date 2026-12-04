import type { MetadataRoute } from "next";
import { publicPages, siteOrigin } from "./_seo/site";

export default function sitemap(): MetadataRoute.Sitemap {
  if (!siteOrigin) return [];
  return Object.keys(publicPages).map((path) => ({ url: new URL(path, siteOrigin).href }));
}
