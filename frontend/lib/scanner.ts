/**
 * Pure M2 camera barcode scanner helpers (zero React/DOM dependencies).
 * Enforces D-007 (BarcodeDetector primary + @zxing/browser fallback) and
 * strict EAN-8 / UPC-A / EAN-13 format gating with mandatory format metadata.
 */

import { safeValidateBarcode, type ValidatedBarcode } from "./barcode";
import type { BarcodeFormat } from "./types";

export const ALLOWED_NATIVE_BARCODE_FORMATS = [
  "ean_8",
  "upc_a",
  "ean_13",
] as const;

export type NativeBarcodeFormat = (typeof ALLOWED_NATIVE_BARCODE_FORMATS)[number];

const ALLOWED_NATIVE_FORMAT_SET = new Set<string>(ALLOWED_NATIVE_BARCODE_FORMATS);

/** Numeric ZXing BarcodeFormat values verified from @zxing/library@0.23 / @zxing/browser@0.2.1. */
const ZXING_FORMAT_CODES = {
  EAN_8: 6,
  EAN_13: 7,
  UPC_A: 14,
  UPC_E: 15,
} as const;

export interface DetectedBarcodeLike {
  rawValue?: string;
  format?: string;
}

export interface BarcodeDetectorLike {
  detect(source: unknown): Promise<DetectedBarcodeLike[]>;
}

export interface BarcodeDetectorConstructorLike {
  new (options?: { formats?: string[] }): BarcodeDetectorLike;
  getSupportedFormats?: () => Promise<string[]>;
}

export interface ZxingFormatEnumLike {
  EAN_8: number;
  UPC_A: number;
  EAN_13: number;
  UPC_E?: number;
}

export interface ZxingReaderLike {
  possibleFormats: number[];
}

export type PreferredFacingMode = "environment" | "user";

export type CameraDirection = "environment" | "user" | "unknown";

export type CameraVerificationStatus = "verified" | "unverified" | "mismatch";

export type CameraEnvironmentStatus =
  | "ready"
  | "insecure_context"
  | "camera_api_unavailable";

export type CameraErrorKind =
  | "permission_denied"
  | "preferred_camera_unavailable"
  | "no_camera"
  | "camera_in_use"
  | "stream_error";

export interface CameraVerificationResult {
  status: CameraVerificationStatus;
  requestedFacingMode: PreferredFacingMode | null;
  actualDirection: CameraDirection;
  deviceId: string | null;
  label: string | null;
}

export interface DeviceClassificationEnv {
  mobileHint?: boolean | null;
  userAgent?: string;
  maxTouchPoints?: number;
}

export type NativeDecoderProbeResult =
  | {
      status: "native_ready";
      supportedFormats: NativeBarcodeFormat[];
    }
  | {
      status: "native_detector_unavailable";
    }
  | {
      status: "native_formats_unsupported";
      reportedFormats: string[];
    }
  | {
      status: "native_init_failed";
      reason: string;
    };

export type ScannedBarcodeResult =
  | {
      ok: true;
      barcode: ValidatedBarcode;
    }
  | {
      ok: false;
      reason: "unsupported_format" | "invalid_barcode";
      message: string;
    };

export const DEFAULT_SCAN_HINT_COOLDOWN_MS = 1500;

export function checkCameraEnvironment(env?: {
  isSecureContext?: boolean;
  hasGetUserMedia?: boolean;
}): CameraEnvironmentStatus {
  const isSecure =
    env?.isSecureContext !== undefined
      ? env.isSecureContext
      : typeof window !== "undefined"
        ? window.isSecureContext
        : false;

  if (!isSecure) {
    return "insecure_context";
  }

  const hasMedia =
    env?.hasGetUserMedia !== undefined
      ? env.hasGetUserMedia
      : typeof navigator !== "undefined" &&
        typeof navigator.mediaDevices?.getUserMedia === "function";

  if (!hasMedia) {
    return "camera_api_unavailable";
  }

  return "ready";
}

const MOBILE_USER_AGENT_RE =
  /Android|webOS|iPhone|iPad|iPod|BlackBerry|IEMobile|Opera Mini/i;
