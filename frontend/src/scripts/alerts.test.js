import { describe, it } from "node:test";
import assert from "node:assert/strict";
import {
  DEFAULT_THRESHOLDS,
  clampThresholds,
  loadThresholds,
  saveThresholds,
  classifyAlertsState,
} from "./alerts.js";

function memoryStorage() {
  const data = new Map();
  return {
    getItem: (k) => (data.has(k) ? data.get(k) : null),
    setItem: (k, v) => data.set(k, String(v)),
  };
}

describe("alert thresholds", () => {
  it("clamps drop_pct to 5..80 and frost_c to -10..10", () => {
    assert.deepEqual(clampThresholds({ drop_pct: 1, frost_c: -20 }), { drop_pct: 5, frost_c: -10 });
    assert.deepEqual(clampThresholds({ drop_pct: 120, frost_c: 25 }), { drop_pct: 80, frost_c: 10 });
    assert.deepEqual(clampThresholds({ drop_pct: "bad", frost_c: null }), DEFAULT_THRESHOLDS);
  });

  it("persists thresholds in storage and tolerates broken storage", () => {
    const store = memoryStorage();
    saveThresholds(store, { drop_pct: 22, frost_c: 1.5 });
    assert.deepEqual(loadThresholds(store), { drop_pct: 22, frost_c: 1.5 });

    const broken = {
      getItem: () => { throw new Error("blocked"); },
      setItem: () => { throw new Error("blocked"); },
    };
    assert.deepEqual(loadThresholds(broken), DEFAULT_THRESHOLDS);
    saveThresholds(broken, { drop_pct: 30, frost_c: 0 });
  });
});

describe("classifyAlertsState", () => {
  it("distinguishes error, has_alerts, pending_only, and clean", () => {
    assert.equal(classifyAlertsState({ alerts: [], not_evaluated: [], error: "red" }), "error");
    assert.equal(
      classifyAlertsState({ alerts: [{ type: "helada" }], not_evaluated: [], error: null }),
      "has_alerts",
    );
    assert.equal(
      classifyAlertsState({ alerts: [], not_evaluated: [{ reason: "sin datos" }], error: null }),
      "pending_only",
    );
    assert.equal(classifyAlertsState({ alerts: [], not_evaluated: [], error: null }), "clean");
  });
});
