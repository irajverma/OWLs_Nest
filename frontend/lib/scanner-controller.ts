/**
 * Pure imperative camera-scanner lifecycle controller (zero React dependency).
 * Powers `useBarcodeDetector` and enforces strict session-scoped resource
 * ownership so stale async continuations can never tear down a newer session.
 */

import type { ValidatedBarcode } from "./barcode";
import {
  ALLOWED_NATIVE_BARCODE_FORMATS,
  type BarcodeDetectorConstructorLike,
  type CameraErrorKind,
  type CameraEnvironmentStatus,
  type CameraVerificationResult,
  checkCameraEnvironment,
  classifyCameraError,
  configureZxingReader,
  detectPreferredFacingMode,
  normalizeScannedBarcode,
  type PreferredFacingMode,
  probeNativeDecoderCapability,
  shouldThrottleScanHint,
  verifySelectedCamera,
  type ZxingFormatEnumLike,
  type ZxingReaderLike,
} from "./scanner";

export type ScannerEngine = "native" | "zxing";

export type ScannerStatus =
  | "idle"
  | "insecure_context"
  | "camera_api_unavailable"
  | "requesting_permission"
  | "permission_denied"
  | "preferred_camera_unavailable"
  | "no_camera"
  | "camera_in_use"
  | "stream_error"
  | "decoder_unavailable"
  | "scanning"
  | "detected";

export interface VideoDeviceOption {
  deviceId: string;
  label: string;
}

export interface MediaTrackLike {
  label?: string;
  stop(): void;
  getSettings?: () => { deviceId?: string; facingMode?: string };
}

export interface MediaStreamLike {
  getTracks(): MediaTrackLike[];
  getVideoTracks(): MediaTrackLike[];
}

export interface VideoElementLike {
  srcObject: MediaStreamLike | null;
  readyState: number;
  play(): Promise<void>;
  pause?: () => void;
}

export interface ZxingControlsLike {
  stop(): void;
}

export interface ZxingModuleLike {
  BarcodeFormat: ZxingFormatEnumLike;
  BrowserMultiFormatReader: new () => ZxingReaderLike & {
    decodeFromStream(
      stream: MediaStreamLike,
      preview: VideoElementLike,
      callback: (
        result:
          | { getText(): string; getBarcodeFormat(): number }
          | undefined
      ) => void
    ): Promise<ZxingControlsLike>;
  };
}

export interface ScannerControllerDeps {
  getVideoElement: () => VideoElementLike | null;
  checkEnvironment?: () => CameraEnvironmentStatus;
  getPreferredFacingMode?: () => PreferredFacingMode;
  getUserMedia: (constraints: MediaStreamConstraints) => Promise<MediaStreamLike>;
  enumerateDevices?: () => Promise<MediaDeviceInfo[]>;
  getBarcodeDetectorCtor?: () => BarcodeDetectorConstructorLike | null;
  loadZxing: () => Promise<ZxingModuleLike>;
  requestFrame: (cb: (now: number) => void) => number;
  cancelFrame: (handle: number) => void;
  nowMs?: () => number;
  onStatusChange: (status: ScannerStatus) => void;
  onEngineChange: (engine: ScannerEngine | null) => void;
  onCameraChange?: (camera: CameraVerificationResult | null) => void;
  onHintChange: (hint: string | null) => void;
  onDetected: (barcode: ValidatedBarcode) => void;
  onDevicesChange: (devices: VideoDeviceOption[], activeDeviceId: string | null) => void;
  onNavigate: (targetPath: string) => void;
}

interface SessionResources {
  id: number;
  stream: MediaStreamLike | null;
  zxingControls: ZxingControlsLike | null;
  rafHandle: number | null;
}

const NATIVE_DETECT_INTERVAL_MS = 150;
const MAX_CONSECUTIVE_NATIVE_ERRORS = 3;

export function stopMediaStream(stream: MediaStreamLike | null): void {
  if (!stream) {
    return;
  }
  for (const track of stream.getTracks()) {
    try {
      track.stop();
    } catch {
      // Ignore already-stopped track errors during cleanup.
    }
  }
}