const REAR_CAMERA_LABEL_RE = /\b(back|rear|environment)\b/i;
const FRONT_CAMERA_LABEL_RE = /\b(front|user|facetime|selfie)\b/i;

export function detectPreferredFacingMode(
  env?: DeviceClassificationEnv
): PreferredFacingMode {
  const nav =
    typeof navigator !== "undefined"
      ? (navigator as Navigator & { userAgentData?: { mobile?: boolean } })
      : undefined;

  const mobileHint =
    env && "mobileHint" in env ? env.mobileHint : nav?.userAgentData?.mobile;
  if (typeof mobileHint === "boolean") {
    return mobileHint ? "environment" : "user";
  }

  const userAgent = env?.userAgent ?? nav?.userAgent ?? "";
  if (MOBILE_USER_AGENT_RE.test(userAgent)) {
    return "environment";
  }

  const maxTouchPoints = env?.maxTouchPoints ?? nav?.maxTouchPoints ?? 0;
  if (/Macintosh/i.test(userAgent) && maxTouchPoints > 1) {
    return "environment";
  }

  return "user";
}

export function inferCameraDirection(
  settingsFacingMode?: string | null,
  label?: string | null
): CameraDirection {
  if (typeof settingsFacingMode === "string") {
    const normalizedFacing = settingsFacingMode.trim().toLowerCase();
    if (normalizedFacing === "environment" || normalizedFacing === "user") {
      return normalizedFacing;
    }
  }

  if (typeof label === "string") {
    const trimmedLabel = label.trim();
    if (trimmedLabel !== "") {
      if (REAR_CAMERA_LABEL_RE.test(trimmedLabel)) {
        return "environment";
      }
      if (FRONT_CAMERA_LABEL_RE.test(trimmedLabel)) {
        return "user";
      }
    }
  }

  return "unknown";
}

export interface VerifySelectedCameraInput {
  requestedFacingMode: PreferredFacingMode | null;
  settingsFacingMode?: string | null;
  trackLabel?: string | null;
  matchedDeviceLabel?: string | null;
  deviceId?: string | null;
  expectedDeviceId?: string | null;
}

export function verifySelectedCamera(
  input: VerifySelectedCameraInput
): CameraVerificationResult {
  const label =
    input.trackLabel?.trim() || input.matchedDeviceLabel?.trim() || null;
  const deviceId = input.deviceId?.trim() || null;
  const actualDirection = inferCameraDirection(input.settingsFacingMode, label);

  if (input.expectedDeviceId) {
    const expectedId = input.expectedDeviceId.trim();
    const status: CameraVerificationStatus =
      deviceId !== null && deviceId !== expectedId
        ? "mismatch"
        : actualDirection === "unknown"
          ? "unverified"
          : "verified";
    return {
      status,
      requestedFacingMode: null,
      actualDirection,
      deviceId,
      label,
    };
  }

  const requested = input.requestedFacingMode;
  const status: CameraVerificationStatus =
    requested === null || actualDirection === "unknown"
      ? "unverified"
      : actualDirection === requested
        ? "verified"
        : "mismatch";

  return {
    status,
    requestedFacingMode: requested,
    actualDirection,
    deviceId,
    label,
  };
}

export function selectAllowedNativeFormats(
  reportedFormats: readonly string[]
): NativeBarcodeFormat[] {
  const unique: NativeBarcodeFormat[] = [];
  for (const fmt of reportedFormats) {
    const normalized = fmt.trim().toLowerCase();
    if (
      ALLOWED_NATIVE_FORMAT_SET.has(normalized) &&
      !unique.includes(normalized as NativeBarcodeFormat)
    ) {
      unique.push(normalized as NativeBarcodeFormat);
    }
  }
  return unique;
}

