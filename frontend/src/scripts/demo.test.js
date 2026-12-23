import { describe, it } from "node:test";
import assert from "node:assert/strict";
import { createDemoDataset, createDemoResponder } from "./demo.js";

describe("createDemoDataset", () => {
  it("builds 3 deterministic parcels, 5 indices, weather, drop alert, and frost alert relative to today", () => {
    const d1 = createDemoDataset("2026-12-22");
    const d2 = createDemoDataset("2026-12-22");
    assert.deepEqual(d1.fields, d2.fields);
    assert.equal(d1.fields.length, 3);
    assert.deepEqual(Object.keys(d1.indices["demo-field-1"]), ["ndvi", "evi", "savi", "ndwi", "ndre"]);
    assert.ok(d1.weatherRaw["demo-field-1"].length >= 30);
    assert.ok(d1.weatherSummary["demo-field-1"].length >= 30);
    assert.ok(d1.alerts.alerts.some((a) => a.type === "caida_indice"));
    assert.ok(d1.alerts.alerts.some((a) => a.type === "helada"));
    assert.ok(d1.alerts.not_evaluated.length >= 1);
  });
});

describe("createDemoResponder", () => {
  it("returns demo parcels, alerts, and chat artifacts without network", async () => {
    const responder = createDemoResponder("2026-12-22");
    const fieldsRes = await responder("/fields");
    assert.equal(fieldsRes.ok, true);
    const fields = await fieldsRes.json();
    assert.equal(fields.length, 3);

    const chatRes = await responder("/chat", {
      method: "POST",
      body: JSON.stringify({ message: "Muéstrame la gráfica de NDVI de los últimos 6 meses", field_id: "demo-field-1" }),
    });
    const chat = await chatRes.json();
    assert.ok(chat.reply.includes("Respuesta de ejemplo, sin IA"));
    assert.ok(chat.artifacts.length >= 1);
    assert.ok(chat.artifacts[0].title.startsWith("DEMO"));

    const otherChat = await responder("/chat", {
      method: "POST",
      body: JSON.stringify({ message: "Pregunta libre cualquiera" }),
    });
    const other = await otherChat.json();
    assert.ok(other.reply.toLowerCase().includes("credenciales"));
  });

  it("blocks writes and unknown endpoints with 'No disponible en la demo'", async () => {
    const responder = createDemoResponder("2026-12-22");
    const writeRes = await responder("/fields", { method: "POST", body: "{}" });
    assert.equal(writeRes.ok, false);
    assert.equal((await writeRes.json()).detail, "No disponible en la demo");

    const unknownRes = await responder("/does/not/exist");
    assert.equal(unknownRes.ok, false);
    assert.equal((await unknownRes.json()).detail, "No disponible en la demo");
  });

  it("matches POST /weather contract for raw and summary modes", async () => {
    const responder = createDemoResponder("2026-12-22");
    const rawRes = await responder("/weather", {
      method: "POST",
      body: JSON.stringify({ field_id: "demo-field-1", raw: true }),
    });
    const rawJson = await rawRes.json();
    assert.ok(Array.isArray(rawJson.series) && rawJson.series.length > 0);
    const pt = rawJson.series[0];
    for (const key of [
      "timestamp",
      "temperature_2m",
      "relative_humidity_2m",
      "precipitation",
      "shortwave_radiation",
      "wind_speed_10m",
      "et0_fao_evapotranspiration",
    ]) {
      assert.ok(key in pt, `Missing raw weather key: ${key}`);
    }

    const sumRes = await responder("/weather", {
      method: "POST",
      body: JSON.stringify({ field_id: "demo-field-1" }),
    });
    const sumJson = await sumRes.json();
    assert.ok(Array.isArray(sumJson.series) && sumJson.series.length > 0);
    assert.ok("date" in sumJson.series[0]);
    assert.ok("temp_mean_c" in sumJson.series[0]);
    assert.ok("precip_mm" in sumJson.series[0]);
  });

  it("computes alerts dynamically respecting thresholds and real missing data", async () => {
    const responder = createDemoResponder("2026-12-22");
    const defaultAlerts = await (await responder("/alerts?drop_pct=15&frost_c=2")).json();
    assert.ok(defaultAlerts.alerts.some((a) => a.type === "caida_indice" && a.field_id === "demo-field-1"));
    assert.ok(defaultAlerts.alerts.some((a) => a.type === "helada" && a.field_id === "demo-field-2"));
    assert.ok(defaultAlerts.not_evaluated.some((n) => n.field_id === "demo-field-3"));

    // Raising drop_pct above 50 and lowering frost_c to -5 removes both alerts!
    const strictAlerts = await (await responder("/alerts?drop_pct=60&frost_c=-5")).json();
    assert.equal(strictAlerts.alerts.length, 0);
    assert.ok(strictAlerts.not_evaluated.some((n) => n.field_id === "demo-field-3"));
  });

  it("returns a table when a question asks for a table mentioning NDVI", async () => {
    const responder = createDemoResponder("2026-12-22");
    const res = await responder("/chat", {
      method: "POST",
      body: JSON.stringify({ message: "Haz una tabla del NDVI de mis parcelas" }),
    });
    const data = await res.json();
    assert.equal(data.artifacts[0].type, "table");
  });
});
