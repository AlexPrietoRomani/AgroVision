import { describe, it } from "node:test";
import assert from "node:assert/strict";
import { csvCell, buildCsv, chartToCsv, tableToCsv } from "./csv.js";

describe("csvCell", () => {
  it("keeps negative and positive numbers intact without apostrophe", () => {
    assert.equal(csvCell(-12.5), "-12.5");
    assert.equal(csvCell(0), "0");
    assert.equal(csvCell(42), "42");
  });

  it("prefixes formula-like text cells with an apostrophe", () => {
    assert.equal(csvCell("=SUM(A1:A2)"), "'=SUM(A1:A2)");
    assert.equal(csvCell("+1+2"), "'+1+2");
    assert.equal(csvCell("-cmd"), "'-cmd");
    assert.equal(csvCell("@evil"), "'@evil");
  });

  it("quotes commas, quotes, and newlines per RFC 4180", () => {
    assert.equal(csvCell('Lote, "A"'), '"Lote, ""A"""');
    assert.equal(csvCell("linea1\nlinea2"), '"linea1\nlinea2"');
    assert.equal(csvCell("=1,2"), '"\'=1,2"');
  });

  it("handles null and undefined as empty string", () => {
    assert.equal(csvCell(null), "");
    assert.equal(csvCell(undefined), "");
  });
});

describe("buildCsv / helpers", () => {
  it("serializes tables cleanly", () => {
    const csv = tableToCsv({
      columns: ["Parcela", "Temp"],
      rows: [
        ["=Hack", -2.3],
        ["Norte, 1", null],
      ],
    });
    assert.equal(csv, 'Parcela,Temp\r\n\'=Hack,-2.3\r\n"Norte, 1",');
  });

  it("serializes charts with series units in headers", () => {
    const csv = chartToCsv({
      x: ["2026-01-01", "2026-01-02"],
      series: [
        { label: "NDVI", unit: "", data: [0.71, null] },
        { label: "Temp", unit: "°C", data: [21.5, -1.2] },
      ],
    });
    assert.equal(
      csv,
      "Fecha,NDVI,Temp (°C)\r\n2026-01-01,0.71,21.5\r\n2026-01-02,,-1.2",
    );
  });

  it("builds CSV from raw columns and rows", () => {
    assert.equal(buildCsv(["A", "B"], [[1, 2]]), "A,B\r\n1,2");
  });
});
