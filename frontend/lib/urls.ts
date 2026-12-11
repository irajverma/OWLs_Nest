/**
 * Client-safe URL validation helpers with zero server or API client imports.
 */

/**
 * Restricts external product image URLs to explicit `http:` / `https:` schemes.
 */
export function isSafeHttpUrl(url: string | null): url is string {
  if (typeof url !== "string" || url.trim() === "") {
    return false;
  }
  try {
    const parsed = new URL(url.trim());
    return parsed.protocol === "https:" || parsed.protocol === "http:";
  } catch {
    return false;
  }
}
