/**
 * Single source of truth for API URLs.
 * Empty PUBLIC_API_URL keeps same-origin relative "./api" behavior unchanged.
 */

const LOCAL_HOSTS = new Set(["localhost", "127.0.0.1", "[::1]"]);

/**
 * Validates and normalizes the backend origin URL (no trailing slash, no trailing /api).
 * Rejects non-HTTPS remote origins because BYOK keys and DATABASE_URL travel over it.
 * @param {unknown} raw
 * @returns {string}
 */
export function normalizeApiBase(raw) {
  if (raw === null || raw === undefined) return "";
  const trimmed = String(raw).trim();
  if (!trimmed) return "";

  let parsed;
  try {
    parsed = new URL(trimmed);
  } catch {
    throw new Error(`PUBLIC_API_URL inválida: "${trimmed}".`);
  }

  const isLocalHttp = parsed.protocol === "http:" && LOCAL_HOSTS.has(parsed.hostname);
  if (parsed.protocol !== "https:" && !isLocalHttp) {
    throw new Error(
      `PUBLIC_API_URL debe usar https (salvo localhost): "${trimmed}". Las llaves y DATABASE_URL viajan por esa conexión.`,
    );
  }

  const cleanPath = parsed.pathname.replace(/\/+$/, "").replace(/\/api$/i, "");
  return `${parsed.origin}${cleanPath}`;
}

/**
 * Joins a relative API path with the configured backend origin.
 * @param {string} path
 * @param {string} [base]
 * @returns {string}
 */
export function buildApiUrl(path, base = "") {
  const normalizedBase = normalizeApiBase(base);
  const normalizedPath = path.startsWith("/") ? path : `/${path}`;
  if (!normalizedBase) {
    return `./api${normalizedPath}`;
  }
  return `${normalizedBase}/api${normalizedPath}`;
}

/**
 * Reads PUBLIC_API_URL from Astro/Vite env safely (works in browser and Node tests).
 * @returns {string}
 */
export function getConfiguredApiBase() {
  try {
    return normalizeApiBase(import.meta.env?.PUBLIC_API_URL ?? "");
  } catch {
    return "";
  }
}

/**
 * Builds the final URL for an AgroVisión API endpoint.
 * @param {string} path
 * @returns {string}
 */
export function apiUrl(path) {
  return buildApiUrl(path, getConfiguredApiBase());
}

export const BACKEND_RETRY_DELAYS_MS = [
  2000, 4000, 6000, 8000, 10000, 10000, 10000, 10000, 10000, 10000, 10000, 10000, 10000,
];

/**
 * Returns a user-facing error message for network or CORS failures.
 * @param {unknown} _err
 * @param {string} [base]
 * @returns {string}
 */
export function describeNetworkError(_err, base = getConfiguredApiBase()) {
  const target = base || "el servidor";
  return `No se pudo conectar con el backend (${target}). Verifica tu red o CORS; si es un Space dormido, puede tardar unos segundos en despertar.`;
}
