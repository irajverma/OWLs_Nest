import test from "node:test";
import assert from "node:assert/strict";
import { BarcodeFormat, BrowserMultiFormatReader } from "@zxing/browser";

import {
  ALLOWED_NATIVE_BARCODE_FORMATS,
  checkCameraEnvironment,
  classifyCameraError,
  configureZxingReader,
  detectPreferredFacingMode,
  inferCameraDirection,
  loadRecentScan,
  normalizeScannedBarcode,
  probeNativeDecoderCapability,
  RECENT_SCAN_STORAGE_KEY,
  saveRecentScan,
  selectAllowedNativeFormats,
  shouldThrottleScanHint,
  verifySelectedCamera,
  type BarcodeDetectorConstructorLike,
} from "../lib/scanner";
import { safeValidateBarcode } from "../lib/barcode";

test("checkCameraEnvironment distinguishes insecure context, missing camera API, and ready", () => {
  assert.equal(
    checkCameraEnvironment({ isSecureContext: false, hasGetUserMedia: true }),
    "insecure_context"
  );
  assert.equal(
    checkCameraEnvironment({ isSecureContext: true, hasGetUserMedia: false }),
    "camera_api_unavailable"
  );
  assert.equal(
    checkCameraEnvironment({ isSecureContext: true, hasGetUserMedia: true }),
    "ready"
  );
});

test("selectAllowedNativeFormats keeps only ean_8, upc_a, and ean_13 and excludes upc_e", () => {
  assert.deepEqual(ALLOWED_NATIVE_BARCODE_FORMATS, ["ean_8", "upc_a", "ean_13"]);
  assert.deepEqual(
    selectAllowedNativeFormats(["qr_code", "upc_e", "EAN_13", "upc_a", "ean_8", "ean_13"]),
    ["ean_13", "upc_a", "ean_8"]
  );
  assert.deepEqual(selectAllowedNativeFormats(["upc_e", "qr_code"]), []);
});

test("probeNativeDecoderCapability handles unavailable, unsupported formats, init failure, and ready", async () => {
  assert.deepEqual(await probeNativeDecoderCapability(null), {
    status: "native_detector_unavailable",
  });

  const unsupportedCtor: BarcodeDetectorConstructorLike = class {
    static async getSupportedFormats() {
      return ["qr_code", "upc_e"];
    }
    async detect() {
      return [];
    }
  };
  assert.deepEqual(await probeNativeDecoderCapability(unsupportedCtor), {
    status: "native_formats_unsupported",
    reportedFormats: ["qr_code", "upc_e"],
  });

  const throwingFormatsCtor: BarcodeDetectorConstructorLike = class {
    static async getSupportedFormats(): Promise<string[]> {
      throw new Error("Hardware backend unavailable");
    }
    async detect() {
      return [];
    }
  };
  const failedFormats = await probeNativeDecoderCapability(throwingFormatsCtor);
  assert.equal(failedFormats.status, "native_init_failed");

  const throwingConstructCtor: BarcodeDetectorConstructorLike = class {
    constructor() {
      throw new Error("Unsupported options");
    }
    async detect() {
      return [];
    }
  };
  const failedConstruct = await probeNativeDecoderCapability(throwingConstructCtor);
  assert.equal(failedConstruct.status, "native_init_failed");

  const readyCtor: BarcodeDetectorConstructorLike = class {
    static async getSupportedFormats() {
      return ["upc_e", "ean_13", "upc_a", "ean_8", "code_128"];
    }
    async detect() {
      return [];
    }
  };
  assert.deepEqual(await probeNativeDecoderCapability(readyCtor), {
    status: "native_ready",
    supportedFormats: ["ean_13", "upc_a", "ean_8"],
  });
});

test("configureZxingReader configures BrowserMultiFormatReader strictly with EAN-8, UPC-A, and EAN-13 only", () => {
  const realReader = new BrowserMultiFormatReader();
  const configured = configureZxingReader(realReader, BarcodeFormat);

  assert.deepEqual(configured, [
    BarcodeFormat.EAN_8,
    BarcodeFormat.UPC_A,
    BarcodeFormat.EAN_13,
  ]);
  assert.equal(configured.includes(BarcodeFormat.UPC_E), false);
  assert.deepEqual(Array.from(realReader.hints.values()).flat(), [
    BarcodeFormat.EAN_8,
    BarcodeFormat.UPC_A,
    BarcodeFormat.EAN_13,
  ]);
});

