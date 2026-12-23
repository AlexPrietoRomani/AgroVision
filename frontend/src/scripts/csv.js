/**
 * RFC 4180 CSV serializer with formula-injection protection for text cells.
 * Negative numbers are left intact; text cells starting with = + - @ get a leading apostrophe.
 */

const FORMULA_PREFIX = /^[=+\-@]/;

/**
 * Formats a single value as a safe CSV cell.
 * @param {unknown} value
 * @returns {string}
 */
export function csvCell(value) {
  if (value === null || value === undefined) return "";
  if (typeof value === "number") {
    return Number.isFinite(value) ? String(value) : "";
  }
  if (typeof value === "boolean") {
    return value ? "true" : "false";
  }

  let text = String(value);
  if (FORMULA_PREFIX.test(text)) {
    text = `'${text}`;
  }

  if (/[",\r\n]/.test(text)) {
    return `"${text.replace(/"/g, '""')}"`;
  }
  return text;
}

/**
 * Builds an RFC 4180 CSV string with CRLF line endings.
 * @param {Array<unknown>} columns
 * @param {Array<Array<unknown>>} rows
 * @returns {string}
 */
export function buildCsv(columns, rows) {
  const header = columns.map(csvCell).join(",");
  const body = rows.map((row) => columns.map((_, i) => csvCell(row?.[i])).join(","));
  return [header, ...body].join("\r\n");
}

/**
 * Serializes a normalized chart artifact to CSV.
 * @param {{ x: string[], series: Array<{ label: string, unit?: string, data: Array<number|null> }> }} artifact
 * @returns {string}
 */
export function chartToCsv(artifact) {
  const columns = [
    "Fecha",
    ...artifact.series.map((s) => (s.unit ? `${s.label} (${s.unit})` : s.label)),
  ];
  const rows = artifact.x.map((date, idx) => [date, ...artifact.series.map((s) => s.data[idx] ?? null)]);
  return buildCsv(columns, rows);
}

/**
 * Serializes a normalized table artifact to CSV.
 * @param {{ columns: string[], rows: Array<Array<string|number|null>> }} artifact
 * @returns {string}
 */
export function tableToCsv(artifact) {
  return buildCsv(artifact.columns, artifact.rows);
}
