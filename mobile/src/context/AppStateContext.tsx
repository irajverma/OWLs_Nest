import React, {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
} from "react";
import { useColorScheme } from "react-native";
import { DEFAULT_USER_PREFERENCES } from "../lib/personalization";
import {
  loadApiUrlOverride,
  loadRecentScans,
  loadUserPreferences,
  saveApiUrlOverride,
  saveRecentScan,
  saveUserPreferences,
} from "../lib/storage";
import type {
  RecentScanEntry,
  UserInterestId,
  UserPreferences,
} from "../lib/types";
import { getThemeColors, type OwlThemeColors, type ThemeMode } from "../theme/tokens";

export type ColorSchemePreference = "system" | ThemeMode;

interface AppStateContextValue {
  hydrated: boolean;
  preferences: UserPreferences;
  recentScans: RecentScanEntry[];
  apiUrlOverride: string | null;
  colorSchemePreference: ColorSchemePreference;
  resolvedThemeMode: ThemeMode;
  colors: OwlThemeColors;
  updatePreferences: (
    interests: UserInterestId[],
    onboardingCompleted?: boolean
  ) => Promise<void>;
  recordScan: (entry: RecentScanEntry) => Promise<void>;
  updateApiUrlOverride: (url: string | null) => Promise<void>;
  setColorSchemePreference: (mode: ColorSchemePreference) => void;
}

const AppStateContext = createContext<AppStateContextValue | null>(null);

export function AppStateProvider({ children }: { children: React.ReactNode }) {
  const systemScheme = useColorScheme();
  const [hydrated, setHydrated] = useState(false);
  const [preferences, setPreferences] = useState<UserPreferences>(
    DEFAULT_USER_PREFERENCES
  );
  const [recentScans, setRecentScans] = useState<RecentScanEntry[]>([]);
  const [apiUrlOverride, setApiUrlOverride] = useState<string | null>(null);
  const [colorSchemePreference, setColorSchemePreference] =
    useState<ColorSchemePreference>("system");

  useEffect(() => {
    let active = true;
    (async () => {
      const [loadedPrefs, loadedScans, loadedApi] = await Promise.all([
        loadUserPreferences(),
        loadRecentScans(),
        loadApiUrlOverride(),
      ]);
      if (!active) {
        return;
      }
      setPreferences(loadedPrefs);
      setRecentScans(loadedScans);
      setApiUrlOverride(loadedApi);
      setHydrated(true);
    })();
    return () => {
      active = false;
    };
  }, []);

  const updatePreferences = useCallback(
    async (interests: UserInterestId[], onboardingCompleted: boolean = true) => {
      const saved = await saveUserPreferences({
        onboardingCompleted,
        interests,
        updatedAt: new Date().toISOString(),
      });
      setPreferences(saved);
    },
    []
  );

  const recordScan = useCallback(async (entry: RecentScanEntry) => {
    const updated = await saveRecentScan(entry);
    setRecentScans(updated);
  }, []);

  const updateApiUrlOverride = useCallback(async (url: string | null) => {
    const saved = await saveApiUrlOverride(url);
    setApiUrlOverride(saved);
  }, []);

  const resolvedThemeMode: ThemeMode =
    colorSchemePreference === "system"
      ? systemScheme === "dark"
        ? "dark"
        : "light"
      : colorSchemePreference;

  const colors = useMemo(() => getThemeColors(resolvedThemeMode), [resolvedThemeMode]);

  const value = useMemo<AppStateContextValue>(
    () => ({
      hydrated,
      preferences,
      recentScans,
      apiUrlOverride,
      colorSchemePreference,
      resolvedThemeMode,
      colors,
      updatePreferences,
      recordScan,
      updateApiUrlOverride,
      setColorSchemePreference,
    }),
    [
      hydrated,
      preferences,
      recentScans,
      apiUrlOverride,
      colorSchemePreference,
      resolvedThemeMode,
      colors,
      updatePreferences,
      recordScan,
      updateApiUrlOverride,
    ]
  );

  return (
    <AppStateContext.Provider value={value}>{children}</AppStateContext.Provider>
  );
}

export function useAppState(): AppStateContextValue {
  const ctx = useContext(AppStateContext);
  if (!ctx) {
    throw new Error("useAppState must be used inside AppStateProvider");
  }
  return ctx;
}