export async function probeNativeDecoderCapability(
  detectorCtor?: BarcodeDetectorConstructorLike | null
): Promise<NativeDecoderProbeResult> {
  if (!detectorCtor) {
    return { status: "native_detector_unavailable" };
  }

  try {
    if (typeof detectorCtor.getSupportedFormats === "function") {
      const reportedFormats = await detectorCtor.getSupportedFormats();
      const supportedFormats = selectAllowedNativeFormats(reportedFormats);
      if (supportedFormats.length === 0) {
        return {
          status: "native_formats_unsupported",
          reportedFormats: [...reportedFormats],
        };
      }
      return {
        status: "native_ready",
        supportedFormats,
      };
    }

    // Fallback when browser exposes BarcodeDetector without getSupportedFormats():
    // attempt construction with strict food-retail formats only.
    new detectorCtor({ formats: [...ALLOWED_NATIVE_BARCODE_FORMATS] });
    return {
      status: "native_ready",
      supportedFormats: [...ALLOWED_NATIVE_BARCODE_FORMATS],
    };
  } catch (err: unknown) {
    return {
      status: "native_init_failed",
      reason:
        err instanceof Error && err.message.trim() !== ""
          ? err.message
          : "Native BarcodeDetector initialization failed.",
    };
  }
}

/**
 * Configures @zxing/browser `BrowserMultiFormatReader` strictly with
 * EAN-8, UPC-A, and EAN-13, explicitly excluding UPC-E and 2D/other formats.
 */
export function configureZxingReader(
  reader: ZxingReaderLike,
  barcodeFormat: ZxingFormatEnumLike
): number[] {
  const allowedFormats = [
    barcodeFormat.EAN_8,
    barcodeFormat.UPC_A,
    barcodeFormat.EAN_13,
  ];
  reader.possibleFormats = allowedFormats;
  return allowedFormats;
}

export function classifyCameraError(error: unknown): CameraErrorKind {
  const name =
    error !== null &&
    typeof error === "object" &&
    "name" in error &&
    typeof (error as { name: unknown }).name === "string"
      ? (error as { name: string }).name
      : "";

  switch (name) {
    case "NotAllowedError":
    case "PermissionDeniedError":
      return "permission_denied";
    case "OverconstrainedError":
    case "ConstraintNotSatisfiedError":
      return "preferred_camera_unavailable";
    case "NotFoundError":
    case "DevicesNotFoundError":
      return "no_camera";
    case "NotReadableError":
    case "AbortError":
    case "TrackStartError":
      return "camera_in_use";
    default:
      return "stream_error";
  }
}

function resolveCanonicalScannedFormat(
  detectedFormat: unknown
): BarcodeFormat | null {
  if (typeof detectedFormat === "number") {
    if (detectedFormat === ZXING_FORMAT_CODES.EAN_8) {
      return "EAN_8";
    }
    if (detectedFormat === ZXING_FORMAT_CODES.UPC_A) {
      return "UPC_A";
    }
    if (detectedFormat === ZXING_FORMAT_CODES.EAN_13) {
      return "EAN_13";
    }
    return null;
  }

  if (typeof detectedFormat !== "string") {
    return null;
  }

  const normalized = detectedFormat.trim().toLowerCase();
  if (normalized === "ean_8" || normalized === "ean-8") {
    return "EAN_8";
  }
  if (normalized === "upc_a" || normalized === "upc-a") {
    return "UPC_A";
  }
  if (normalized === "ean_13" || normalized === "ean-13") {
    return "EAN_13";
  }
  return null;
}

/**
 * Validates camera-decoded barcode output.
 * Detected format metadata is MANDATORY: missing, unknown, UPC-E, or any
 * unsupported format is rejected BEFORE `safeValidateBarcode()` runs.
 */
export function normalizeScannedBarcode(
  rawValue: unknown,
  detectedFormat: unknown
): ScannedBarcodeResult {
  const canonicalFormat = resolveCanonicalScannedFormat(detectedFormat);
  if (canonicalFormat === null) {
    return {
      ok: false,
      reason: "unsupported_format",
      message:
        "Unsupported or unverified barcode format. Scan an EAN-8, UPC-A, or EAN-13 packaged food barcode.",
    };
  }

  const validation = safeValidateBarcode(rawValue);
  if (!validation.ok) {
    return {
      ok: false,
      reason: "invalid_barcode",
      message: validation.message,
    };
  }

  if (validation.barcode.barcodeFormat !== canonicalFormat) {
    return {
      ok: false,
      reason: "unsupported_format",
      message: `Decoded barcode length (${validation.barcode.barcodeFormat}) does not match reported format (${canonicalFormat}).`,
    };
  }

  return {
    ok: true,
    barcode: validation.barcode,
  };
}

