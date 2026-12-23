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

export function findLatestValidRecord(records, field = "temp_c") {
  if (!Array.isArray(records)) return null;
  for (let i = records.length - 1; i >= 0; i--) {
    if (records[i] && isFiniteNum(records[i][field])) {
      return records[i];
    }
  }
  return null;
}

export function findLatestValidDay(records, field = "temp_c") {
  const latest = findLatestValidRecord(records, field);
  if (!latest || typeof latest.date !== "string") return "";
  return latest.date.split("T")[0];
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
