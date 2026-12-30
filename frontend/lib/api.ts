/**
 * OWL's Nest API client.
 * Preserves M0 health check compatibility and adds typed M1-E product lookup.
 */

import type {
  AllergenItemResponse,
  AllergenSource,
  AllergenStatus,
  BarcodeFormat,
  CategoryEvidenceCitationResponse,
  CategoryEvidenceField,
  ClassificationDomain,
  CoverageTier,
  EngineFamily,
  ErrorResponse,
  EvaluationPathway,
  GradeBand,
  IngredientNodeResponse,
  IngredientParseStatus,
  LookupCacheStatus,
  NutritionBasis,
  NutritionDataState,
  NutritionValueOrigin,
  NutritionValueResponse,
  PolicyStatus,
  ProductIngredientResponse,
  ProductLookupErrorKind,
  ProductLookupResult,
  ProductResponse,
  ProductScoringResponse,
  ScoreabilityTier,
  ScoringBasis,
  ScoringEngineVersion,
  ScoringProfile,
  SourceRecordStatus,
  SourceRefreshStatus,
  SugarBasis,
} from "./types";

export const EXPECTED_SERVICE_NAME = "owls-nest-backend";

export interface HealthResponse {
  status: "ok";
  service: string;
  version: string;
}

export interface ProxyHealthResponse {
  status: "ok";
  backend: "reachable";
  database: "not_checked";
  service: string;
  version: string;
  note: string;
}

export type HealthBadgeKind = "loading" | "connected" | "disconnected";

export interface HealthConnectionState {
  badge: HealthBadgeKind;
  label: string;
}

const DEFAULT_API_BASE_URL = "http://localhost:8000";

const BARCODE_FORMATS = new Set<BarcodeFormat>([
  "EAN_8",
  "UPC_A",
  "EAN_13",
  "GTIN_14",
]);
const NUTRITION_BASES = new Set<NutritionBasis>(["100g", "100ml", "serving"]);
const NUTRITION_DATA_STATES = new Set<NutritionDataState>([
  "known",
  "unknown",
  "not_declared",
  "not_applicable",
  "invalid",
  "conflicting",
]);
const NUTRITION_ORIGINS = new Set<NutritionValueOrigin>([
  "declared",
  "inferred",
  "derived",
  "none",
]);
const INGREDIENT_PARSE_STATUSES = new Set<IngredientParseStatus>([
  "parsed",
  "raw_only",
  "unknown",
  "not_declared",
  "unparseable",
]);
const ALLERGEN_STATUSES = new Set<AllergenStatus>([
  "contains",
  "may_contain",
  "free_from",
  "unknown",
]);
const ALLERGEN_SOURCES = new Set<AllergenSource>([
  "declared",
  "inferred",
  "off_tag",
]);
const SOURCE_STATUSES = new Set<SourceRecordStatus>([
  "active",
  "invalidated_not_found",
  "invalidated_non_food",
]);
const REFRESH_STATUSES = new Set<SourceRefreshStatus>([
  "in_progress",
  "success",
  "failed_timeout",
  "failed_rate_limit",
  "failed_upstream",
  "failed_malformed",
  "not_found",
  "non_food",
]);
const CACHE_STATUSES = new Set<LookupCacheStatus>([
  "fresh_hit",
  "cache_miss_fetched",
  "refreshed",
  "stale_fallback",
]);
const SCORING_ENGINE_VERSIONS = new Set<ScoringEngineVersion>([
  "v1.0.0",
  "v1.1.0",
  "v2.0.0",
  "v3.0.0",
]);
const LEGACY_SCORING_PROFILES = new Set<string>([
  "general_solid_foods_100g",
  "non_dairy_beverages_100ml",
  "plain_drinking_water_100ml",
]);
const GOVERNED_V3_PROFILE_REGEX = /^[a-z0-9_]{3,64}$/;
const ENGINE_FAMILIES = new Set<EngineFamily>([
  "solid_core",
  "dairy_plant_milk",
  "cheese",
  "fats_nuts_seeds",
  "protein_mains",
  "beverage",
  "prepared_composite",
  "sweetener_ref",
]);
const SCOREABILITY_TIERS = new Set<ScoreabilityTier>([
  "reliable",
  "partial",
  "insufficient",
]);
const SCORING_BASES = new Set<ScoringBasis>(["100g", "100ml"]);
const SUGAR_BASES = new Set<SugarBasis>([
  "added_sugars",
  "total_sugars_fallback",
  "total_sugars_free_sugars",
  "intrinsic_fruit_sugars",
  "bounded_total_sugars_interval",
  "water_zero_declared",
]);
const COVERAGE_TIERS = new Set<CoverageTier>([
  "complete_direct",
  "proxy_complete",
  "high_partial",
  "moderate_partial",
  "insufficient",
]);
const CLASSIFICATION_DOMAINS = new Set<ClassificationDomain>([
  "human_edible",
  "animal_pet_food",
  "non_food",
  "uncertain_unclassified",
]);
const POLICY_STATUSES = new Set<PolicyStatus>([
  "draft",
  "scientific_review",
  "policy_excluded",
  "provisional_launch",
  "approved",
  "deprecated",
]);
const GRADE_BANDS = new Set<GradeBand>(["A", "B", "C", "D", "E"]);
const EVALUATION_PATHWAYS = new Set<EvaluationPathway>([
  "deterministic",
  "ai_assisted",
]);
const CATEGORY_EVIDENCE_FIELDS = new Set<CategoryEvidenceField>([
  "product_name",
  "generic_name",
  "ingredients_text",
  "categories_tags",
  "tags_sources_tags",
]);

function parseCategoryEvidenceCitations(
  raw: unknown,
  fieldName: string
): CategoryEvidenceCitationResponse[] {
  if (!Array.isArray(raw)) {
    throw new Error(`Expected array for '${fieldName}'`);
  }
  return raw.map((item, idx) => {
    const itemPath = `${fieldName}[${idx}]`;
    if (!isPlainObject(item)) {
      throw new Error(`Expected object for '${itemPath}'`);
    }
    const rawField = asString(item.field, `${itemPath}.field`);
    if (!CATEGORY_EVIDENCE_FIELDS.has(rawField as CategoryEvidenceField)) {
      throw new Error(`Invalid ${itemPath}.field '${rawField}'`);
    }
    const quote = asString(item.quote, `${itemPath}.quote`);
    if (quote.trim().length === 0 || quote.length > 300) {
      throw new Error(
        `Invalid ${itemPath}.quote: expected non-empty string up to 300 chars`
      );
    }
    return {
      field: rawField as CategoryEvidenceField,
      quote,
    };
  });
}

function isPlainObject(value: unknown): value is Record<string, unknown> {
  return value !== null && typeof value === "object" && !Array.isArray(value);
}

function asString(value: unknown, fieldName: string): string {
  if (typeof value !== "string") {
    throw new Error(`Expected string for '${fieldName}'`);
  }
  return value;
}

function asNullableString(value: unknown, fieldName: string): string | null {
  if (value === null) {
    return null;
  }
  if (typeof value !== "string") {
    throw new Error(`Expected string or null for '${fieldName}'`);
  }
  return value;
}

