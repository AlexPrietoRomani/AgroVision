import { describe, it } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";
import { normalizeApiBase, buildApiUrl, describeNetworkError, BACKEND_RETRY_DELAYS_MS } from "./api.js";

const __dirname = dirname(fileURLToPath(import.meta.url));

describe("normalizeApiBase", () => {
  it("returns empty string for empty or undefined input", () => {
    assert.equal(normalizeApiBase(""), "");
    assert.equal(normalizeApiBase("   "), "");
    assert.equal(normalizeApiBase(undefined), "");
    assert.equal(normalizeApiBase(null), "");
  });

  it("strips trailing slashes and trailing /api", () => {
    assert.equal(
      normalizeApiBase("https://alexp97-agrovision.hf.space/"),
      "https://alexp97-agrovision.hf.space",
    );
    assert.equal(
      normalizeApiBase("https://alexp97-agrovision.hf.space/api/"),
      "https://alexp97-agrovision.hf.space",
    );
    assert.equal(
      normalizeApiBase("https://alexp97-agrovision.hf.space///"),
      "https://alexp97-agrovision.hf.space",
    );
  });

  it("allows http only for localhost and loopback addresses", () => {
    assert.equal(normalizeApiBase("http://localhost:8000/"), "http://localhost:8000");
    assert.equal(normalizeApiBase("http://127.0.0.1:8000"), "http://127.0.0.1:8000");
    assert.equal(normalizeApiBase("http://[::1]:8000"), "http://[::1]:8000");
  });

  it("rejects non-HTTPS remote URLs and invalid URLs", () => {
    assert.throws(() => normalizeApiBase("http://alexp97-agrovision.hf.space"), /https/i);
    assert.throws(() => normalizeApiBase("ftp://example.com"), /https/i);
    assert.throws(() => normalizeApiBase("not-a-url"), /inválida|invalid/i);
  });
});

describe("buildApiUrl", () => {
  it("preserves relative ./api path when base is empty", () => {
    assert.equal(buildApiUrl("/status", ""), "./api/status");
    assert.equal(buildApiUrl("fields", ""), "./api/fields");
  });

  it("builds full cross-origin URL when base is set", () => {
    assert.equal(
      buildApiUrl("/chat", "https://alexp97-agrovision.hf.space/"),
      "https://alexp97-agrovision.hf.space/api/chat",
    );
    assert.equal(
      buildApiUrl("credentials/status", "http://127.0.0.1:8000/api/"),
      "http://127.0.0.1:8000/api/credentials/status",
    );
  });
});

describe("describeNetworkError", () => {
  it("mentions backend and sleeping Space", () => {
    const msg = describeNetworkError(new TypeError("Failed to fetch"), "https://alexp97-agrovision.hf.space");
    assert.ok(msg.includes("https://alexp97-agrovision.hf.space"));
    assert.ok(msg.toLowerCase().includes("space"));
    assert.ok(msg.toLowerCase().includes("cors"));
  });
});

describe("BACKEND_RETRY_DELAYS_MS", () => {
  it("retries up to ~2 minutes with increasing delays capped at 10 s", () => {
    const totalMs = BACKEND_RETRY_DELAYS_MS.reduce((a, b) => a + b, 0);
    assert.ok(totalMs >= 110000 && totalMs <= 140000, `totalMs=${totalMs}`);
    assert.ok(Math.max(...BACKEND_RETRY_DELAYS_MS) <= 10000);
    assert.ok(BACKEND_RETRY_DELAYS_MS[0] < BACKEND_RETRY_DELAYS_MS[BACKEND_RETRY_DELAYS_MS.length - 1]);
  });
});

describe("app.js API URL guard", () => {
  it("contains no hardcoded fetch(\"./api...\") calls", () => {
    const src = readFileSync(join(__dirname, "app.js"), "utf-8");
    const matches = src.match(/fetch\(\s*["'`]\.\/api/g) || [];
    assert.equal(matches.length, 0, `Hardcoded fetch("./api") found: ${matches.join(", ")}`);
  });
});
