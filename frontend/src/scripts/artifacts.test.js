import { describe, it } from "node:test";
import assert from "node:assert/strict";
import {
  MAX_ARTIFACTS,
  MAX_POINTS,
  MAX_ROWS,
  MAX_SERIES,
  normalizeArtifact,
  groupSeriesByUnit,
  safeFilename,
  isIsoDateArray,
  parseIsoDateMs,
  formatDateTick,
  computeBarThickness,
  computeLinearDateBounds,
} from "./artifacts.js";

describe("normalizeArtifact", () => {
  it("normalizes a valid chart preserving nulls and applying caps", () => {
    const x = Array.from({ length: MAX_POINTS + 10 }, (_, i) => `2026-01-${String((i % 28) + 1).padStart(2, "0")}`);
    const series = Array.from({ length: MAX_SERIES + 2 }, (_, s) => ({
      label: `S${s}`,
      unit: s === 0 ? "°C" : "",
      kind: s % 2 === 0 ? "line" : "bar",
      data: x.map((_, i) => (i === 1 ? null : i === 2 ? Number.NaN : i * 0.1)),
    }));
    const res = normalizeArtifact({ type: "chart", title: "NDVI", kind: "line", x, series });
    assert.equal(res.ok, true);
    assert.equal(res.artifact.x.length, MAX_POINTS);
    assert.equal(res.artifact.series.length, MAX_SERIES);
    assert.equal(res.artifact.series[0].data.length, MAX_POINTS);
    assert.equal(res.artifact.series[0].data[1], null);
    assert.equal(res.artifact.series[0].data[2], null);
  });

  it("rejects chart with mismatched series length", () => {
    const res = normalizeArtifact({
      type: "chart",
      title: "Bad",
      kind: "line",
      x: ["2026-01-01", "2026-01-02"],
      series: [{ label: "NDVI", unit: "", kind: "line", data: [0.5] }],
    });
    assert.equal(res.ok, false);
  });

  it("normalizes a table and applies row cap", () => {
    const rows = Array.from({ length: MAX_ROWS + 5 }, (_, i) => [`Lote ${i}`]);
    const res = normalizeArtifact({
      type: "table",
      title: "Comparación",
      columns: ["Parcela", "NDVI"],
      rows,
    });
    assert.equal(res.ok, true);
    assert.equal(res.artifact.rows.length, MAX_ROWS);
    assert.deepEqual(res.artifact.rows[0], ["Lote 0", null]);
  });

  it("normalizes a map artifact", () => {
    const res = normalizeArtifact({
      type: "map",
      title: "Ubicación",
      field_ids: ["11111111-1111-1111-1111-111111111111"],
    });
    assert.equal(res.ok, true);
    assert.equal(res.artifact.field_ids.length, 1);
  });

  it("rejects unknown and malformed artifacts without throwing", () => {
    assert.equal(normalizeArtifact(null).ok, false);
    assert.equal(normalizeArtifact("str").ok, false);
    assert.equal(normalizeArtifact({ type: "video", url: "x" }).ok, false);
    assert.equal(normalizeArtifact({ type: "table", columns: [], rows: [] }).ok, false);
    assert.equal(normalizeArtifact({ type: "map", field_ids: [] }).ok, false);
    assert.equal(MAX_ARTIFACTS, 5);
  });
});

describe("groupSeriesByUnit", () => {
  it("keeps up to two distinct units in a single panel", () => {
    const groups = groupSeriesByUnit([
      { label: "NDVI", unit: "", data: [0.5] },
      { label: "Temp", unit: "°C", data: [20] },
    ]);
    assert.equal(groups.length, 1);
    assert.deepEqual(groups[0].units, ["", "°C"]);
  });

  it("splits into stacked panels when there are more than two distinct units", () => {
    const groups = groupSeriesByUnit([
      { label: "NDVI", unit: "", data: [0.5] },
      { label: "Temp", unit: "°C", data: [20] },
      { label: "Lluvia", unit: "mm", data: [5] },
    ]);
    assert.equal(groups.length, 3);
    assert.equal(groups[0].series.length, 1);
    assert.equal(groups[1].series.length, 1);
    assert.equal(groups[2].series.length, 1);
  });
});

describe("safeFilename", () => {
  it("sanitizes special characters", () => {
    assert.equal(safeFilename('NDVI: Lote "A" / 2026', "csv"), "ndvi-lote-a-2026.csv");
    assert.equal(safeFilename("", "png"), "artefacto.png");
  });
});

describe("ISO date helpers", () => {
  it("detects ISO date arrays and rejects non-ISO labels", () => {
    assert.equal(isIsoDateArray(["2026-01-01", "2026-02-15", "2026-03-01"]), true);
    assert.equal(isIsoDateArray(["Lote A", "Lote B"]), false);
    assert.equal(isIsoDateArray([]), false);
    assert.equal(isIsoDateArray(["2026-01-01", "Enero"]), false);
  });

  it("parses and formats UTC ISO dates without timezone shift", () => {
    const ms = parseIsoDateMs("2026-03-15");
    assert.equal(formatDateTick(ms), "2026-03-15");
    const ms1 = parseIsoDateMs("2026-01-01");
    const ms2 = parseIsoDateMs("2026-01-02");
    const ms3 = parseIsoDateMs("2026-02-02");
    assert.equal(ms2 - ms1, 86400000);
    assert.equal(ms3 - ms2, 31 * 86400000);
  });

  it("computes bar thickness clamped between 4 and 18 px", () => {
    assert.equal(computeBarThickness(260, 13), 12);
    assert.equal(computeBarThickness(200, 100), 4);
    assert.equal(computeBarThickness(800, 3), 18);
  });

  it("computes shared linear date bounds with margin so markers never clip", () => {
    const xMs = [parseIsoDateMs("2025-12-01"), parseIsoDateMs("2026-12-22")];
    const bounds = computeLinearDateBounds(xMs, true);
    assert.ok(bounds.min < xMs[0]);
    assert.ok(bounds.max > xMs[1]);
    assert.ok(xMs[0] - bounds.min >= 5 * 86400000);
    assert.ok(bounds.max - xMs[1] >= 5 * 86400000);
  });
});
