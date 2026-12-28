import AsyncStorage from "@react-native-async-storage/async-storage";
import {
  type KeyValueStorageAdapter,
  loadApiUrlOverrideWithAdapter,
  loadRecentScansWithAdapter,
  loadUserPreferencesWithAdapter,
  saveApiUrlOverrideWithAdapter,
  saveRecentScanWithAdapter,
  saveUserPreferencesWithAdapter,
} from "./storage-core";
import type { RecentScanEntry, UserPreferences } from "./types";

const rnAdapter: KeyValueStorageAdapter = {
  getItem: (key) => AsyncStorage.getItem(key),
  setItem: (key, value) => AsyncStorage.setItem(key, value),
  removeItem: (key) => AsyncStorage.removeItem(key),
};

export function loadUserPreferences(): Promise<UserPreferences> {
  return loadUserPreferencesWithAdapter(rnAdapter);
}

export function saveUserPreferences(prefs: UserPreferences): Promise<UserPreferences> {
  return saveUserPreferencesWithAdapter(prefs, rnAdapter);
}

export function loadRecentScans(): Promise<RecentScanEntry[]> {
  return loadRecentScansWithAdapter(rnAdapter);
}

export function saveRecentScan(entry: RecentScanEntry): Promise<RecentScanEntry[]> {
  return saveRecentScanWithAdapter(entry, rnAdapter);
}

export function loadApiUrlOverride(): Promise<string | null> {
  return loadApiUrlOverrideWithAdapter(rnAdapter);
}

export function saveApiUrlOverride(url: string | null): Promise<string | null> {
  return saveApiUrlOverrideWithAdapter(url, rnAdapter);
}