export function createScannerSessionController(deps: ScannerControllerDeps) {
  let activeSession: SessionResources | null = null;
  let sessionCounter = 0;
  let mounted = true;
  let navigating = false;
  let lastHintAtMs: number | null = null;
  let status: ScannerStatus = "idle";
  let devices: VideoDeviceOption[] = [];
  let activeDeviceId: string | null = null;

  const getNowMs = deps.nowMs ?? (() => Date.now());

  function isSessionCurrent(session: SessionResources): boolean {
    return activeSession === session && mounted;
  }

  function setStatus(next: ScannerStatus) {
    status = next;
    if (mounted) {
      deps.onStatusChange(next);
    }
  }

  function teardownSession(session: SessionResources | null) {
    if (!session) {
      return;
    }
    if (session.rafHandle !== null) {
      deps.cancelFrame(session.rafHandle);
      session.rafHandle = null;
    }
    if (session.zxingControls !== null) {
      try {
        session.zxingControls.stop();
      } catch {
        // Ignore teardown errors if ZXing already stopped.
      }
      session.zxingControls = null;
    }
    const ownedStream = session.stream;
    if (ownedStream !== null) {
      stopMediaStream(ownedStream);
      session.stream = null;
    }
    const videoEl = deps.getVideoElement();
    if (
      videoEl !== null &&
      ownedStream !== null &&
      videoEl.srcObject === ownedStream
    ) {
      videoEl.srcObject = null;
      if (typeof videoEl.pause === "function") {
        try {
          videoEl.pause();
        } catch {
          // Ignore pause errors during teardown.
        }
      }
    }
    if (activeSession === session) {
      activeSession = null;
    }
  }

  function resetSession() {
    mounted = true;
    navigating = false;
    sessionCounter += 1;
    lastHintAtMs = null;
    activeDeviceId = null;
    devices = [];
    const prev = activeSession;
    activeSession = null;
    teardownSession(prev);
    deps.onEngineChange(null);
    deps.onCameraChange?.(null);
    deps.onHintChange(null);
    deps.onDevicesChange([], null);
    setStatus("idle");
  }

  function stopCamera() {
    sessionCounter += 1;
    activeDeviceId = null;
    const prev = activeSession;
    activeSession = null;
    teardownSession(prev);
    if (mounted) {
      deps.onEngineChange(null);
      deps.onCameraChange?.(null);
      deps.onHintChange(null);
      deps.onDevicesChange(devices, null);
      if (status !== "detected") {
        setStatus("idle");
      }
    }
  }

  function handleDecodedCandidate(
    rawValue: unknown,
    detectedFormat: unknown,
    session: SessionResources
  ) {
    if (!isSessionCurrent(session) || navigating) {
      return;
    }

    const normalized = normalizeScannedBarcode(rawValue, detectedFormat);
    if (!normalized.ok) {
      const nowMs = getNowMs();
      if (!shouldThrottleScanHint(lastHintAtMs, nowMs)) {
        lastHintAtMs = nowMs;
        deps.onHintChange(normalized.message);
      }
      return;
    }

    navigating = true;
    sessionCounter += 1;
    activeSession = null;
    teardownSession(session);

    deps.onDetected(normalized.barcode);
    deps.onHintChange(null);
    setStatus("detected");
    deps.onNavigate(
      `/product/${encodeURIComponent(normalized.barcode.submitted)}`
    );
  }

  async function startZxingFallback(
    session: SessionResources
  ) {
    const acquiredStream = session.stream;
    const videoEl = deps.getVideoElement();
    if (!acquiredStream || !videoEl || !isSessionCurrent(session)) {
      teardownSession(session);
      return;
    }

    try {
      const zxing = await deps.loadZxing();
      if (!isSessionCurrent(session) || deps.getVideoElement() !== videoEl) {
        teardownSession(session);
        return;
      }

      const reader = new zxing.BrowserMultiFormatReader();
      configureZxingReader(reader, zxing.BarcodeFormat);

      deps.onEngineChange("zxing");
      setStatus("scanning");

      const controls = await reader.decodeFromStream(
        acquiredStream,
        videoEl,
        (result) => {
          if (!isSessionCurrent(session)) {
            return;
          }
          if (result) {
            handleDecodedCandidate(
              result.getText(),
              result.getBarcodeFormat(),
              session
            );
          }
        }
      );

      if (!isSessionCurrent(session)) {
        try {
          controls.stop();
        } catch {
          // Ignore cleanup errors on cancelled session.
        }
        teardownSession(session);
        return;
      }

      session.zxingControls = controls;
    } catch {
      const wasCurrent = isSessionCurrent(session);
      teardownSession(session);
      if (wasCurrent) {
        deps.onEngineChange(null);
        setStatus("decoder_unavailable");
      }
    }
  }

  async function startNativeLoop(
    session: SessionResources,
    detectorCtor: BarcodeDetectorConstructorLike,
    formats: string[]
  ): Promise<boolean> {
    const acquiredStream = session.stream;
    const videoEl = deps.getVideoElement();
    if (!acquiredStream || !videoEl || !isSessionCurrent(session)) {
      teardownSession(session);
      return true;
    }

    let detector: InstanceType<BarcodeDetectorConstructorLike>;
    try {
      detector = new detectorCtor({ formats });
    } catch {
      return false;
    }

    try {
      videoEl.srcObject = acquiredStream;
      await videoEl.play();
    } catch {
      const wasCurrent = isSessionCurrent(session);
      teardownSession(session);
      if (wasCurrent) {
        // Explicit playback failure: do not report "scanning" when video failed to play.
        deps.onEngineChange(null);
        setStatus("stream_error");
      }
      return true;
    }

    if (!isSessionCurrent(session)) {
      teardownSession(session);
      return true;
    }

    deps.onEngineChange("native");
    setStatus("scanning");

    let lastAttemptMs = 0;
    let inFlightDetect = false;
    let consecutiveErrors = 0;

    const tick = (now: number) => {
      if (!isSessionCurrent(session) || navigating) {
        return;
      }

      const currentVideo = deps.getVideoElement();
      if (
        currentVideo &&
        !inFlightDetect &&
        currentVideo.readyState >= 2 &&
        now - lastAttemptMs >= NATIVE_DETECT_INTERVAL_MS
      ) {
        lastAttemptMs = now;
        inFlightDetect = true;

        detector
          .detect(currentVideo)
          .then((detections) => {
            if (!isSessionCurrent(session) || navigating) {
              return;
            }
            consecutiveErrors = 0;
            for (const detection of detections) {
              handleDecodedCandidate(
                detection.rawValue,
                detection.format,
                session
              );
              if (navigating) {
                break;
              }
            }
          })
          .catch(() => {
            if (!isSessionCurrent(session) || navigating) {
              return;
            }
            consecutiveErrors += 1;
            if (consecutiveErrors >= MAX_CONSECUTIVE_NATIVE_ERRORS) {
              if (session.rafHandle !== null) {
                deps.cancelFrame(session.rafHandle);
                session.rafHandle = null;
              }
              void startZxingFallback(session);
            }
          })
          .finally(() => {
            inFlightDetect = false;
          });
      }

      if (isSessionCurrent(session) && !navigating) {
        session.rafHandle = deps.requestFrame(tick);
      }
    };

    session.rafHandle = deps.requestFrame(tick);
    return true;
  }

  async function refreshAvailableDevices(
    session: SessionResources,
    selectedDeviceId: string | null
  ): Promise<void> {
    if (!deps.enumerateDevices) {
      return;
    }
    try {
      const allDevices = await deps.enumerateDevices();
      if (!isSessionCurrent(session)) {
        return;
      }
      devices = allDevices
        .filter(
          (d) =>
            d.kind === "videoinput" &&
            typeof d.deviceId === "string" &&
            d.deviceId.trim() !== ""
        )
        .map((d, idx) => ({
          deviceId: d.deviceId.trim(),
          label: d.label.trim() || `Camera ${idx + 1}`,
        }));
      deps.onDevicesChange(devices, selectedDeviceId);
    } catch {
      // Enumeration is best-effort; ignore failures cleanly.
    }
  }

  async function startCamera(preferredDeviceId?: string): Promise<void> {
    if (navigating) {
      return;
    }

    sessionCounter += 1;
    const prev = activeSession;
    const session: SessionResources = {
      id: sessionCounter,
      stream: null,
      zxingControls: null,
      rafHandle: null,
    };
    activeSession = session;
    teardownSession(prev);

    lastHintAtMs = null;
    activeDeviceId = null;
    if (mounted) {
      deps.onHintChange(null);
      deps.onEngineChange(null);
      deps.onCameraChange?.(null);
      deps.onDevicesChange(devices, null);
    }

    const envStatus = (deps.checkEnvironment ?? (() => checkCameraEnvironment()))();
    if (envStatus !== "ready") {
      if (isSessionCurrent(session)) {
        activeSession = null;
        setStatus(envStatus);
      }
      return;
    }

    setStatus("requesting_permission");

    const trimmedPreferredId = preferredDeviceId?.trim() || "";
    const isExplicitSelection = trimmedPreferredId !== "";
    const requestedFacingMode: PreferredFacingMode | null = isExplicitSelection
      ? null
      : (deps.getPreferredFacingMode?.() ?? detectPreferredFacingMode());

    const primaryConstraints: MediaStreamConstraints = {
      video: isExplicitSelection
        ? {
            deviceId: { exact: trimmedPreferredId },
            width: { ideal: 1280 },
            height: { ideal: 720 },
          }
        : {
            facingMode: { exact: requestedFacingMode! },
            width: { ideal: 1280 },
            height: { ideal: 720 },
          },
      audio: false,
    };

    let acquiredStream: MediaStreamLike;
    try {
      acquiredStream = await deps.getUserMedia(primaryConstraints);
    } catch (err: unknown) {
      if (!isSessionCurrent(session)) {
        return;
      }

      const errName =
        err !== null &&
        typeof err === "object" &&
        "name" in err &&
        typeof (err as { name: unknown }).name === "string"
          ? (err as { name: string }).name
          : "";

      if (
        errName === "OverconstrainedError" &&
        !isExplicitSelection &&
        requestedFacingMode === "user"
      ) {
        try {
          acquiredStream = await deps.getUserMedia({
            video: {
              facingMode: { ideal: "user" },
              width: { ideal: 1280 },
              height: { ideal: 720 },
            },
            audio: false,
          });
        } catch (retryErr: unknown) {
          if (!isSessionCurrent(session)) {
            return;
          }
          await refreshAvailableDevices(session, null);
          if (isSessionCurrent(session)) {
            activeSession = null;
            const kind: CameraErrorKind = classifyCameraError(retryErr);
            setStatus(kind);
          }
          return;
        }
      } else {
        await refreshAvailableDevices(session, null);
        if (isSessionCurrent(session)) {
          activeSession = null;
          const kind: CameraErrorKind = classifyCameraError(err);
          setStatus(kind);
        }
        return;
      }
    }

    if (!isSessionCurrent(session)) {
      stopMediaStream(acquiredStream);
      return;
    }

    session.stream = acquiredStream;

    const activeTrack = acquiredStream.getVideoTracks()[0];
    const trackSettings = activeTrack?.getSettings?.();
    activeDeviceId = trackSettings?.deviceId?.trim() || null;
    deps.onDevicesChange(devices, activeDeviceId);

    await refreshAvailableDevices(session, activeDeviceId);

    if (!isSessionCurrent(session)) {
      teardownSession(session);
      return;
    }

    const matchedDevice =
      activeDeviceId !== null
        ? devices.find((d) => d.deviceId === activeDeviceId)
        : undefined;

    const verification = verifySelectedCamera({
      requestedFacingMode,
      settingsFacingMode: trackSettings?.facingMode ?? null,
      trackLabel: activeTrack?.label ?? null,
      matchedDeviceLabel: matchedDevice?.label ?? null,
      deviceId: activeDeviceId,
      expectedDeviceId: isExplicitSelection ? trimmedPreferredId : null,
    });

    const isRejected =
      verification.status === "mismatch" ||
      (requestedFacingMode === "environment" &&
        verification.status === "unverified");

    if (isRejected) {
      activeDeviceId = null;
      deps.onDevicesChange(devices, null);
      deps.onCameraChange?.(null);
      teardownSession(session);
      setStatus("preferred_camera_unavailable");
      return;
    }

    deps.onCameraChange?.(verification);

    const detectorCtor = deps.getBarcodeDetectorCtor
      ? deps.getBarcodeDetectorCtor()
      : ((
          window as unknown as {
            BarcodeDetector?: BarcodeDetectorConstructorLike;
          }
        ).BarcodeDetector ?? null);

    const probe = await probeNativeDecoderCapability(detectorCtor);

    if (!isSessionCurrent(session)) {
      teardownSession(session);
      return;
    }

    if (probe.status === "native_ready" && detectorCtor) {
      const startedNative = await startNativeLoop(
        session,
        detectorCtor,
        probe.supportedFormats.length > 0
          ? [...probe.supportedFormats]
          : [...ALLOWED_NATIVE_BARCODE_FORMATS]
      );
      if (startedNative) {
        return;
      }
    }

    await startZxingFallback(session);
  }

  async function selectCamera(deviceId: string): Promise<void> {
    const trimmed = deviceId.trim();
    if (!trimmed) {
      return;
    }
    await startCamera(trimmed);
  }

  async function switchCamera(): Promise<void> {
    if (devices.length < 2) {
      return;
    }
    const currentIdx = devices.findIndex(
      (device) => device.deviceId === activeDeviceId
    );
    const nextIdx = currentIdx >= 0 ? (currentIdx + 1) % devices.length : 0;
    await startCamera(devices[nextIdx].deviceId);
  }

  function destroy() {
    mounted = false;
    navigating = false;
    sessionCounter += 1;
    activeDeviceId = null;
    const prev = activeSession;
    activeSession = null;
    teardownSession(prev);
  }

  function resetMount() {
    mounted = true;
    navigating = false;
    lastHintAtMs = null;
    activeDeviceId = null;
    devices = [];
    status = "idle";
  }

  return {
    startCamera,
    selectCamera,
    stopCamera,
    switchCamera,
    resetSession,
    destroy,
    resetMount,
  };
}
