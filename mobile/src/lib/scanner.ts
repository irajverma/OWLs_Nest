/**
 * Mobile native camera barcode validation helpers (matching web scanner safety).
 * Supports EAN-8, UPC-A, and EAN-13 strictly; rejects UPC-E and duplicate rapid scans.
 */

import { safeValidateBarcode, type ValidatedBarcode } from "./barcode";

export const ALLOWED_MOBILE_BARCODE_TYPES = ["ean8", "ean13", "upc_a"] as const;

export type MobileScanFormat = (typeof ALLOWED_MOBILE_BARCODE_TYPES)[number];

const ALLOWED_SCAN_SET = new Set<string>(ALLOWED_MOBILE_BARCODE_TYPES);

export type MobileScannedResult =
  | {
      accepted: true;
      barcode: ValidatedBarcode;
    }
  | {
      accepted: false;
      reason: "unsupported_format" | "invalid_barcode";
      message: string;
    };

export function normalizeMobileScannedBarcode(
  rawData: string,
  symbologyType: string
): MobileScannedResult {
  const normalizedType = symbologyType.trim().toLowerCase().replace(/-/g, "_");
  if (!ALLOWED_SCAN_SET.has(normalizedType)) {
    return {
      accepted: false,
      reason: "unsupported_format",
      message: `Unsupported barcode format '${symbologyType}'. Point camera at EAN-8, UPC-A, or EAN-13.`,
    };
  }
  const validated = safeValidateBarcode(rawData);
  if (!validated.ok) {
    return {
      accepted: false,
      reason: "invalid_barcode",
      message: validated.message,
    };
  }
  return { accepted: true, barcode: validated.barcode };
}

export function shouldThrottleScan(
  lastKey: string | null,
  lastAtMs: number,
  nextKey: string,
  nowMs: number,
  cooldownMs: number = 2200
): boolean {
  return lastKey !== null && lastKey === nextKey && nowMs - lastAtMs < cooldownMs;
}
