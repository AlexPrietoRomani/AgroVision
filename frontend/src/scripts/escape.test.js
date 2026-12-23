import { describe, it } from "node:test";
import assert from "node:assert/strict";
import { esc } from "./escape.js";

describe("esc", () => {
  it("escapes HTML special characters", () => {
    assert.equal(
      esc(`<img src=x onerror="window.__xss=1">`),
      "&lt;img src=x onerror=&quot;window.__xss=1&quot;&gt;",
    );
    assert.equal(esc("a & b"), "a &amp; b");
    assert.equal(esc("it's"), "it&#39;s");
    assert.equal(esc(`"'<>&`), "&quot;&#39;&lt;&gt;&amp;");
  });

  it("handles null, undefined, and primitive values", () => {
    assert.equal(esc(null), "");
    assert.equal(esc(undefined), "");
    assert.equal(esc(0), "0");
    assert.equal(esc(42.5), "42.5");
    assert.equal(esc(false), "false");
    assert.equal(esc(""), "");
  });

  it("leaves safe text untouched", () => {
    assert.equal(esc("Parcela Norte #3 — Arándanos"), "Parcela Norte #3 — Arándanos");
  });
});