test("classifyCameraError maps DOMException names accurately", () => {
  const makeErr = (name: string) => Object.assign(new Error("msg"), { name });

  assert.equal(classifyCameraError(makeErr("NotAllowedError")), "permission_denied");
  assert.equal(classifyCameraError(makeErr("PermissionDeniedError")), "permission_denied");
  assert.equal(classifyCameraError(makeErr("NotFoundError")), "no_camera");
  assert.equal(classifyCameraError(makeErr("DevicesNotFoundError")), "no_camera");
  assert.equal(classifyCameraError(makeErr("NotReadableError")), "camera_in_use");
  assert.equal(classifyCameraError(makeErr("AbortError")), "camera_in_use");
  assert.equal(
    classifyCameraError(makeErr("OverconstrainedError")),
    "preferred_camera_unavailable"
  );
  assert.equal(
    classifyCameraError(makeErr("ConstraintNotSatisfiedError")),
    "preferred_camera_unavailable"
  );
  assert.equal(classifyCameraError(new Error("generic")), "stream_error");
});

test("normalizeScannedBarcode requires valid format metadata and blocks UPC-E, missing, unknown, and unsupported formats", () => {
  // Missing / empty format metadata must fail even for a valid 8-digit EAN-8 string
  for (const missingFormat of [null, undefined, "", "   "]) {
    const res = normalizeScannedBarcode("96385074", missingFormat);
    assert.equal(res.ok, false);
    if (!res.ok) {
      assert.equal(res.reason, "unsupported_format");
    }
  }

  // Unknown or unsupported format metadata rejected before safeValidateBarcode
  for (const badFormat of ["unknown", "qr_code", "code_128", BarcodeFormat.QR_CODE]) {
    const res = normalizeScannedBarcode("3017620422003", badFormat);
    assert.equal(res.ok, false);
    if (!res.ok) {
      assert.equal(res.reason, "unsupported_format");
    }
  }

  // 8-digit UPC-E result MUST NOT slip into EAN-8 lookup
  for (const upceFormat of ["upc_e", "UPC_E", BarcodeFormat.UPC_E]) {
    const res = normalizeScannedBarcode("01234565", upceFormat);
    assert.equal(res.ok, false);
    if (!res.ok) {
      assert.equal(res.reason, "unsupported_format");
    }
  }

  // Format vs length mismatch rejected
  const mismatch = normalizeScannedBarcode("96385074", "upc_a");
  assert.equal(mismatch.ok, false);
  if (!mismatch.ok) {
    assert.equal(mismatch.reason, "unsupported_format");
  }

  // Valid EAN-8, UPC-A, and EAN-13 with explicit format metadata succeed
  const ean8 = normalizeScannedBarcode("96385074", "ean_8");
  assert.equal(ean8.ok, true);
  if (ean8.ok) {
    assert.equal(ean8.barcode.barcodeFormat, "EAN_8");
    assert.equal(ean8.barcode.submitted, "96385074");
    assert.equal(ean8.barcode.gtin14, "00000096385074");
  }

  const upca = normalizeScannedBarcode("012345678905", BarcodeFormat.UPC_A);
  assert.equal(upca.ok, true);
  if (upca.ok) {
    assert.equal(upca.barcode.barcodeFormat, "UPC_A");
    assert.equal(upca.barcode.gtin14, "00012345678905");
  }

  const ean13 = normalizeScannedBarcode("3017620422003", BarcodeFormat.EAN_13);
  assert.equal(ean13.ok, true);
  if (ean13.ok) {
    assert.equal(ean13.barcode.barcodeFormat, "EAN_13");
    assert.equal(ean13.barcode.gtin14, "03017620422003");
  }

  // Invalid check digit or non-digit / non-ASCII values with valid format rejected by safeValidateBarcode
  const badCheck = normalizeScannedBarcode("3017620422000", "ean_13");
  assert.equal(badCheck.ok, false);
  if (!badCheck.ok) {
    assert.equal(badCheck.reason, "invalid_barcode");
  }

  for (const badValue of ["301762042200A", "3017-620422003", "٣٠١٧٦٢٠٤٢٢٠٠٣"]) {
    const res = normalizeScannedBarcode(badValue, "ean_13");
    assert.equal(res.ok, false);
    if (!res.ok) {
      assert.equal(res.reason, "invalid_barcode");
    }
  }
});

test("shouldThrottleScanHint throttles repeated hints within cooldown window", () => {
  assert.equal(shouldThrottleScanHint(null, 1000), false);
  assert.equal(shouldThrottleScanHint(1000, 2000, 1500), true);
  assert.equal(shouldThrottleScanHint(1000, 2500, 1500), false);
});

