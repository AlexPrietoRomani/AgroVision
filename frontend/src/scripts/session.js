/**
 * Chat session ID persistence backed by localStorage with safe fallback.
 */
export const SESSION_STORAGE_KEY = "agrovision_chat_session_id";

function defaultGenerateId() {
  if (globalThis.crypto && typeof globalThis.crypto.randomUUID === "function") {
    return globalThis.crypto.randomUUID();
  }
  return `sess-${Date.now().toString(36)}-${Math.random().toString(36).slice(2)}`;
}

function safeGet(storage, key) {
  try {
    return storage ? storage.getItem(key) : null;
  } catch {
    return null;
  }
}

function safeSet(storage, key, value) {
  try {
    if (storage) storage.setItem(key, value);
  } catch {
    // Storage may be unavailable in private browsing or restricted contexts.
  }
}

/**
 * Loads the persisted chat session ID or creates and stores a new one.
 * @param {Storage | null | undefined} storage
 * @param {() => string} [generateId]
 * @returns {string}
 */
export function loadOrCreateSessionId(storage, generateId = defaultGenerateId) {
  const existing = safeGet(storage, SESSION_STORAGE_KEY);
  if (typeof existing === "string" && existing.trim()) {
    return existing.trim();
  }
  const fresh = generateId();
  safeSet(storage, SESSION_STORAGE_KEY, fresh);
  return fresh;
}

/**
 * Replaces the stored chat session ID with a brand-new conversation ID.
 * @param {Storage | null | undefined} storage
 * @param {() => string} [generateId]
 * @returns {string}
 */
export function resetSessionId(storage, generateId = defaultGenerateId) {
  const fresh = generateId();
  safeSet(storage, SESSION_STORAGE_KEY, fresh);
  return fresh;
}
