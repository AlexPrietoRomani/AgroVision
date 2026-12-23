/**
 * Agronomic alerts threshold persistence and state classification helpers.
 */

export const ALERTS_STORAGE_KEY = "agrovision_alert_thresholds";
export const DEFAULT_THRESHOLDS = { drop_pct: 15, frost_c: 2 };

function clamp(value, min, max, fallback) {
  const num = Number(value);
  if (!Number.isFinite(num)) return fallback;
  return Math.max(min, Math.min(max, num));
}

/**
 * Clamps alert thresholds to the backend contract ranges (drop_pct 5..80, frost_c -10..10).
 * @param {Partial<{ drop_pct: number, frost_c: number }>} raw
 * @returns {{ drop_pct: number, frost_c: number }}
 */
export function clampThresholds(raw = {}) {
  return {
    drop_pct: raw?.drop_pct === null || raw?.drop_pct === undefined
      ? DEFAULT_THRESHOLDS.drop_pct
      : clamp(raw.drop_pct, 5, 80, DEFAULT_THRESHOLDS.drop_pct),
    frost_c: raw?.frost_c === null || raw?.frost_c === undefined
      ? DEFAULT_THRESHOLDS.frost_c
      : clamp(raw.frost_c, -10, 10, DEFAULT_THRESHOLDS.frost_c),
  };
}

/**
 * Loads saved alert thresholds from storage safely.
 * @param {Storage | null | undefined} storage
 * @returns {{ drop_pct: number, frost_c: number }}
 */
export function loadThresholds(storage) {
  try {
    const raw = storage ? storage.getItem(ALERTS_STORAGE_KEY) : null;
    if (!raw) return { ...DEFAULT_THRESHOLDS };
    return clampThresholds(JSON.parse(raw));
  } catch {
    return { ...DEFAULT_THRESHOLDS };
  }
}

/**
 * Saves clamped alert thresholds to storage safely.
 * @param {Storage | null | undefined} storage
 * @param {Partial<{ drop_pct: number, frost_c: number }>} thresholds
 */
export function saveThresholds(storage, thresholds) {
  try {
    if (storage) {
      storage.setItem(ALERTS_STORAGE_KEY, JSON.stringify(clampThresholds(thresholds)));
    }
  } catch {
    // Storage may be unavailable.
  }
}

/**
 * Classifies the alert panel view state without ever conflating errors or pending evaluations with "clean".
 * @param {{ alerts?: any[], not_evaluated?: any[], error?: string | null }} payload
 * @returns {"error" | "has_alerts" | "pending_only" | "clean"}
 */
export function classifyAlertsState({ alerts = [], not_evaluated = [], error = null } = {}) {
  if (error) return "error";
  if (Array.isArray(alerts) && alerts.length > 0) return "has_alerts";
  if (Array.isArray(not_evaluated) && not_evaluated.length > 0) return "pending_only";
  return "clean";
}
