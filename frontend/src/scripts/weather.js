/**
 * Null-safe weather calculation, aggregation, and formatting helpers.
 * Never turns missing/null data into a fake 0 °C (real 0 stays 0).
 */

export function isFiniteNum(value) {
  return typeof value === "number" && Number.isFinite(value);
}

export function calcDewPoint(temp, rh) {
  if (!isFiniteNum(temp) || !isFiniteNum(rh) || rh <= 0) return null;
  const a = 17.27;
  const b = 237.7;
  const alpha = (a * temp) / (b + temp) + Math.log(rh / 100);
  const dewPoint = (b * alpha) / (a - alpha);
  return Number.isFinite(dewPoint) ? parseFloat(dewPoint.toFixed(1)) : null;
}

export function calcVPD(temp, rh) {
  if (!isFiniteNum(temp) || !isFiniteNum(rh)) return null;
  const Es = 0.6108 * Math.exp((17.27 * temp) / (temp + 237.3));
  const Ea = Es * (rh / 100);
  return parseFloat(Math.max(0, Es - Ea).toFixed(2));
}

export function sumValid(values) {
  const valid = (values || []).filter(isFiniteNum);
  if (!valid.length) return null;
  return valid.reduce((s, v) => s + v, 0);
}

export function meanValid(values) {
  const valid = (values || []).filter(isFiniteNum);
  if (!valid.length) return null;
  return valid.reduce((s, v) => s + v, 0) / valid.length;
}

export function minValid(values) {
  const valid = (values || []).filter(isFiniteNum);
  if (!valid.length) return null;
  return Math.min(...valid);
}

export function maxValid(values) {
  const valid = (values || []).filter(isFiniteNum);
  if (!valid.length) return null;
  return Math.max(...valid);
}

export function fmtMetric(value, decimals = 1, unit = "") {
  if (!isFiniteNum(value)) return "—";
  return `${value.toFixed(decimals)}${unit}`;
}

/**
 * Formats an ISO timestamp as local YYYY-MM-DD using the browser's timezone.
 * @param {string | null | undefined} ts
 * @returns {string}
 */
export function toLocalDay(ts) {
  if (!ts) return "";
  const d = new Date(ts);
  if (Number.isNaN(d.getTime())) return String(ts).split("T")[0];
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, "0");
  const day = String(d.getDate()).padStart(2, "0");
  return `${y}-${m}-${day}`;
}

/**
 * Returns local hour (0..23) for an ISO timestamp.
 * @param {string | null | undefined} ts
 * @returns {number | null}
 */
export function toLocalHour(ts) {
  if (!ts) return null;
  const d = new Date(ts);
  return Number.isNaN(d.getTime()) ? null : d.getHours();
}

/**
 * Formats an ISO timestamp as local "YYYY-MM-DD HH:MM".
 * @param {string | null | undefined} ts
 * @returns {string}
 */
export function toLocalStamp(ts) {
  if (!ts) return "";
  const d = new Date(ts);
  if (Number.isNaN(d.getTime())) return String(ts).replace("T", " ").slice(0, 16);
  const hh = String(d.getHours()).padStart(2, "0");
  const mm = String(d.getMinutes()).padStart(2, "0");
  return `${toLocalDay(ts)} ${hh}:${mm}`;
}

export function findLatestValidRecord(records, field = "temp_c", { nowMs = Infinity } = {}) {
  if (!Array.isArray(records)) return null;
  for (let i = records.length - 1; i >= 0; i--) {
    const rec = records[i];
    if (!rec || !isFiniteNum(rec[field])) continue;
    if (Number.isFinite(nowMs) && rec.date) {
      const ms = Date.parse(rec.date);
      if (Number.isFinite(ms) && ms > nowMs) continue;
    }
    return rec;
  }
  return null;
}

export function findLatestValidDay(records, field = "temp_c", opts = {}) {
  const latest = findLatestValidRecord(records, field, opts);
  if (!latest || typeof latest.date !== "string") return "";
  return toLocalDay(latest.date);
}

export function formatCoverageNote(validCount, totalCount) {
  if (!isFiniteNum(totalCount) || totalCount <= 0) return "";
  const safeValid = Math.max(0, Math.min(totalCount, Number(validCount) || 0));
  const missingRatio = (totalCount - safeValid) / totalCount;
  if (missingRatio <= 0.1) return "";
  return `parcial: ${safeValid} de ${totalCount} horas`;
}

export function emptyHourRecord() {
  return {
    date: null,
    temp_c: null,
    relative_humidity_percentage: null,
    soil_temperature_0_to_7cm_c: null,
    soil_moisture_0_to_7cm_m3_m3: null,
    precip_mm: null,
    solar_radiation_w_m2: null,
    wind_speed_10m_km_h: null,
    et0_fao_evapotranspiration: null,
    vapour_pressure_deficit: null,
  };
}
