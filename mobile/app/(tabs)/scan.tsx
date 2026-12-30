import { useCallback, useRef, useState } from "react";
import {
  ActivityIndicator,
  Linking,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  View,
} from "react-native";
import { CameraView, useCameraPermissions, type BarcodeScanningResult } from "expo-camera";
import * as Haptics from "expo-haptics";
import { useFocusEffect, useRouter } from "expo-router";
import { SafeAreaView } from "react-native-safe-area-context";
import AlertTriangle from "lucide-react-native/icons/alert-triangle";
import Camera from "lucide-react-native/icons/camera";
import Flashlight from "lucide-react-native/icons/flashlight";
import FlashlightOff from "lucide-react-native/icons/flashlight-off";
import Search from "lucide-react-native/icons/search";
import Settings from "lucide-react-native/icons/settings";

import { useAppState } from "../../src/context/AppStateContext";
import { safeValidateBarcode } from "../../src/lib/barcode";
import {
  ALLOWED_MOBILE_BARCODE_TYPES,
  normalizeMobileScannedBarcode,
  shouldThrottleScan,
} from "../../src/lib/scanner";

export default function ScanScreen() {
  const router = useRouter();
  const [isFocused, setIsFocused] = useState(true);
  useFocusEffect(
    useCallback(() => {
      setIsFocused(true);
      return () => setIsFocused(false);
    }, [])
  );
  const { colors } = useAppState();
  const [permission, requestPermission] = useCameraPermissions();

  const [torchOn, setTorchOn] = useState(false);
  const [cameraError, setCameraError] = useState<string | null>(null);
  const [scanNotice, setScanNotice] = useState<string | null>(null);
  const [manualBarcode, setManualBarcode] = useState("");
  const [manualError, setManualError] = useState<string | null>(null);

  const lastScanRef = useRef<{ key: string | null; atMs: number }>({
    key: null,
    atMs: 0,
  });

  function handleBarcodeScanned(event: BarcodeScanningResult) {
    const normalized = normalizeMobileScannedBarcode(event.data, event.type);
    const now = Date.now();
    const throttleKey = normalized.accepted
      ? normalized.barcode.submitted
      : `${event.type}:${event.data}`;

    if (
      shouldThrottleScan(
        lastScanRef.current.key,
        lastScanRef.current.atMs,
        throttleKey,
        now
      )
    ) {
      return;
    }
    lastScanRef.current = { key: throttleKey, atMs: now };

    if (!normalized.accepted) {
      setScanNotice(normalized.message);
      void Haptics.notificationAsync(Haptics.NotificationFeedbackType.Warning).catch(
        () => undefined
      );
      return;
    }

    setScanNotice(null);
    void Haptics.notificationAsync(Haptics.NotificationFeedbackType.Success).catch(
      () => undefined
    );
    router.push(`/product/${normalized.barcode.submitted}`);
  }

  function handleManualLookup() {
    const validation = safeValidateBarcode(manualBarcode);
    if (!validation.ok) {
      setManualError(validation.message);
      return;
    }
    setManualError(null);
    router.push(`/product/${validation.barcode.submitted}`);
  }

  return (
    <SafeAreaView
      edges={["top"]}
      style={[styles.safe, { backgroundColor: colors.background }]}
    >
      <ScrollView
        contentContainerStyle={styles.content}
        keyboardShouldPersistTaps="handled"
        showsVerticalScrollIndicator={false}
      >
        <View style={styles.headerRow}>
          <View>
            <Text style={[styles.title, { color: colors.foreground }]}>
              Scan Barcode
            </Text>
            <Text style={[styles.subtitle, { color: colors.mutedForeground }]}>
              Point your camera at a packaged food barcode.
            </Text>
          </View>
          {permission?.granted && isFocused ? (
            <Pressable
              onPress={() => setTorchOn((v) => !v)}
              accessibilityRole="button"
              accessibilityLabel={torchOn ? "Turn off flashlight" : "Turn on flashlight"}
              style={[
                styles.torchButton,
                {
                  backgroundColor: torchOn ? colors.honey : colors.surface,
                  borderColor: colors.border,
                },
              ]}
            >
              {torchOn ? (
                <FlashlightOff size={18} color="#111827" />
              ) : (
                <Flashlight size={18} color={colors.primary} />
              )}
            </Pressable>
          ) : null}
        </View>

        {permission === null ? (
          <View
            style={[
              styles.permissionCard,
              { backgroundColor: colors.surface, borderColor: colors.border },
            ]}
          >
            <ActivityIndicator color={colors.primary} />
            <Text style={[styles.permBody, { color: colors.mutedForeground }]}>
              Checking camera permission...
            </Text>
          </View>
        ) : !permission.granted ? (
          <View
            style={[
              styles.permissionCard,
              { backgroundColor: colors.surface, borderColor: colors.border },
            ]}
          >
            <View
              style={[styles.permIconWrap, { backgroundColor: colors.accentSoft }]}
            >
              <Camera size={28} color={colors.primary} />
            </View>
            <Text style={[styles.permTitle, { color: colors.foreground }]}>
              {permission.canAskAgain
                ? "Camera access needed to scan barcodes"
                : "Camera permission denied"}
            </Text>
            <Text style={[styles.permBody, { color: colors.mutedForeground }]}>
              OWL's Nest processes barcode frames locally on your device to read
              packaging digits and never records audio or photos.
            </Text>
            {permission.canAskAgain ? (
              <Pressable
                onPress={() => void requestPermission()}
                style={[styles.permBtn, { backgroundColor: colors.primary }]}
              >
                <Camera size={16} color={colors.primaryForeground} />
                <Text
                  style={[styles.permBtnText, { color: colors.primaryForeground }]}
                >
                  Allow Camera Access
                </Text>
              </Pressable>
            ) : (
              <Pressable
                onPress={() => void Linking.openSettings()}
                style={[styles.permBtn, { backgroundColor: colors.primary }]}
              >
                <Settings size={16} color={colors.primaryForeground} />
                <Text
                  style={[styles.permBtnText, { color: colors.primaryForeground }]}
                >
                  Open Android Settings
                </Text>
              </Pressable>
            )}
          </View>
        ) : (
          <View
            style={[
              styles.cameraContainer,
              { borderColor: colors.border, backgroundColor: "#000000" },
            ]}
          >
            {isFocused ? (
              <CameraView
                style={StyleSheet.absoluteFill}
                facing="back"
                enableTorch={torchOn}
                barcodeScannerSettings={{
                  barcodeTypes: [...ALLOWED_MOBILE_BARCODE_TYPES],
                }}
                onBarcodeScanned={handleBarcodeScanned}
                onMountError={(err) =>
                  setCameraError(err.message || "Unable to start camera preview.")
                }
              />
            ) : (
              <View style={styles.pausedOverlay}>
                <Text style={styles.pausedText}>Camera paused while tab inactive</Text>
              </View>
            )}

            <View pointerEvents="none" style={styles.reticleWrap}>
              <View style={[styles.reticle, { borderColor: colors.honey }]} />
              <Text style={styles.reticleHint}>
                Align packaged food barcode inside the frame
              </Text>
            </View>
          </View>
        )}

        {cameraError ? (
          <View
            style={[
              styles.alertBox,
              { backgroundColor: colors.dangerBg, borderColor: colors.dangerBorder },
            ]}
          >
            <AlertTriangle size={16} color={colors.dangerFg} />
            <Text style={[styles.alertText, { color: colors.dangerFg }]}>
              {cameraError}
            </Text>
          </View>
        ) : null}

        {scanNotice ? (
          <View
            style={[
              styles.alertBox,
              {
                backgroundColor: colors.warningBg,
                borderColor: colors.warningBorder,
              },
            ]}
          >
            <AlertTriangle size={16} color={colors.warningFg} />
            <Text style={[styles.alertText, { color: colors.warningFg }]}>
              {scanNotice}
            </Text>
          </View>
        ) : null}

        <View
          style={[
            styles.manualCard,
            { backgroundColor: colors.surface, borderColor: colors.border },
          ]}
        >
          <Text style={[styles.manualTitle, { color: colors.foreground }]}>
            Enter Barcode Manually
          </Text>
          <Text style={[styles.manualSub, { color: colors.mutedForeground }]}>
            If a shiny wrapper is hard to scan, type the numbers printed below
            the barcode lines.
          </Text>
          <View style={styles.inputRow}>
            <TextInput
              value={manualBarcode}
              onChangeText={(txt) => {
                setManualBarcode(txt);
                if (manualError) setManualError(null);
              }}
              placeholder="Enter barcode digits..."
              placeholderTextColor={colors.mutedForeground}
              keyboardType="number-pad"
              returnKeyType="search"
              onSubmitEditing={handleManualLookup}
              style={[
                styles.input,
                {
                  backgroundColor: colors.surfaceSubtle,
                  borderColor: manualError ? colors.dangerBorder : colors.border,
                  color: colors.foreground,
                },
              ]}
            />
            <Pressable
              onPress={handleManualLookup}
              accessibilityRole="button"
              accessibilityLabel="Look up manual barcode"
              style={[styles.searchBtn, { backgroundColor: colors.primary }]}
            >
              <Search size={18} color={colors.primaryForeground} />
            </Pressable>
          </View>
          {manualError ? (
            <Text style={[styles.errorText, { color: colors.dangerFg }]}>
              {manualError}
            </Text>
          ) : null}
        </View>
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: {
    flex: 1,
  },
  content: {
    padding: 16,
    paddingBottom: 32,
    gap: 14,
  },
  headerRow: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
  },
  title: {
    fontSize: 22,
    fontWeight: "800",
  },
  subtitle: {
    fontSize: 13,
    marginTop: 2,
  },
  torchButton: {
    width: 42,
    height: 42,
    borderRadius: 12,
    borderWidth: 1,
    alignItems: "center",
    justifyContent: "center",
  },
  permissionCard: {
    borderRadius: 20,
    borderWidth: 1,
    padding: 24,
    alignItems: "center",
    gap: 12,
  },
  permIconWrap: {
    width: 56,
    height: 56,
    borderRadius: 28,
    alignItems: "center",
    justifyContent: "center",
  },
  permTitle: {
    fontSize: 17,
    fontWeight: "700",
    textAlign: "center",
  },
  permBody: {
    fontSize: 13,
    lineHeight: 19,
    textAlign: "center",
  },
  permBtn: {
    flexDirection: "row",
    alignItems: "center",
    gap: 8,
    borderRadius: 12,
    paddingHorizontal: 18,
    paddingVertical: 12,
    marginTop: 4,
  },
  permBtnText: {
    fontSize: 14,
    fontWeight: "700",
  },
  cameraContainer: {
    height: 330,
    borderRadius: 20,
    borderWidth: 1.5,
    overflow: "hidden",
    justifyContent: "center",
    alignItems: "center",
  },
  pausedOverlay: {
    ...StyleSheet.absoluteFill,
    alignItems: "center",
    justifyContent: "center",
    backgroundColor: "#111827",
  },
  pausedText: {
    color: "#E5E7EB",
    fontSize: 13,
    fontWeight: "600",
  },
  reticleWrap: {
    alignItems: "center",
    gap: 10,
  },
  reticle: {
    width: 240,
    height: 145,
    borderWidth: 2.5,
    borderRadius: 16,
    backgroundColor: "rgba(0,0,0,0.08)",
  },
  reticleHint: {
    color: "#FFFFFF",
    backgroundColor: "rgba(0,0,0,0.58)",
    paddingHorizontal: 12,
    paddingVertical: 4,
    borderRadius: 999,
    overflow: "hidden",
    fontSize: 11,
    fontWeight: "600",
  },
  alertBox: {
    flexDirection: "row",
    alignItems: "flex-start",
    gap: 8,
    borderWidth: 1,
    borderRadius: 12,
    padding: 12,
  },
  alertText: {
    flex: 1,
    fontSize: 12,
    lineHeight: 17,
    fontWeight: "600",
  },
  manualCard: {
    borderRadius: 18,
    borderWidth: 1,
    padding: 16,
    gap: 8,
  },
  manualTitle: {
    fontSize: 15,
    fontWeight: "700",
  },
  manualSub: {
    fontSize: 12,
    lineHeight: 17,
  },
  inputRow: {
    flexDirection: "row",
    gap: 8,
    marginTop: 4,
  },
  input: {
    flex: 1,
    borderRadius: 12,
    borderWidth: 1,
    paddingHorizontal: 14,
    paddingVertical: 11,
    fontSize: 15,
  },
  searchBtn: {
    width: 48,
    borderRadius: 12,
    alignItems: "center",
    justifyContent: "center",
  },
  errorText: {
    fontSize: 12,
    fontWeight: "600",
  },
});
