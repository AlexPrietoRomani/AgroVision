import { describe, it } from "node:test";
import assert from "node:assert/strict";
import {
  isFiniteNum,
  calcDewPoint,
  calcVPD,
  sumValid,
  meanValid,
  minValid,
  maxValid,
  fmtMetric,
  findLatestValidRecord,
  findLatestValidDay,
  formatCoverageNote,
  emptyHourRecord,
  toLocalDay,
  toLocalHour,
  toLocalStamp,
} from "./weather.js";

describe("weather null-safe helpers", () => {
  it("distinguishes null/undefined/NaN from real 0", () => {
    assert.equal(isFiniteNum(0), true);
    assert.equal(isFiniteNum(null), false);
    assert.equal(isFiniteNum(undefined), false);
    assert.equal(isFiniteNum(Number.NaN), false);
    assert.equal(fmtMetric(0, 1, " °C"), "0.0 °C");
    assert.equal(fmtMetric(null, 1, " °C"), "—");
    assert.equal(fmtMetric(undefined, 1, " mm"), "—");
  });

  it("computes sum, mean, min, max returning null on empty/all-null series", () => {
    assert.equal(sumValid([null, undefined]), null);
    assert.equal(sumValid([0, null, 0]), 0);
    assert.equal(sumValid([1.5, null, 2.5]), 4);
    assert.equal(meanValid([]), null);
    assert.equal(meanValid([0, null]), 0);
    assert.equal(minValid([null]), null);
    assert.equal(minValid([0, 5, null]), 0);
    assert.equal(maxValid([null]), null);
    assert.equal(maxValid([-5, 0, null]), 0);
  });

  it("returns null for dew point and VPD when inputs are missing", () => {
    assert.equal(calcDewPoint(null, 60), null);
    assert.equal(calcDewPoint(20, null), null);
    assert.equal(calcDewPoint(20, 0), null);
    assert.equal(calcVPD(null, 60), null);
    assert.equal(calcVPD(20, null), null);
    assert.equal(typeof calcDewPoint(20, 60), "number");
    assert.equal(typeof calcVPD(20, 60), "number");
  });

  it("finds latest valid record and day skipping trailing nulls", () => {
    const recs = [
      { date: "2026-12-19T12:00:00", temp_c: 19.5 },
      { date: "2026-12-20T12:00:00", temp_c: 0 },
      { date: "2026-12-21T12:00:00", temp_c: null },
      { date: "2026-12-22T12:00:00", temp_c: null },
    ];
    assert.deepEqual(findLatestValidRecord(recs, "temp_c"), recs[1]);
    assert.equal(findLatestValidDay(recs, "temp_c"), "2026-12-20");
    assert.equal(findLatestValidRecord([], "temp_c"), null);
    assert.equal(findLatestValidDay([], "temp_c"), "");
  });

  it("reports partial coverage only when more than 10% of hours are missing", () => {
    assert.equal(formatCoverageNote(24, 24), "");
    assert.equal(formatCoverageNote(22, 24), "");
    assert.equal(formatCoverageNote(20, 24), "parcial: 20 de 24 horas");
    assert.equal(formatCoverageNote(0, 0), "");
  });

  it("returns all-null record for missing hours", () => {
    const empty = emptyHourRecord();
    for (const v of Object.values(empty)) {
      assert.equal(v, null);
    }
  });

  it("converts UTC Z timestamps to local day, hour, and stamp consistently", () => {
    // 2026-12-23T02:00:00Z is 2026-12-22 21:00 in America/Lima (UTC-5)
    const ts = "2026-12-23T02:00:00Z";
    const d = new Date(ts);
    const expectedDay = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
    assert.equal(toLocalDay(ts), expectedDay);
    assert.equal(toLocalHour(ts), d.getHours());
    assert.equal(toLocalStamp(ts), `${expectedDay} ${String(d.getHours()).padStart(2, "0")}:00`);
    if (process.env.TZ === "America/Lima") {
      assert.equal(toLocalDay(ts), "2026-12-22");
      assert.equal(toLocalHour(ts), 21);
      assert.equal(toLocalStamp(ts), "2026-12-22 21:00");
    }
  });

  it("ignores future records when finding latest valid observation", () => {
    const nowMs = Date.parse("2026-12-23T01:00:00Z");
    const recs = [
      { date: "2026-12-22T23:00:00Z", temp_c: 18.0 },
      { date: "2026-12-23T01:00:00Z", temp_c: 16.5 },
      { date: "2026-12-23T05:00:00Z", temp_c: 14.0 },
    ];
    assert.deepEqual(findLatestValidRecord(recs, "temp_c", { nowMs }), recs[1]);
  });
});
