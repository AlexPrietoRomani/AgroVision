/**
 * LLM provider catalog and header builder (strictly in-memory BYOK state).
 * Keys are never written to localStorage, logs, or telemetry.
 */

export const LLM_PROVIDERS = {
  groq: {
    id: "groq",
    label: "Groq",
    defaultModel: "openai/gpt-oss-120b",
    keyUrl: "https://console.groq.com/keys",
    keyPlaceholder: "gsk_...",
    privacyNotice:
      "Se envían el mensaje, el historial reciente y los datos de parcela consultados a Groq.",
  },
  google: {
    id: "google",
    label: "Google Gemini",
    defaultModel: "gemini-helium",
    keyUrl: "https://aistudio.google.com/apikey",
    keyPlaceholder: "AIza...",
    privacyNotice:
      "Google (nivel gratuito) usa el contenido para mejorar sus productos. Se envían el mensaje, el historial reciente y los datos de parcela consultados.",
  },
  openrouter: {
    id: "openrouter",
    label: "OpenRouter",
    defaultModel: "google/gemma-4-31b-it:free",
    keyUrl: "https://openrouter.ai/keys",
    keyPlaceholder: "sk-or-...",
    privacyNotice:
      "OpenRouter reenvía los mensajes a terceros y su nivel gratuito tiene 50 peticiones al día (20/min). Se envían el mensaje, el historial reciente y los datos de parcela consultados.",
  },
};

export function createEmptyLlmState() {
  return {
    provider: "groq",
    keys: { groq: "", google: "", openrouter: "" },
    models: { groq: "", google: "", openrouter: "" },
  };
}

export function getLlmProvider(providerId) {
  return LLM_PROVIDERS[providerId] || LLM_PROVIDERS.groq;
}

/**
 * Builds BYOK LLM headers for the currently selected provider only.
 * Never mixes keys across providers.
 * @param {{ provider: string, keys: Record<string, string>, models: Record<string, string> }} state
 * @returns {Record<string, string>}
 */
export function buildLlmHeaders(state) {
  const provider = getLlmProvider(state?.provider);
  const key = (state?.keys?.[provider.id] || "").trim();
  if (!key) return {};

  const headers = {
    "X-User-LLM-Provider": provider.id,
    "X-User-LLM-Key": key,
  };
  const model = (state?.models?.[provider.id] || "").trim();
  if (model) {
    headers["X-User-LLM-Model"] = model;
  }
  return headers;
}