function asNullableDecimalString(
  value: unknown,
  fieldName: string
): string | null {
  if (value === null) {
    return null;
  }
  if (
    typeof value !== "string" ||
    value.trim() === "" ||
    !/^-?[0-9]+(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?$/.test(value.trim())
  ) {
    throw new Error(
      `Expected non-empty Decimal string or null for '${fieldName}'`
    );
  }
  return value;
}

function asNullableNonNegativeDecimalString(
  value: unknown,
  fieldName: string
): string | null {
  const dec = asNullableDecimalString(value, fieldName);
  if (dec === null) {
    return null;
  }
  const trimmed = dec.trim();
  if (trimmed.startsWith("-")) {
    throw new Error(`Expected non-negative Decimal string or null for '${fieldName}'`);
  }
  return dec;
}

function asNullableUnitIntervalDecimalString(
  value: unknown,
  fieldName: string
): string | null {
  const dec = asNullableNonNegativeDecimalString(value, fieldName);
  if (dec === null) {
    return null;
  }
  const numeric = Number(dec.trim());
  if (!Number.isFinite(numeric) || numeric < 0 || numeric > 1) {
    throw new Error(
      `Expected Decimal string in [0, 1] or null for '${fieldName}'`
    );
  }
  return dec;
}

function normalizeNonNegativeDecimalParts(raw: string): {
  isZero: boolean;
  adjustedExp: number;
  trimmedSig: string;
} {
  const match = /^([0-9]+)(?:\.([0-9]+))?(?:[eE]([+-]?[0-9]+))?$/.exec(
    raw.trim()
  );
  if (!match) {
    throw new Error(`Invalid non-negative decimal string '${raw}'`);
  }
  const intPart = match[1];
  const fracPart = match[2] ?? "";
  const explicitExp = match[3] ? Number.parseInt(match[3], 10) : 0;
  if (!Number.isSafeInteger(explicitExp)) {
    throw new Error(`Decimal exponent out of safe bounds in '${raw}'`);
  }
  const combined = intPart + fracPart;
  const noLeading = combined.replace(/^0+/, "");
  if (noLeading === "") {
    return { isZero: true, adjustedExp: 0, trimmedSig: "0" };
  }
  const adjustedExp = explicitExp - fracPart.length + noLeading.length - 1;
  const trimmedSig = noLeading.replace(/0+$/, "");
  return { isZero: false, adjustedExp, trimmedSig };
}

function compareNonNegativeDecimalStrings(a: string, b: string): -1 | 0 | 1 {
  const pa = normalizeNonNegativeDecimalParts(a);
  const pb = normalizeNonNegativeDecimalParts(b);
  if (pa.isZero && pb.isZero) return 0;
  if (pa.isZero) return -1;
  if (pb.isZero) return 1;
  if (pa.adjustedExp !== pb.adjustedExp) {
    return pa.adjustedExp < pb.adjustedExp ? -1 : 1;
  }
  if (pa.trimmedSig === pb.trimmedSig) return 0;
  return pa.trimmedSig < pb.trimmedSig ? -1 : 1;
}

function asNullableScoreDecimalString(
  value: unknown,
  fieldName: string
): string | null {
  const dec = asNullableNonNegativeDecimalString(value, fieldName);
  if (dec === null) {
    return null;
  }
  if (compareNonNegativeDecimalStrings(dec, "100") > 0) {
    throw new Error(
      `Expected Decimal string in [0, 100] or null for '${fieldName}'`
    );
  }
  return dec;
}

function asNullableNonNegativeInt(
  value: unknown,
  fieldName: string
): number | null {
  if (value === null) {
    return null;
  }
  if (typeof value !== "number" || !Number.isInteger(value) || value < 0) {
    throw new Error(
      `Expected non-negative integer or null for '${fieldName}'`
    );
  }
  return value;
}

function asNullableGradeBand(
  value: unknown,
  fieldName: string
): GradeBand | null {
  if (value === null) {
    return null;
  }
  const s = asString(value, fieldName);
  if (!GRADE_BANDS.has(s as GradeBand)) {
    throw new Error(`Invalid grade '${s}' for '${fieldName}'`);
  }
  return s as GradeBand;
}

function asStringArray(value: unknown, fieldName: string): string[] {
  if (!Array.isArray(value) || !value.every((item) => typeof item === "string")) {
    throw new Error(`Expected string[] for '${fieldName}'`);
  }
  return value;
}

function asStringRecord(
  value: unknown,
  fieldName: string
): Record<string, string> {
  if (!isPlainObject(value)) {
    throw new Error(`Expected string map for '${fieldName}'`);
  }
  for (const entryVal of Object.values(value)) {
    if (typeof entryVal !== "string") {
      throw new Error(`Expected string values in '${fieldName}'`);
    }
  }
  return value as Record<string, string>;
}

/**
 * Resolves the API base URL without ever exposing `INTERNAL_API_URL` to browser JS.
 * On the server (`typeof window === "undefined"`), checks `INTERNAL_API_URL` first,
 * then `NEXT_PUBLIC_API_URL`, then `"http://localhost:8000"`.
 */
export function resolveApiBaseUrl(explicitBaseUrl?: string): string {
  if (typeof explicitBaseUrl === "string" && explicitBaseUrl.trim() !== "") {
    return explicitBaseUrl.trim().replace(/\/+$/, "");
  }
  if (typeof window === "undefined") {
    const internalUrl = process.env.INTERNAL_API_URL?.trim();
    if (internalUrl) {
      return internalUrl.replace(/\/+$/, "");
    }
  }
  const publicUrl = process.env.NEXT_PUBLIC_API_URL?.trim();
  if (publicUrl) {
    return publicUrl.replace(/\/+$/, "");
  }
  return DEFAULT_API_BASE_URL;
}

/**
 * Strictly validates a parsed JSON payload against the authoritative
 * OWL's Nest GET /health contract:
 * { status: "ok", service: "owls-nest-backend", version: string }.
 */
export function parseHealthResponse(payload: unknown): HealthResponse {
  if (!isPlainObject(payload)) {
    throw new Error("Unexpected health response: expected a JSON object");
  }

  const receivedKeys = Object.keys(payload).join(", ") || "none";

  if (typeof payload.service !== "string" || payload.service.trim() === "") {
    throw new Error(
      `Unexpected health response: missing or invalid 'service' field ` +
        `(expected '${EXPECTED_SERVICE_NAME}'; received keys: ${receivedKeys})`
    );
  }

  if (payload.service !== EXPECTED_SERVICE_NAME) {
    throw new Error(
      `Unexpected health response: expected service '${EXPECTED_SERVICE_NAME}', ` +
        `received '${payload.service}'`
    );
  }

  if (typeof payload.version !== "string" || payload.version.trim() === "") {
    throw new Error(
      "Unexpected health response: missing or invalid 'version' field"
    );
  }

  if (typeof payload.status !== "string" || payload.status.trim() === "") {
    throw new Error(
      "Unexpected health response: missing or invalid 'status' field"
    );
  }

  if (payload.status !== "ok") {
    throw new Error(
      `Unexpected health response: expected status 'ok', received '${payload.status}'`
    );
  }

  return {
    status: "ok",
    service: payload.service,
    version: payload.version,
  };
}

/**
 * Derives UI connection state from the current fetch lifecycle and validated health payload.
 */
export function getHealthConnectionState(
  health: HealthResponse | null,
  error: string | null,
  loading: boolean
): HealthConnectionState {
  if (loading) {
    return {
      badge: "loading",
      label: "Connecting...",
    };
  }

  if (error !== null || health === null) {
    return {
      badge: "disconnected",
      label: "Disconnected",
    };
  }

  return {
    badge: "connected",
    label: "Connected (200 OK)",
  };
}

export async function checkBackendHealth(
  fetchImpl: typeof fetch = fetch
): Promise<HealthResponse> {
  const apiBaseUrl = resolveApiBaseUrl();
  const res = await fetchImpl(`${apiBaseUrl}/health`, {
    method: "GET",
    headers: {
      Accept: "application/json",
    },
    cache: "no-store",
  });

  if (!res.ok) {
    throw new Error(`Health check failed with status: ${res.status}`);
  }

  let data: unknown;
  try {
    data = await res.json();
  } catch {
    throw new Error("Unexpected health response: invalid JSON body");
  }

  return parseHealthResponse(data);
}

/**
 * Strictly validates the same-origin GET /api/health proxy envelope,
 * ensuring backend HTTP liveness remains distinct from database readiness.
 */
export function parseProxyHealthResponse(payload: unknown): ProxyHealthResponse {
  const base = parseHealthResponse(payload);
  const record = payload as Record<string, unknown>;
  if (record.backend !== "reachable") {
    throw new Error("Unexpected proxy health response: backend is not reachable");
  }
  if (record.database !== "not_checked") {
    throw new Error(
      "Unexpected proxy health response: database readiness must remain distinct ('not_checked')"
    );
  }
  const note =
    typeof record.note === "string" && record.note.trim() !== ""
      ? record.note
      : "Backend HTTP liveness verified; database readiness checked separately.";
  return {
    status: "ok",
    backend: "reachable",
    database: "not_checked",
    service: base.service,
    version: base.version,
    note,
  };
}

export const HEALTH_SESSION_STORAGE_KEY = "owls-nest-health-session-v1";
export const HEALTH_SESSION_CACHE_TTL_MS = 30_000;

interface CachedHealthRecord {
  checkedAt: number;
  payload: ProxyHealthResponse;
}

export interface HealthStorageAdapter {
  getItem(key: string): string | null;
  setItem(key: string, value: string): void;
  removeItem(key: string): void;
}

let inFlightProxyHealth: Promise<ProxyHealthResponse> | null = null;

function resolveDefaultSessionStorage(): HealthStorageAdapter | null {
  if (typeof window === "undefined") {
    return null;
  }
  try {
    return window.sessionStorage;
  } catch {
    return null;
  }
}

export function readHealthSessionCache(
  storage: HealthStorageAdapter | null = resolveDefaultSessionStorage(),
  nowMs: number = Date.now(),
  ttlMs: number = HEALTH_SESSION_CACHE_TTL_MS
): ProxyHealthResponse | null {
  if (!storage || ttlMs <= 0) {
    return null;
  }
  try {
    const raw = storage.getItem(HEALTH_SESSION_STORAGE_KEY);
    if (!raw) {
      return null;
    }
    const parsed = JSON.parse(raw) as Partial<CachedHealthRecord>;
    if (
      typeof parsed.checkedAt !== "number" ||
      !Number.isFinite(parsed.checkedAt)
    ) {
      storage.removeItem(HEALTH_SESSION_STORAGE_KEY);
      return null;
    }
    const ageMs = nowMs - parsed.checkedAt;
    if (ageMs < 0 || ageMs >= ttlMs) {
      storage.removeItem(HEALTH_SESSION_STORAGE_KEY);
      return null;
    }
    return parseProxyHealthResponse(parsed.payload);
  } catch {
    try {
      storage.removeItem(HEALTH_SESSION_STORAGE_KEY);
    } catch {
      // Ignore storage cleanup failures.
    }
    return null;
  }
}

export function writeHealthSessionCache(
  payload: ProxyHealthResponse,
  storage: HealthStorageAdapter | null = resolveDefaultSessionStorage(),
  nowMs: number = Date.now()
): void {
  if (!storage) {
    return;
  }
  try {
    const record: CachedHealthRecord = { checkedAt: nowMs, payload };
    storage.setItem(HEALTH_SESSION_STORAGE_KEY, JSON.stringify(record));
  } catch {
    // Ignore storage quota / privacy mode restrictions.
  }
}

export function clearHealthSessionCache(
  storage: HealthStorageAdapter | null = resolveDefaultSessionStorage()
): void {
  if (!storage) {
    return;
  }
  try {
    storage.removeItem(HEALTH_SESSION_STORAGE_KEY);
  } catch {
    // Ignore storage cleanup failures.
  }
}

export async function checkProxyHealthWithSessionCache(options: {
  forceRefresh?: boolean;
  fetchImpl?: typeof fetch;
  storage?: HealthStorageAdapter | null;
  nowMs?: () => number;
  ttlMs?: number;
} = {}): Promise<ProxyHealthResponse> {
  const forceRefresh = options.forceRefresh ?? false;
  const fetchImpl = options.fetchImpl ?? fetch;
  const storage =
    options.storage === undefined ? resolveDefaultSessionStorage() : options.storage;
  const nowFn = options.nowMs ?? (() => Date.now());
  const ttlMs = Math.min(
    HEALTH_SESSION_CACHE_TTL_MS,
    Math.max(0, options.ttlMs ?? HEALTH_SESSION_CACHE_TTL_MS)
  );

  if (!forceRefresh) {
    const cached = readHealthSessionCache(storage, nowFn(), ttlMs);
    if (cached !== null) {
      return cached;
    }
    if (inFlightProxyHealth !== null && fetchImpl === fetch && storage === resolveDefaultSessionStorage()) {
      return inFlightProxyHealth;
    }
  } else {
    clearHealthSessionCache(storage);
  }

  const runLiveCheck = async (): Promise<ProxyHealthResponse> => {
    try {
      const payload = await checkProxyHealth(fetchImpl);
      writeHealthSessionCache(payload, storage, nowFn());
      return payload;
    } catch (err) {
      clearHealthSessionCache(storage);
      throw err;
    }
  };

  if (fetchImpl === fetch && storage === resolveDefaultSessionStorage() && !forceRefresh) {
    const shared = runLiveCheck().finally(() => {
      if (inFlightProxyHealth === shared) {
        inFlightProxyHealth = null;
      }
    });
    inFlightProxyHealth = shared;
    return shared;
  }

  return runLiveCheck();
}

export async function checkProxyHealth(
  fetchImpl: typeof fetch = fetch
): Promise<ProxyHealthResponse> {
  const res = await fetchImpl("/api/health", {
    method: "GET",
    headers: {
      Accept: "application/json",
    },
    cache: "no-store",
  });

  let data: unknown = null;
  try {
    data = await res.json();
  } catch {
    throw new Error(`Health check failed with status ${res.status}`);
  }

  if (!res.ok) {
    if (isPlainObject(data) && typeof data.error === "string" && data.error.trim() !== "") {
      throw new Error(data.error);
    }
    throw new Error(`Health check failed with status: ${res.status}`);
  }

  return parseProxyHealthResponse(data);
}

function parseNutritionValue(raw: unknown, idx: number): NutritionValueResponse {
  if (!isPlainObject(raw)) {
    throw new Error(`Expected object for nutrition.facts[${idx}]`);
  }
  const nutrientKey = asString(
    raw.nutrient_key,
    `nutrition.facts[${idx}].nutrient_key`
  );
  const basis = asString(raw.basis, `nutrition.facts[${idx}].basis`);
  if (!NUTRITION_BASES.has(basis as NutritionBasis)) {
    throw new Error(`Invalid nutrition basis '${basis}'`);
  }
  const dataState = asString(
    raw.data_state,
    `nutrition.facts[${idx}].data_state`
  );
  if (!NUTRITION_DATA_STATES.has(dataState as NutritionDataState)) {
    throw new Error(`Invalid nutrition data_state '${dataState}'`);
  }
  const valueOrigin = asString(
    raw.value_origin,
    `nutrition.facts[${idx}].value_origin`
  );
  if (!NUTRITION_ORIGINS.has(valueOrigin as NutritionValueOrigin)) {
    throw new Error(`Invalid nutrition value_origin '${valueOrigin}'`);
  }

  const value = asNullableNonNegativeDecimalString(
    raw.value,
    `nutrition.facts[${idx}].value`
  );
  const reportedValue = asNullableNonNegativeDecimalString(
    raw.reported_value,
    `nutrition.facts[${idx}].reported_value`
  );

  if (dataState === "known") {
    if (value === null || reportedValue !== null) {
      throw new Error(
        `Invalid known nutrition entry '${nutrientKey}': value must be non-null and reported_value null`
      );
    }
    if (
      valueOrigin !== "declared" &&
      valueOrigin !== "inferred" &&
      valueOrigin !== "derived"
    ) {
      throw new Error(
        `Invalid known nutrition entry '${nutrientKey}': invalid value_origin '${valueOrigin}'`
      );
    }
  } else if (dataState === "conflicting") {
    if (value !== null || reportedValue === null) {
      throw new Error(
        `Invalid conflicting nutrition entry '${nutrientKey}': value must be null and reported_value non-null`
      );
    }
    if (valueOrigin !== "declared" && valueOrigin !== "inferred") {
      throw new Error(
        `Invalid conflicting nutrition entry '${nutrientKey}': value_origin must be 'declared' or 'inferred'`
      );
    }
  } else if (dataState === "invalid") {
    if (value !== null || reportedValue !== null) {
      throw new Error(
        `Invalid 'invalid' nutrition entry '${nutrientKey}': numeric values must be null`
      );
    }
    if (valueOrigin !== "declared" && valueOrigin !== "inferred") {
      throw new Error(
        `Invalid 'invalid' nutrition entry '${nutrientKey}': value_origin must be 'declared' or 'inferred'`
      );
    }
  } else {
    if (value !== null || reportedValue !== null) {
      throw new Error(
        `Invalid '${dataState}' nutrition entry '${nutrientKey}': numeric values must be null`
      );
    }
    if (valueOrigin !== "none") {
      throw new Error(
        `Invalid '${dataState}' nutrition entry '${nutrientKey}': value_origin must be 'none'`
      );
    }
  }

  return {
    nutrient_key: nutrientKey,
    basis: basis as NutritionBasis,
    value,
    reported_value: reportedValue,
    unit: asNullableString(raw.unit, `nutrition.facts[${idx}].unit`),
    data_state: dataState as NutritionDataState,
    value_origin: valueOrigin as NutritionValueOrigin,
    source_name: asString(
      raw.source_name,
      `nutrition.facts[${idx}].source_name`
    ),
    raw_value_text: asNullableString(
      raw.raw_value_text,
      `nutrition.facts[${idx}].raw_value_text`
    ),
    raw_unit: asNullableString(
      raw.raw_unit,
      `nutrition.facts[${idx}].raw_unit`
    ),
    issue: asNullableString(raw.issue, `nutrition.facts[${idx}].issue`),
  };
}

function parseIngredientNode(
  raw: unknown,
  path: string
): IngredientNodeResponse {
  if (!isPlainObject(raw)) {
    throw new Error(`Expected object for ${path}`);
  }
  if (
    typeof raw.position !== "number" ||
    !Number.isInteger(raw.position) ||
    raw.position < 1
  ) {
    throw new Error(`Expected positive integer for ${path}.position`);
  }
  if (!Array.isArray(raw.sub_ingredients)) {
    throw new Error(`Expected array for ${path}.sub_ingredients`);
  }
  let isInTaxonomy: boolean | null = null;
  if (raw.is_in_taxonomy !== undefined && raw.is_in_taxonomy !== null) {
    if (typeof raw.is_in_taxonomy !== "boolean") {
      throw new Error(`Expected boolean or null for ${path}.is_in_taxonomy`);
    }
    isInTaxonomy = raw.is_in_taxonomy;
  }
  const quantity =
    raw.quantity === undefined
      ? null
      : asNullableString(raw.quantity, `${path}.quantity`);
  return {
    position: raw.position,
    id: asNullableString(raw.id, `${path}.id`),
    text: asNullableString(raw.text, `${path}.text`),
    percent: asNullableDecimalString(raw.percent, `${path}.percent`),
    percent_estimate: asNullableDecimalString(
      raw.percent_estimate,
      `${path}.percent_estimate`
    ),
    percent_min: asNullableDecimalString(
      raw.percent_min,
      `${path}.percent_min`
    ),
    percent_max: asNullableDecimalString(
      raw.percent_max,
      `${path}.percent_max`
    ),
    raw_percentages: asStringRecord(
      raw.raw_percentages,
      `${path}.raw_percentages`
    ),
    vegan: asNullableString(raw.vegan, `${path}.vegan`),
    vegetarian: asNullableString(raw.vegetarian, `${path}.vegetarian`),
    from_palm_oil: asNullableString(raw.from_palm_oil, `${path}.from_palm_oil`),
    quantity,
    is_in_taxonomy: isInTaxonomy,
    sub_ingredients: raw.sub_ingredients.map((child, idx) =>
      parseIngredientNode(child, `${path}.sub_ingredients[${idx}]`)
    ),
  };
}

function parseIngredientStatement(
  raw: unknown,
  idx: number
): ProductIngredientResponse {
  if (!isPlainObject(raw)) {
    throw new Error(`Expected object for ingredients[${idx}]`);
  }
  const parseStatus = asString(
    raw.parse_status,
    `ingredients[${idx}].parse_status`
  );
  if (!INGREDIENT_PARSE_STATUSES.has(parseStatus as IngredientParseStatus)) {
    throw new Error(`Invalid ingredient parse_status '${parseStatus}'`);
  }
  let parsedItems: IngredientNodeResponse[] | null = null;
  if (raw.parsed_items !== null) {
    if (!Array.isArray(raw.parsed_items)) {
      throw new Error(
        `Expected array or null for ingredients[${idx}].parsed_items`
      );
    }
    parsedItems = raw.parsed_items.map((node, nodeIdx) =>
      parseIngredientNode(
        node,
        `ingredients[${idx}].parsed_items[${nodeIdx}]`
      )
    );
  }
  return {
    language: asString(raw.language, `ingredients[${idx}].language`),
    raw_text: asNullableString(raw.raw_text, `ingredients[${idx}].raw_text`),
    parse_status: parseStatus as IngredientParseStatus,
    source_name: asString(raw.source_name, `ingredients[${idx}].source_name`),
    parsed_items: parsedItems,
  };
}

function parseAllergenItem(raw: unknown, idx: number): AllergenItemResponse {
  if (!isPlainObject(raw)) {
    throw new Error(`Expected object for allergens.items[${idx}]`);
  }
  const status = asString(raw.status, `allergens.items[${idx}].status`);
  if (!ALLERGEN_STATUSES.has(status as AllergenStatus)) {
    throw new Error(`Invalid allergen status '${status}'`);
  }
  const source = asString(raw.source, `allergens.items[${idx}].source`);
  if (!ALLERGEN_SOURCES.has(source as AllergenSource)) {
    throw new Error(`Invalid allergen source '${source}'`);
  }
  if (status === "free_from" && source !== "declared") {
    throw new Error(
      `Invalid allergen entry '${String(raw.allergen_tag)}': 'free_from' requires 'declared' source`
    );
  }
  return {
    allergen_tag: asString(
      raw.allergen_tag,
      `allergens.items[${idx}].allergen_tag`
    ),
    allergen_name: asString(
      raw.allergen_name,
      `allergens.items[${idx}].allergen_name`
    ),
    status: status as AllergenStatus,
    source: source as AllergenSource,
    raw_tag: asNullableString(raw.raw_tag, `allergens.items[${idx}].raw_tag`),
  };
}

function parseProductScoring(raw: unknown): ProductScoringResponse {
  if (!isPlainObject(raw)) {
    throw new Error("Expected object or null for 'scoring'");
  }
  const engineVersion = asString(raw.engine_version, "scoring.engine_version");
  if (!SCORING_ENGINE_VERSIONS.has(engineVersion as ScoringEngineVersion)) {
    throw new Error(`Invalid scoring.engine_version '${engineVersion}'`);
  }
  if (typeof raw.scoreable !== "boolean") {
    throw new Error("Expected boolean for 'scoring.scoreable'");
  }
  if (typeof raw.is_interval !== "boolean") {
    throw new Error("Expected boolean for 'scoring.is_interval'");
  }
  if (typeof raw.protein_capped !== "boolean") {
    throw new Error("Expected boolean for 'scoring.protein_capped'");
  }

  let profile: ScoringProfile | null = null;
  if (raw.profile !== null) {
    const rawProfile = asString(raw.profile, "scoring.profile");
    if (engineVersion === "v3.0.0") {
      if (!GOVERNED_V3_PROFILE_REGEX.test(rawProfile)) {
        throw new Error(`Invalid v3.0.0 scoring.profile '${rawProfile}'`);
      }
    } else if (!LEGACY_SCORING_PROFILES.has(rawProfile)) {
      throw new Error(`Invalid scoring.profile '${rawProfile}'`);
    }
    profile = rawProfile;
  }

  let engineFamily: EngineFamily | null = null;
  if (raw.engine_family !== undefined && raw.engine_family !== null) {
    const rawFamily = asString(raw.engine_family, "scoring.engine_family");
    if (!ENGINE_FAMILIES.has(rawFamily as EngineFamily)) {
      throw new Error(`Invalid scoring.engine_family '${rawFamily}'`);
    }
    engineFamily = rawFamily as EngineFamily;
  }

  let scoreabilityTier: ScoreabilityTier | null = null;
  if (raw.scoreability_tier !== undefined && raw.scoreability_tier !== null) {
    const rawScoreability = asString(raw.scoreability_tier, "scoring.scoreability_tier");
    if (!SCOREABILITY_TIERS.has(rawScoreability as ScoreabilityTier)) {
      throw new Error(`Invalid scoring.scoreability_tier '${rawScoreability}'`);
    }
    scoreabilityTier = rawScoreability as ScoreabilityTier;
  }

  const profileLabel =
    raw.profile_label === undefined
      ? null
      : asNullableString(raw.profile_label, "scoring.profile_label");

  let basis: ScoringBasis | null = null;
  if (raw.basis !== null) {
    const rawBasis = asString(raw.basis, "scoring.basis");
    if (!SCORING_BASES.has(rawBasis as ScoringBasis)) {
      throw new Error(`Invalid scoring.basis '${rawBasis}'`);
    }
    basis = rawBasis as ScoringBasis;
  }

  let sugarBasis: SugarBasis | null = null;
  if (raw.sugar_basis !== null) {
    const rawSugarBasis = asString(raw.sugar_basis, "scoring.sugar_basis");
    if (!SUGAR_BASES.has(rawSugarBasis as SugarBasis)) {
      throw new Error(`Invalid scoring.sugar_basis '${rawSugarBasis}'`);
    }
    sugarBasis = rawSugarBasis as SugarBasis;
  }

  let classificationDomain: ClassificationDomain | null = null;
  if (
    raw.classification_domain !== undefined &&
    raw.classification_domain !== null
  ) {
    const rawDomain = asString(
      raw.classification_domain,
      "scoring.classification_domain"
    );
    if (!CLASSIFICATION_DOMAINS.has(rawDomain as ClassificationDomain)) {
      throw new Error(`Invalid scoring.classification_domain '${rawDomain}'`);
    }
    classificationDomain = rawDomain as ClassificationDomain;
  }

  const categoryId =
    raw.category_id === undefined
      ? null
      : asNullableString(raw.category_id, "scoring.category_id");

  let policyStatus: PolicyStatus | null = null;
  if (raw.policy_status !== undefined && raw.policy_status !== null) {
    const rawPolicy = asString(raw.policy_status, "scoring.policy_status");
    if (!POLICY_STATUSES.has(rawPolicy as PolicyStatus)) {
      throw new Error(`Invalid scoring.policy_status '${rawPolicy}'`);
    }
    policyStatus = rawPolicy as PolicyStatus;
  }

  const score = asNullableScoreDecimalString(raw.score, "scoring.score");
  const scoreMin = asNullableScoreDecimalString(
    raw.score_min,
    "scoring.score_min"
  );
  const scoreMax = asNullableScoreDecimalString(
    raw.score_max,
    "scoring.score_max"
  );
  const grade = asNullableGradeBand(raw.grade, "scoring.grade");
  const gradeMin = asNullableGradeBand(raw.grade_min, "scoring.grade_min");
  const gradeMax = asNullableGradeBand(raw.grade_max, "scoring.grade_max");
  const withholdingReason = asNullableString(
    raw.withholding_reason,
    "scoring.withholding_reason"
  );

  if (!raw.scoreable) {
    if (!withholdingReason || withholdingReason.trim() === "") {
      throw new Error(
        "Withheld scoring payload must include non-empty 'scoring.withholding_reason'"
      );
    }
    if (raw.is_interval) {
      throw new Error("Withheld scoring payload cannot set 'scoring.is_interval' to true");
    }
    if (
      score !== null ||
      scoreMin !== null ||
      scoreMax !== null ||
      grade !== null ||
      gradeMin !== null ||
      gradeMax !== null
    ) {
      throw new Error("Withheld scoring payload must leave scores and grades null");
    }
  } else {
    if (withholdingReason !== null) {
      throw new Error("Scoreable payload must have null 'scoring.withholding_reason'");
    }
    if (!raw.is_interval) {
      if (score === null || grade === null) {
        throw new Error(
          "Point scoring payload must define both 'scoring.score' and 'scoring.grade'"
        );
      }
      if (
        scoreMin !== null ||
        scoreMax !== null ||
        gradeMin !== null ||
        gradeMax !== null
      ) {
        throw new Error("Point scoring payload must leave interval fields null");
      }
    } else {
      if (score !== null) {
        throw new Error("Interval scoring payload must leave point score null");
      }
      if (
        scoreMin === null ||
        scoreMax === null ||
        gradeMin === null ||
        gradeMax === null
      ) {
        throw new Error(
          "Interval scoring payload must define score_min, score_max, grade_min, and grade_max"
        );
      }
      if (compareNonNegativeDecimalStrings(scoreMin, scoreMax) >= 0) {
        throw new Error("Interval scoring payload must satisfy score_min < score_max");
      }
      if (gradeMin === gradeMax) {
        if (grade !== null && grade !== gradeMin) {
          throw new Error(
            "Single-band interval payload must match grade_min/grade_max when grade is set"
          );
        }
      } else if (grade !== null) {
        throw new Error(
          "Multi-band interval scoring payload must leave point grade null"
        );
      }
    }
  }

  let coverageTier: CoverageTier | null = null;
  if (raw.coverage_tier !== undefined && raw.coverage_tier !== null) {
    const rawTier = asString(raw.coverage_tier, "scoring.coverage_tier");
    if (!COVERAGE_TIERS.has(rawTier as CoverageTier)) {
      throw new Error(`Invalid scoring.coverage_tier '${rawTier}'`);
    }
    coverageTier = rawTier as CoverageTier;
  }

  let evaluationPathway: EvaluationPathway = "deterministic";
  if (raw.evaluation_pathway !== undefined) {
    const rawPathway = asString(
      raw.evaluation_pathway,
      "scoring.evaluation_pathway"
    );
    if (!EVALUATION_PATHWAYS.has(rawPathway as EvaluationPathway)) {
      throw new Error(`Invalid scoring.evaluation_pathway '${rawPathway}'`);
    }
    evaluationPathway = rawPathway as EvaluationPathway;
  }

  const aiMethodologyVersion =
    raw.ai_methodology_version === undefined
      ? null
      : asNullableString(
          raw.ai_methodology_version,
          "scoring.ai_methodology_version"
        );
  const categoryResolutionExplanation =
    raw.category_resolution_explanation === undefined
      ? null
      : asNullableString(
          raw.category_resolution_explanation,
          "scoring.category_resolution_explanation"
        );
  const categoryEvidenceCitations =
    raw.category_evidence_citations === undefined
      ? []
      : parseCategoryEvidenceCitations(
          raw.category_evidence_citations,
          "scoring.category_evidence_citations"
        );

  if (evaluationPathway === "deterministic") {
    if (aiMethodologyVersion !== null) {
      throw new Error(
        "Deterministic scoring response must not set scoring.ai_methodology_version"
      );
    }
    if (categoryResolutionExplanation !== null) {
      throw new Error(
        "Deterministic scoring response must not set scoring.category_resolution_explanation"
      );
    }
    if (categoryEvidenceCitations.length > 0) {
      throw new Error(
        "Deterministic scoring response must not include scoring.category_evidence_citations"
      );
    }
  } else {
    if (!raw.scoreable) {
      throw new Error("AI-assisted scoring response must be scoreable");
    }
    if (
      aiMethodologyVersion === null ||
      aiMethodologyVersion.trim().length === 0
    ) {
      throw new Error(
        "AI-assisted scoring response must define scoring.ai_methodology_version"
      );
    }
  }

  return {
    engine_version: engineVersion as ScoringEngineVersion,
    scoreable: raw.scoreable,
    profile,
    engine_family: engineFamily,
    scoreability_tier: scoreabilityTier,
    profile_label: profileLabel,
    basis,
    sugar_basis: sugarBasis,
    is_interval: raw.is_interval,
    score,
    score_min: scoreMin,
    score_max: scoreMax,
    grade,
    grade_min: gradeMin,
    grade_max: gradeMax,
    withholding_reason: withholdingReason,
    missing_inputs: asStringArray(raw.missing_inputs, "scoring.missing_inputs"),
    warnings: asStringArray(raw.warnings, "scoring.warnings"),
    negative_points: asNullableNonNegativeInt(
      raw.negative_points,
      "scoring.negative_points"
    ),
    positive_points_min: asNullableNonNegativeInt(
      raw.positive_points_min,
      "scoring.positive_points_min"
    ),
    positive_points_max: asNullableNonNegativeInt(
      raw.positive_points_max,
      "scoring.positive_points_max"
    ),
    protein_capped: raw.protein_capped,
    classification_domain: classificationDomain,
    category_id: categoryId,
    policy_status: policyStatus,
    direct_coverage_percent:
      raw.direct_coverage_percent === undefined
        ? null
        : asNullableScoreDecimalString(
            raw.direct_coverage_percent,
            "scoring.direct_coverage_percent"
          ),
    effective_coverage_percent:
      raw.effective_coverage_percent === undefined
        ? null
        : asNullableScoreDecimalString(
            raw.effective_coverage_percent,
            "scoring.effective_coverage_percent"
          ),
    coverage_tier: coverageTier,
    available_dimensions_count:
      raw.available_dimensions_count === undefined
        ? null
        : asNullableNonNegativeInt(
            raw.available_dimensions_count,
            "scoring.available_dimensions_count"
          ),
    total_dimensions_count:
      raw.total_dimensions_count === undefined
        ? null
        : asNullableNonNegativeInt(
            raw.total_dimensions_count,
            "scoring.total_dimensions_count"
          ),
    dimension_breakdown:
      raw.dimension_breakdown === undefined || raw.dimension_breakdown === null
        ? undefined
        : asStringRecord(raw.dimension_breakdown, "scoring.dimension_breakdown"),
    score_floor:
      raw.score_floor === undefined
        ? null
        : asNullableScoreDecimalString(raw.score_floor, "scoring.score_floor"),
    score_ceiling:
      raw.score_ceiling === undefined
        ? null
        : asNullableScoreDecimalString(raw.score_ceiling, "scoring.score_ceiling"),
    explanation_summary:
      raw.explanation_summary === undefined
        ? null
        : asNullableString(
            raw.explanation_summary,
            "scoring.explanation_summary"
          ),
    evaluation_pathway: evaluationPathway,
    ai_methodology_version: aiMethodologyVersion,
    category_resolution_explanation: categoryResolutionExplanation,
    category_evidence_citations: categoryEvidenceCitations,
    computed_at: asString(raw.computed_at, "scoring.computed_at"),
    disclaimer: asString(raw.disclaimer, "scoring.disclaimer"),
  };
}

export function parseProductResponse(payload: unknown): ProductResponse {
  if (!isPlainObject(payload)) {
    throw new Error("Unexpected product response: expected a JSON object");
  }
  if (payload.product_type !== "food") {
    throw new Error(
      `Unexpected product response: unsupported product_type '${String(payload.product_type)}'`
    );
  }

  let barcodeFormat: BarcodeFormat | null = null;
  if (payload.barcode_format !== null) {
    const rawFormat = asString(payload.barcode_format, "barcode_format");
    if (!BARCODE_FORMATS.has(rawFormat as BarcodeFormat)) {
      throw new Error(`Invalid barcode_format '${rawFormat}'`);
    }
    barcodeFormat = rawFormat as BarcodeFormat;
  }

  if (!isPlainObject(payload.identity)) {
    throw new Error("Expected object for 'identity'");
  }
  if (!isPlainObject(payload.nutrition) || !Array.isArray(payload.nutrition.facts)) {
    throw new Error("Expected object with facts[] for 'nutrition'");
  }
  if (!Array.isArray(payload.ingredients)) {
    throw new Error("Expected array for 'ingredients'");
  }
  if (
    !isPlainObject(payload.allergens) ||
    !Array.isArray(payload.allergens.items) ||
    !Array.isArray(payload.allergens.conflicts)
  ) {
    throw new Error("Expected items[] and conflicts[] for 'allergens'");
  }
  if (!isPlainObject(payload.data_quality)) {
    throw new Error("Expected object for 'data_quality'");
  }
  if (!isPlainObject(payload.provenance)) {
    throw new Error("Expected object for 'provenance'");
  }

  const sourceStatus = asString(
    payload.provenance.source_status,
    "provenance.source_status"
  );
  if (!SOURCE_STATUSES.has(sourceStatus as SourceRecordStatus)) {
    throw new Error(`Invalid provenance.source_status '${sourceStatus}'`);
  }
  const lastRefreshStatus = asString(
    payload.provenance.last_refresh_status,
    "provenance.last_refresh_status"
  );
  if (!REFRESH_STATUSES.has(lastRefreshStatus as SourceRefreshStatus)) {
    throw new Error(
      `Invalid provenance.last_refresh_status '${lastRefreshStatus}'`
    );
  }
  const cacheStatus = asString(
    payload.provenance.cache_status,
    "provenance.cache_status"
  );
  if (!CACHE_STATUSES.has(cacheStatus as LookupCacheStatus)) {
    throw new Error(`Invalid provenance.cache_status '${cacheStatus}'`);
  }
  if (typeof payload.provenance.freshness_warning !== "boolean") {
    throw new Error("Expected boolean for 'provenance.freshness_warning'");
  }
  if (
    payload.provenance.source_schema_version !== null &&
    (typeof payload.provenance.source_schema_version !== "number" ||
      !Number.isInteger(payload.provenance.source_schema_version))
  ) {
    throw new Error(
      "Expected integer or null for 'provenance.source_schema_version'"
    );
  }

  const conflicts = payload.allergens.conflicts.map((raw, idx) => {
    if (!isPlainObject(raw)) {
      throw new Error(`Expected object for allergens.conflicts[${idx}]`);
    }
    const statuses = asStringArray(
      raw.statuses,
      `allergens.conflicts[${idx}].statuses`
    );
    if (
      statuses.length < 2 ||
      !statuses.every((st) => ALLERGEN_STATUSES.has(st as AllergenStatus))
    ) {
      throw new Error(`Invalid statuses in allergens.conflicts[${idx}]`);
    }
    const sources = asStringArray(
      raw.sources,
      `allergens.conflicts[${idx}].sources`
    );
    if (!sources.every((src) => ALLERGEN_SOURCES.has(src as AllergenSource))) {
      throw new Error(`Invalid sources in allergens.conflicts[${idx}]`);
    }
    return {
      allergen_tag: asString(
        raw.allergen_tag,
        `allergens.conflicts[${idx}].allergen_tag`
      ),
      allergen_name: asString(
        raw.allergen_name,
        `allergens.conflicts[${idx}].allergen_name`
      ),
      statuses: statuses as AllergenStatus[],
      sources: sources as AllergenSource[],
    };
  });

  const scoring =
    payload.scoring === undefined || payload.scoring === null
      ? null
      : parseProductScoring(payload.scoring);

  return {
    gtin14: asString(payload.gtin14, "gtin14"),
    barcode: asString(payload.barcode, "barcode"),
    barcode_format: barcodeFormat,
    product_type: "food",
    identity: {
      name: asNullableString(payload.identity.name, "identity.name"),
      brand: asNullableString(payload.identity.brand, "identity.brand"),
      generic_name: asNullableString(
        payload.identity.generic_name,
        "identity.generic_name"
      ),
      quantity_text: asNullableString(
        payload.identity.quantity_text,
        "identity.quantity_text"
      ),
      serving_size_text: asNullableString(
        payload.identity.serving_size_text,
        "identity.serving_size_text"
      ),
      serving_quantity: asNullableNonNegativeDecimalString(
        payload.identity.serving_quantity,
        "identity.serving_quantity"
      ),
      serving_quantity_unit: asNullableString(
        payload.identity.serving_quantity_unit,
        "identity.serving_quantity_unit"
      ),
      image_url: asNullableString(
        payload.identity.image_url,
        "identity.image_url"
      ),
      image_thumb_url: asNullableString(
        payload.identity.image_thumb_url,
        "identity.image_thumb_url"
      ),
      primary_lang: asNullableString(
        payload.identity.primary_lang,
        "identity.primary_lang"
      ),
      countries_tags: asStringArray(
        payload.identity.countries_tags,
        "identity.countries_tags"
      ),
      languages_tags: asStringArray(
        payload.identity.languages_tags,
        "identity.languages_tags"
      ),
      categories_tags:
        payload.identity.categories_tags === undefined ||
        payload.identity.categories_tags === null
          ? []
          : asStringArray(
              payload.identity.categories_tags,
              "identity.categories_tags"
            ),
    },
    nutrition: {
      facts: payload.nutrition.facts.map((item, idx) =>
        parseNutritionValue(item, idx)
      ),
      missing_fields: asStringArray(
        payload.nutrition.missing_fields,
        "nutrition.missing_fields"
      ),
    },
    ingredients: payload.ingredients.map((item, idx) =>
      parseIngredientStatement(item, idx)
    ),
    allergens: {
      items: payload.allergens.items.map((item, idx) =>
        parseAllergenItem(item, idx)
      ),
      conflicts,
    },
    scoring,
    data_quality: {
      source_completeness_score: asNullableUnitIntervalDecimalString(
        payload.data_quality.source_completeness_score,
        "data_quality.source_completeness_score"
      ),
      source_completeness_origin: asNullableString(
        payload.data_quality.source_completeness_origin,
        "data_quality.source_completeness_origin"
      ),
      field_states: asStringRecord(
        payload.data_quality.field_states,
        "data_quality.field_states"
      ),
      warnings: asStringArray(
        payload.data_quality.warnings,
        "data_quality.warnings"
      ),
      errors: asStringArray(payload.data_quality.errors, "data_quality.errors"),
    },
    provenance: {
      source_name: asString(
        payload.provenance.source_name,
        "provenance.source_name"
      ),
      source_api_version: asString(
        payload.provenance.source_api_version,
        "provenance.source_api_version"
      ),
      source_product_id: asString(
        payload.provenance.source_product_id,
        "provenance.source_product_id"
      ),
      source_schema_version: payload.provenance.source_schema_version,
      source_language: asNullableString(
        payload.provenance.source_language,
        "provenance.source_language"
      ),
      source_last_modified_at: asNullableString(
        payload.provenance.source_last_modified_at,
        "provenance.source_last_modified_at"
      ),
      retrieved_at: asString(
        payload.provenance.retrieved_at,
        "provenance.retrieved_at"
      ),
      normalized_at: asString(
        payload.provenance.normalized_at,
        "provenance.normalized_at"
      ),
      expires_at: asString(
        payload.provenance.expires_at,
        "provenance.expires_at"
      ),
      source_status: sourceStatus as SourceRecordStatus,
      last_refresh_status: lastRefreshStatus as SourceRefreshStatus,
      cache_status: cacheStatus as LookupCacheStatus,
      freshness_warning: payload.provenance.freshness_warning,
      stale_reason: asNullableString(
        payload.provenance.stale_reason,
        "provenance.stale_reason"
      ),
      attribution: asString(
        payload.provenance.attribution,
        "provenance.attribution"
      ),
      disclaimer: asString(
        payload.provenance.disclaimer,
        "provenance.disclaimer"
      ),
    },
  };
}

export function parseErrorResponse(payload: unknown): ErrorResponse {
  if (!isPlainObject(payload) || !isPlainObject(payload.error)) {
    throw new Error("Unexpected error response: expected { error: { ... } }");
  }
  const { code, message, details } = payload.error;
  if (typeof code !== "string" || code.trim() === "") {
    throw new Error("Unexpected error response: missing error.code");
  }
  if (typeof message !== "string" || message.trim() === "") {
    throw new Error("Unexpected error response: missing error.message");
  }
  if (details !== undefined && details !== null && !isPlainObject(details)) {
    throw new Error(
      "Unexpected error response: error.details must be an object or null"
    );
  }
  return {
    error: {
      code,
      message,
      details: details ?? null,
    },
  };
}

export function parseRetryAfterHeader(
  headerValue: string | null,
  details?: Record<string, unknown> | null,
  nowMs: number = Date.now()
): number | null {
  if (headerValue !== null) {
    const trimmed = headerValue.trim();
    if (/^[0-9]+$/.test(trimmed)) {
      return Number(trimmed);
    }
    if (trimmed !== "") {
      const targetMs = Date.parse(trimmed);
      if (!Number.isNaN(targetMs)) {
        return Math.max(0, Math.ceil((targetMs - nowMs) / 1000));
      }
    }
  }
  const detailVal = details?.retry_after_seconds;
  if (
    typeof detailVal === "number" &&
    Number.isInteger(detailVal) &&
    detailVal >= 0
  ) {
    return detailVal;
  }
  return null;
}

export function mapHttpErrorKind(
  status: number,
  code: string
): ProductLookupErrorKind {
  if (status === 422 && code === "INVALID_BARCODE") {
    return "invalid_barcode";
  }
  if (status === 429) {
    return "http_rate_limited";
  }
  if (status === 404) {
    return code === "NON_FOOD_PRODUCT" ? "non_food" : "not_found";
  }
  if (status === 502) {
    return "upstream_malformed";
  }
  if (status === 503) {
    if (code === "LOCAL_RATE_LIMITED") {
      return "local_rate_limited";
    }
    if (code === "UPSTREAM_RATE_LIMITED") {
      return "upstream_rate_limited";
    }
    if (code === "UPSTREAM_TIMEOUT") {
      return "upstream_timeout";
    }
    return "upstream_unavailable";
  }
  return "internal_error";
}

const DEFAULT_PRODUCT_FETCH_TIMEOUT_MS = 30_000;

export interface FetchProductOptions {
  fetchImpl?: typeof fetch;
  baseUrl?: string;
  signal?: AbortSignal;
  timeoutMs?: number;
}

function isTimeoutOrAbortError(err: unknown): boolean {
  return (
    err instanceof Error &&
    (err.name === "TimeoutError" || err.name === "AbortError")
  );
}

export async function fetchProductByBarcode(
  rawBarcode: string,
  options: FetchProductOptions = {}
): Promise<ProductLookupResult> {
  const fetchImpl = options.fetchImpl ?? fetch;
  const apiBaseUrl = resolveApiBaseUrl(options.baseUrl);
  const trimmed = rawBarcode.trim();
  const pathBarcode = trimmed === "" ? rawBarcode : trimmed;
  const url = `${apiBaseUrl}/api/v1/products/${encodeURIComponent(pathBarcode)}`;

  const timeoutMs = options.timeoutMs ?? DEFAULT_PRODUCT_FETCH_TIMEOUT_MS;
  let internalController: AbortController | null = null;
  let timeoutId: ReturnType<typeof setTimeout> | null = null;
  let requestSignal = options.signal;

  if (!requestSignal && timeoutMs > 0) {
    if (typeof AbortSignal !== "undefined" && typeof AbortSignal.timeout === "function") {
      requestSignal = AbortSignal.timeout(timeoutMs);
    } else if (typeof AbortController !== "undefined") {
      internalController = new AbortController();
      requestSignal = internalController.signal;
      timeoutId = setTimeout(() => internalController?.abort(), timeoutMs);
    }
  }

  let res: Response;
  try {
    res = await fetchImpl(url, {
      method: "GET",
      headers: {
        Accept: "application/json",
      },
      cache: "no-store",
      signal: requestSignal,
    });
  } catch (err: unknown) {
    const timedOut = isTimeoutOrAbortError(err);
    return {
      ok: false,
      status: null,
      kind: "network_error",
      error: {
        code: timedOut ? "REQUEST_TIMEOUT" : "NETWORK_ERROR",
        message: timedOut
          ? "The product lookup request timed out. Please try again in a moment."
          : err instanceof Error && err.message.trim() !== ""
            ? err.message
            : "Unable to reach the product lookup service.",
        details: null,
      },
      retryAfterSeconds: null,
    };
  } finally {
    if (timeoutId !== null) {
      clearTimeout(timeoutId);
    }
  }

  let data: unknown;
  try {
    data = await res.json();
  } catch {
    return {
      ok: false,
      status: res.status,
      kind: "malformed_response",
      error: {
        code: "MALFORMED_API_RESPONSE",
        message: `Received invalid JSON from product API (HTTP ${res.status}).`,
        details: null,
      },
      retryAfterSeconds: parseRetryAfterHeader(res.headers.get("retry-after")),
    };
  }

  if (res.ok) {
    try {
      const product = parseProductResponse(data);
      return {
        ok: true,
        status: 200,
        product,
      };
    } catch (err: unknown) {
      return {
        ok: false,
        status: res.status,
        kind: "malformed_response",
        error: {
          code: "MALFORMED_PRODUCT_PAYLOAD",
          message:
            err instanceof Error
              ? err.message
              : "Received malformed product payload.",
          details: null,
        },
        retryAfterSeconds: null,
      };
    }
  }

  try {
    const errPayload = parseErrorResponse(data);
    return {
      ok: false,
      status: res.status,
      kind: mapHttpErrorKind(res.status, errPayload.error.code),
      error: errPayload.error,
      retryAfterSeconds: parseRetryAfterHeader(
        res.headers.get("retry-after"),
        errPayload.error.details
      ),
    };
  } catch {
    return {
      ok: false,
      status: res.status,
      kind: "malformed_response",
      error: {
        code: "MALFORMED_ERROR_RESPONSE",
        message: `Product lookup failed with HTTP ${res.status} and an unrecognized error envelope.`,
        details: null,
      },
      retryAfterSeconds: parseRetryAfterHeader(res.headers.get("retry-after")),
    };
  }
}
