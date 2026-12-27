"use client";

import { useCallback, useEffect, useRef, useState, useTransition } from "react";
import { useRouter } from "next/navigation";
import type { ValidatedBarcode } from "@/lib/barcode";
import {
  type BarcodeDetectorConstructorLike,
  type CameraVerificationResult,
  detectPreferredFacingMode,
  type PreferredFacingMode,
} from "@/lib/scanner";
import {
  createScannerSessionController,
  type MediaStreamLike,
  type ScannerEngine,
  type ScannerStatus,
  type VideoDeviceOption,
  type VideoElementLike,
  type ZxingModuleLike,
} from "@/lib/scanner-controller";

export type {
  CameraVerificationResult,
  PreferredFacingMode,
} from "@/lib/scanner";
export type {
  ScannerEngine,
  ScannerStatus,
  VideoDeviceOption,
} from "@/lib/scanner-controller";

export interface UseBarcodeDetectorReturn {
  videoRef: React.RefObject<HTMLVideoElement | null>;
  status: ScannerStatus;
  engine: ScannerEngine | null;
  preferredFacingMode: PreferredFacingMode;
  activeCamera: CameraVerificationResult | null;
  hintMessage: string | null;
  detectedBarcode: ValidatedBarcode | null;
  videoDevices: VideoDeviceOption[];
  activeDeviceId: string | null;
  isBusy: boolean;
  startCamera: (preferredDeviceId?: string) => Promise<void>;
  selectCamera: (deviceId: string) => Promise<void>;
  stopCamera: () => void;
  switchCamera: () => Promise<void>;
}

export function useBarcodeDetector(): UseBarcodeDetectorReturn {
  const router = useRouter();
  const [isPending, startTransition] = useTransition();

  const videoRef = useRef<HTMLVideoElement | null>(null);
  const controllerRef = useRef<ReturnType<
    typeof createScannerSessionController
  > | null>(null);

  const [status, setStatus] = useState<ScannerStatus>("idle");
  const [engine, setEngine] = useState<ScannerEngine | null>(null);
  const [preferredFacingMode, setPreferredFacingMode] =
    useState<PreferredFacingMode>("user");
  const [activeCamera, setActiveCamera] =
    useState<CameraVerificationResult | null>(null);
  const [hintMessage, setHintMessage] = useState<string | null>(null);
  const [detectedBarcode, setDetectedBarcode] =
    useState<ValidatedBarcode | null>(null);
  const [videoDevices, setVideoDevices] = useState<VideoDeviceOption[]>([]);
  const [activeDeviceId, setActiveDeviceId] = useState<string | null>(null);

  useEffect(() => {
    const controller = createScannerSessionController({
      getVideoElement: () =>
        videoRef.current as unknown as VideoElementLike | null,
      getPreferredFacingMode: () => detectPreferredFacingMode(),
      getUserMedia: (constraints) =>
        navigator.mediaDevices.getUserMedia(
          constraints
        ) as unknown as Promise<MediaStreamLike>,
      enumerateDevices:
        typeof navigator !== "undefined" &&
        typeof navigator.mediaDevices?.enumerateDevices === "function"
          ? () => navigator.mediaDevices.enumerateDevices()
          : undefined,
      getBarcodeDetectorCtor: () =>
        (
          window as unknown as {
            BarcodeDetector?: BarcodeDetectorConstructorLike;
          }
        ).BarcodeDetector ?? null,
      loadZxing: () =>
        import("@zxing/browser") as unknown as Promise<ZxingModuleLike>,
      requestFrame: (cb) => requestAnimationFrame(cb),
      cancelFrame: (handle) => cancelAnimationFrame(handle),
      onStatusChange: setStatus,
      onEngineChange: setEngine,
      onCameraChange: setActiveCamera,
      onHintChange: setHintMessage,
      onDetected: setDetectedBarcode,
      onDevicesChange: (nextDevices, nextActiveId) => {
        setVideoDevices(nextDevices);
        setActiveDeviceId(nextActiveId);
      },
      onNavigate: (targetPath) => {
        startTransition(() => {
          router.push(targetPath);
        });
      },
    });

    controllerRef.current = controller;
    controller.resetMount();

    const handleVisibilityChange = () => {
      if (document.visibilityState === "hidden") {
        controller.stopCamera();
      }
    };
    const handlePageHide = () => {
      controller.stopCamera();
    };

    document.addEventListener("visibilitychange", handleVisibilityChange);
    window.addEventListener("pagehide", handlePageHide);

    return () => {
      document.removeEventListener("visibilitychange", handleVisibilityChange);
      window.removeEventListener("pagehide", handlePageHide);
      controller.destroy();
      if (controllerRef.current === controller) {
        controllerRef.current = null;
      }
    };
  }, [router]);

  const startCamera = useCallback(async (preferredDeviceId?: string) => {
    setDetectedBarcode(null);
    setPreferredFacingMode(detectPreferredFacingMode());
    await controllerRef.current?.startCamera(preferredDeviceId);
  }, []);

  const selectCamera = useCallback(async (deviceId: string) => {
    setDetectedBarcode(null);
    setPreferredFacingMode(detectPreferredFacingMode());
    await controllerRef.current?.selectCamera(deviceId);
  }, []);

  const stopCamera = useCallback(() => {
    controllerRef.current?.stopCamera();
  }, []);

  const switchCamera = useCallback(async () => {
    await controllerRef.current?.switchCamera();
  }, []);

  return {
    videoRef,
    status,
    engine,
    preferredFacingMode,
    activeCamera,
    hintMessage,
    detectedBarcode,
    videoDevices,
    activeDeviceId,
    isBusy:
      status === "requesting_permission" || status === "detected" || isPending,
    startCamera,
    selectCamera,
    stopCamera,
    switchCamera,
  };
}
