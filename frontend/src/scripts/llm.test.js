import { describe, it } from "node:test";
import assert from "node:assert/strict";
import {
  LLM_PROVIDERS,
  createEmptyLlmState,
  getLlmProvider,
  buildLlmHeaders,
} from "./llm.js";

describe("LLM providers catalog", () => {
  it("defines groq, google, and openrouter with exact defaults, suggestions, and key URLs", () => {
    assert.equal(LLM_PROVIDERS.groq.defaultModel, "openai/gpt-oss-120b");
    assert.equal(LLM_PROVIDERS.groq.keyUrl, "https://console.groq.com/keys");
    assert.deepEqual(
      LLM_PROVIDERS.groq.suggestedModels.map((m) => m.value),
      ["openai/gpt-oss-120b"],
    );

    assert.equal(LLM_PROVIDERS.google.defaultModel, "gemini-3.5-flash-lite");
    assert.equal(LLM_PROVIDERS.google.keyUrl, "https://aistudio.google.com/apikey");
    assert.deepEqual(
      LLM_PROVIDERS.google.suggestedModels.map((m) => m.value),
      ["gemini-3.5-flash-lite", "gemini-helium", "gemini-3.8-flash"],
    );
    const helium = LLM_PROVIDERS.google.suggestedModels.find((m) => m.value === "gemini-helium");
    assert.ok(helium.label.toLowerCase().includes("lento"));
    assert.ok(LLM_PROVIDERS.google.privacyNotice.toLowerCase().includes("mejorar sus productos"));
    assert.ok(!/\d+/.test(LLM_PROVIDERS.google.privacyNotice));

    assert.equal(LLM_PROVIDERS.openrouter.defaultModel, "nvidia/nemotron-3.5-lightning:free");
    assert.equal(LLM_PROVIDERS.openrouter.keyUrl, "https://openrouter.ai/keys");
    assert.deepEqual(
      LLM_PROVIDERS.openrouter.suggestedModels.map((m) => m.value),
      [
        "nvidia/nemotron-3.5-lightning:free",
        "nvidia/nemotron-3-ultra-550b-a55b:free",
        "openrouter/free",
      ],
    );
    assert.ok(LLM_PROVIDERS.openrouter.privacyNotice.includes("50"));
    assert.ok(LLM_PROVIDERS.openrouter.privacyNotice.toLowerCase().includes("terceros"));
  });

  it("mentions sent data in every provider privacy notice", () => {
    for (const p of Object.values(LLM_PROVIDERS)) {
      assert.ok(p.privacyNotice.toLowerCase().includes("mensaje"));
      assert.ok(p.privacyNotice.toLowerCase().includes("historial"));
      assert.ok(p.privacyNotice.toLowerCase().includes("parcela"));
    }
  });

  it("falls back to groq for unknown provider", () => {
    assert.equal(getLlmProvider("unknown").id, "groq");
  });
});

describe("buildLlmHeaders", () => {
  it("returns empty object when selected provider has no key", () => {
    const state = createEmptyLlmState();
    state.keys.groq = "gsk_123";
    state.provider = "google";
    assert.deepEqual(buildLlmHeaders(state), {});
  });

  it("sends only the active provider key and never mixes keys across providers", () => {
    const state = createEmptyLlmState();
    state.keys.groq = "gsk_groq_secret";
    state.keys.google = "AIza_google_secret";
    state.models.google = "gemini-2.5-flash";
    state.provider = "google";

    const headers = buildLlmHeaders(state);
    assert.deepEqual(headers, {
      "X-User-LLM-Provider": "google",
      "X-User-LLM-Key": "AIza_google_secret",
      "X-User-LLM-Model": "gemini-2.5-flash",
    });
    assert.equal(headers["X-User-Groq-Key"], undefined);
  });

  it("omits X-User-LLM-Model when optional model is empty or whitespace", () => {
    const state = createEmptyLlmState();
    state.provider = "openrouter";
    state.keys.openrouter = "sk-or-test";
    state.models.openrouter = "   ";

    assert.deepEqual(buildLlmHeaders(state), {
      "X-User-LLM-Provider": "openrouter",
      "X-User-LLM-Key": "sk-or-test",
    });
  });
});
