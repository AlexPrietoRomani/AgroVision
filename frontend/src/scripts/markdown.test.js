import { describe, it } from "node:test";
import assert from "node:assert/strict";
import { renderMarkdown } from "./markdown.js";

describe("renderMarkdown", () => {
  it("escapes raw HTML and XSS payloads before formatting", () => {
    const html = renderMarkdown(`Hola <img src=x onerror="window.__xss=1"> **fuerte**`);
    assert.ok(!html.includes("<img"));
    assert.ok(html.includes("&lt;img src=x onerror=&quot;window.__xss=1&quot;&gt;"));
    assert.ok(html.includes("<strong>fuerte</strong>"));
  });

  it("renders headings, bold, italic, and inline code", () => {
    const html = renderMarkdown("# Título\n## Sub\nTexto **neg**, *cur* y `ndvi`.");
    assert.ok(html.includes("<h1"));
    assert.ok(html.includes("Título</h1>"));
    assert.ok(html.includes("<h2"));
    assert.ok(html.includes("Sub</h2>"));
    assert.ok(html.includes("<strong>neg</strong>"));
    assert.ok(html.includes("<em>cur</em>"));
    assert.ok(html.includes("<code"));
    assert.ok(html.includes("ndvi</code>"));
  });

  it("renders fenced code blocks safely", () => {
    const html = renderMarkdown("```sql\nSELECT * FROM fields WHERE name = '<script>';\n```");
    assert.ok(html.includes("<pre"));
    assert.ok(html.includes("<code"));
    assert.ok(!html.includes("<script>"));
    assert.ok(html.includes("&lt;script&gt;"));
  });

  it("renders unordered and ordered lists", () => {
    const ul = renderMarkdown("- Uno\n- Dos");
    assert.ok(ul.includes("<ul"));
    assert.ok(ul.includes("<li>Uno</li>"));
    assert.ok(ul.includes("<li>Dos</li>"));

    const ol = renderMarkdown("1. Primero\n2. Segundo");
    assert.ok(ol.includes("<ol"));
    assert.ok(ol.includes("<li>Primero</li>"));
    assert.ok(ol.includes("<li>Segundo</li>"));
  });

  it("renders markdown tables with horizontal scroll wrapper", () => {
    const md = "| Parcela | NDVI |\n| --- | --- |\n| Lote A | 0.72 |\n| Lote B | 0.45 |";
    const html = renderMarkdown(md);
    assert.ok(html.includes("overflow-x-auto"));
    assert.ok(html.includes("<table"));
    assert.ok(html.includes('<th scope="col"'));
    assert.ok(html.includes("Lote A"));
    assert.ok(html.includes("0.72"));
  });

  it("does not render links or images", () => {
    const html = renderMarkdown(`[clic](javascript:alert(1)) ![alt](https://evil.test/x.png)`);
    assert.ok(!html.includes("<a "));
    assert.ok(!html.includes("<img"));
    assert.ok(html.includes("[clic](javascript:alert(1))"));
  });

  it("handles null, undefined, and empty input", () => {
    assert.equal(renderMarkdown(null), "");
    assert.equal(renderMarkdown(undefined), "");
    assert.equal(renderMarkdown(""), "");
  });
});
