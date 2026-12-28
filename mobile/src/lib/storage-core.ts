import { DEFAULT_USER_PREFERENCES } from "./personalization";
import type { RecentScanEntry, UserInterestId, UserPreferences } from "./types";

export const PREFERENCES_KEY = "owls_nest.user_preferences.v1";
export const RECENT_SCANS_KEY = "owls_nest.recent_scans.v1";
export const API_URL_OVERRIDE_KEY = "owls_nest.api_base_url.v1";

const VALID_INTERESTS = new Set<UserInterestId>([
  "fitness_gym",
  "foodie",
  "health_conscious",
  "caffeine_conscious",
]);

export interface KeyValueStorageAdapter {
  getItem(key: string): Promise<string | null>;
  setItem(key: string, value: string): Promise<void>;
  removeItem(key: string): Promise<void>;
}

export async function loadUserPreferencesWithAdapter(
  storage: KeyValueStorageAdapter
): Promise<UserPreferences> {
  try {
    const raw = await storage.getItem(PREFERENCES_KEY);
    if (!raw) {
      return DEFAULT_USER_PREFERENCES;
    }
    const parsed = JSON.parse(raw) as Partial<UserPreferences>;
    if (typeof parsed !== "object" || parsed === null) {
      return DEFAULT_USER_PREFERENCES;
    }
    const interests = Array.isArray(parsed.interests)
      ? parsed.interests.filter(
          (item): item is UserInterestId =>
            typeof item === "string" && VALID_INTERESTS.has(item as UserInterestId)
        )
      : [];
    return {
      onboardingCompleted: Boolean(parsed.onboardingCompleted),
      interests: Array.from(new Set(interests)),
      updatedAt: typeof parsed.updatedAt === "string" ? parsed.updatedAt : null,
    };
  } catch {
    return DEFAULT_USER_PREFERENCES;
  }
}

export async function saveUserPreferencesWithAdapter(
  prefs: UserPreferences,
  storage: KeyValueStorageAdapter
): Promise<UserPreferences> {
  const sanitized: UserPreferences = {
    onboardingCompleted: Boolean(prefs.onboardingCompleted),
    interests: Array.from(
      new Set(prefs.interests.filter((id) => VALID_INTERESTS.has(id)))
    ),
    updatedAt: prefs.updatedAt ?? new Date().toISOString(),
  };
  await storage.setItem(PREFERENCES_KEY, JSON.stringify(sanitized));
  return sanitized;
}

export async function loadRecentScansWithAdapter(
  storage: KeyValueStorageAdapter
): Promise<RecentScanEntry[]> {
  try {
    const raw = await storage.getItem(RECENT_SCANS_KEY);
    if (!raw) {
      return [];
    }
    const parsed = JSON.parse(raw);
    if (!Array.isArray(parsed)) {
      return [];
    }
    return parsed.filter(
      (item): item is RecentScanEntry =>
        typeof item === "object" &&
        item !== null &&
        typeof item.barcode === "string" &&
        typeof item.name === "string" &&
        typeof item.scannedAt === "string"
    );
  } catch {
    return [];
  }
}

export async function saveRecentScanWithAdapter(
  entry: RecentScanEntry,
  storage: KeyValueStorageAdapter
): Promise<RecentScanEntry[]> {
  const existing = await loadRecentScansWithAdapter(storage);
  const filtered = existing.filter((item) => item.barcode !== entry.barcode);
  const updated = [entry, ...filtered].slice(0, 12);
  await storage.setItem(RECENT_SCANS_KEY, JSON.stringify(updated));
  return updated;
}

export async function loadApiUrlOverrideWithAdapter(
  storage: KeyValueStorageAdapter
): Promise<string | null> {
  try {
    const raw = await storage.getItem(API_URL_OVERRIDE_KEY);
    const cleaned = raw?.trim();
    if (!cleaned) {
      return null;
    }
    if (cleaned.startsWith("http://") || cleaned.startsWith("https://")) {
      return cleaned.replace(/\/+$/, "");
    }
    return null;
  } catch {
    return null;
  }
}

export async function saveApiUrlOverrideWithAdapter(
  url: string | null,
  storage: KeyValueStorageAdapter
): Promise<string | null> {
  const cleaned = url?.trim() ?? "";
  if (!cleaned) {
    await storage.removeItem(API_URL_OVERRIDE_KEY);
    return null;
  }
  if (!cleaned.startsWith("http://") && !cleaned.startsWith("https://")) {
    throw new Error("Backend API URL must start with http:// or https://");
  }
  const normalized = cleaned.replace(/\/+$/, "");
  await storage.setItem(API_URL_OVERRIDE_KEY, normalized);
  return normalized;
}