test("detectPreferredFacingMode classifies mobile vs desktop without using touchscreen alone", () => {
  assert.equal(
    detectPreferredFacingMode({
      mobileHint: true,
      userAgent: "Mozilla/5.0 (Windows NT 10.0; Win64; x64)",
    }),
    "environment"
  );
  assert.equal(
    detectPreferredFacingMode({
      mobileHint: false,
      userAgent: "Mozilla/5.0 (Linux; Android 14; Pixel 8)",
    }),
    "user"
  );
  assert.equal(
    detectPreferredFacingMode({
      userAgent: "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X)",
      maxTouchPoints: 5,
    }),
    "environment"
  );
  assert.equal(
    detectPreferredFacingMode({
      userAgent: "Mozilla/5.0 (Linux; Android 14; SM-S921B) AppleWebKit/537.36",
      maxTouchPoints: 5,
    }),
    "environment"
  );
  assert.equal(
    detectPreferredFacingMode({
      userAgent: "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)",
      maxTouchPoints: 5,
    }),
    "environment"
  );
  // Windows touchscreen laptop must remain user-facing
  assert.equal(
    detectPreferredFacingMode({
      userAgent: "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
      maxTouchPoints: 10,
    }),
    "user"
  );
  assert.equal(
    detectPreferredFacingMode({
      userAgent: "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)",
      maxTouchPoints: 0,
    }),
    "user"
  );
});

test("inferCameraDirection and verifySelectedCamera prioritize facingMode and distinguish verified, unverified, and mismatch", () => {
  assert.equal(inferCameraDirection("environment", "Front Label"), "environment");
  assert.equal(inferCameraDirection("user", "Back Label"), "user");
  assert.equal(inferCameraDirection(undefined, "camera2 0, facing back"), "environment");
  assert.equal(inferCameraDirection(undefined, "FaceTime HD Camera"), "user");
  assert.equal(inferCameraDirection(undefined, "USB Video Device"), "unknown");

  const verifiedRear = verifySelectedCamera({
    requestedFacingMode: "environment",
    settingsFacingMode: "environment",
    trackLabel: "Camera 0",
    deviceId: "rear-1",
  });
  assert.equal(verifiedRear.status, "verified");
  assert.equal(verifiedRear.actualDirection, "environment");

  const mismatchedFront = verifySelectedCamera({
    requestedFacingMode: "environment",
    settingsFacingMode: "user",
    trackLabel: "Front Camera",
    deviceId: "front-1",
  });
  assert.equal(mismatchedFront.status, "mismatch");
  assert.equal(mismatchedFront.actualDirection, "user");

  const unverifiedUnknown = verifySelectedCamera({
    requestedFacingMode: "user",
    settingsFacingMode: undefined,
    trackLabel: "fake_device_0",
    deviceId: "fake-0",
  });
  assert.equal(unverifiedUnknown.status, "unverified");
  assert.equal(unverifiedUnknown.actualDirection, "unknown");

  const explicitMismatch = verifySelectedCamera({
    requestedFacingMode: null,
    expectedDeviceId: "rear-1",
    settingsFacingMode: "environment",
    deviceId: "other-id",
  });
  assert.equal(explicitMismatch.status, "mismatch");
});

test("saveRecentScan and loadRecentScan persist valid scans and ignore corrupt or invalid storage entries", () => {
  const store = new Map<string, string>();
  const mockStorage = {
    getItem: (key: string) => store.get(key) ?? null,
    setItem: (key: string, value: string) => {
      store.set(key, value);
    },
  };

  const validated = safeValidateBarcode("8909081007163");
  assert.equal(validated.ok, true);
  if (!validated.ok) return;

  const saved = saveRecentScan(
    validated.barcode,
    mockStorage,
    "2026-12-28T00:00:00.000Z"
  );
  assert.deepEqual(saved, {
    barcode: "8909081007163",
    barcodeFormat: "EAN_13",
    gtin14: "08909081007163",
    scannedAt: "2026-12-28T00:00:00.000Z",
  });
  assert.deepEqual(loadRecentScan(mockStorage), saved);

  store.set(RECENT_SCAN_STORAGE_KEY, "{not-json");
  assert.equal(loadRecentScan(mockStorage), null);

  store.set(
    RECENT_SCAN_STORAGE_KEY,
    JSON.stringify({ barcode: "123", scannedAt: "2026-12-28T00:00:00.000Z" })
  );
  assert.equal(loadRecentScan(mockStorage), null);

  assert.equal(loadRecentScan(null), null);
});