export function shouldThrottleScanHint(
  lastShownAtMs: number | null,
  nowMs: number,
  cooldownMs: number = DEFAULT_SCAN_HINT_COOLDOWN_MS
): boolean {
  if (lastShownAtMs === null) {
    return false;
  }
  return nowMs - lastShownAtMs < cooldownMs;
}

export const RECENT_SCAN_STORAGE_KEY = "owls_nest:recent_scan";

export interface RecentScanRecord {
  barcode: string;
  barcodeFormat: BarcodeFormat;
  gtin14: string;
  scannedAt: string;
}

function resolveSessionStorage(
  explicitStorage?: Pick<Storage, "getItem" | "setItem"> | null
): Pick<Storage, "getItem" | "setItem"> | null {
  if (explicitStorage !== undefined) {
    return explicitStorage;
  }
  if (typeof window === "undefined") {
    return null;
  }
  try {
    return window.sessionStorage;
  } catch {
    return null;
  }
}

const recentScanListeners = new Set<() => void>();
let cachedRecentScanRaw: string | null | undefined = undefined;
let cachedRecentScanValue: RecentScanRecord | null = null;

function notifyRecentScanListeners() {
  for (const listener of recentScanListeners) {
    listener();
  }
}

export function subscribeRecentScan(listener: () => void): () => void {
  recentScanListeners.add(listener);
  if (typeof window !== "undefined") {
    window.addEventListener("storage", listener);
    window.addEventListener("pageshow", listener);
  }
  return () => {
    recentScanListeners.delete(listener);
    if (typeof window !== "undefined") {
      window.removeEventListener("storage", listener);
      window.removeEventListener("pageshow", listener);
    }
  };
}

export function getRecentScanSnapshot(): RecentScanRecord | null {
  const target = resolveSessionStorage();
  if (!target) {
    return null;
  }
  try {
    const raw = target.getItem(RECENT_SCAN_STORAGE_KEY);
    if (raw === cachedRecentScanRaw) {
      return cachedRecentScanValue;
    }
    cachedRecentScanRaw = raw;
    cachedRecentScanValue = loadRecentScan(target);
    return cachedRecentScanValue;
  } catch {
    return null;
  }
}

export function saveRecentScan(
  barcode: ValidatedBarcode,
  storage?: Pick<Storage, "getItem" | "setItem"> | null,
  scannedAt: string = new Date().toISOString()
): RecentScanRecord {
  const record: RecentScanRecord = {
    barcode: barcode.submitted,
    barcodeFormat: barcode.barcodeFormat,
    gtin14: barcode.gtin14,
    scannedAt,
  };
  const target = resolveSessionStorage(storage);
  if (target) {
    try {
      const raw = JSON.stringify(record);
      target.setItem(RECENT_SCAN_STORAGE_KEY, raw);
      if (storage === undefined) {
        cachedRecentScanRaw = raw;
        cachedRecentScanValue = record;
        notifyRecentScanListeners();
      }
    } catch {
      // Ignore storage quota / privacy-mode errors.
    }
  }
  return record;
}

export function loadRecentScan(
  storage?: Pick<Storage, "getItem" | "setItem"> | null
): RecentScanRecord | null {
  const target = resolveSessionStorage(storage);
  if (!target) {
    return null;
  }
  try {
    const raw = target.getItem(RECENT_SCAN_STORAGE_KEY);
    if (!raw) {
      return null;
    }
    const parsed = JSON.parse(raw) as Partial<RecentScanRecord> | null;
    if (
      !parsed ||
      typeof parsed !== "object" ||
      typeof parsed.barcode !== "string" ||
      typeof parsed.scannedAt !== "string" ||
      parsed.scannedAt.trim() === ""
    ) {
      return null;
    }
    const validated = safeValidateBarcode(parsed.barcode);
    if (!validated.ok) {
      return null;
    }
    return {
      barcode: validated.barcode.submitted,
      barcodeFormat: validated.barcode.barcodeFormat,
      gtin14: validated.barcode.gtin14,
      scannedAt: parsed.scannedAt,
    };
  } catch {
    return null;
  }
}
