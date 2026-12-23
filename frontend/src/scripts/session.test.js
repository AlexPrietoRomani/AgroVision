import { describe, it } from "node:test";
import assert from "node:assert/strict";
import { SESSION_STORAGE_KEY, loadOrCreateSessionId, resetSessionId } from "./session.js";

function memoryStorage() {
  const data = new Map();
  return {
    getItem: (k) => (data.has(k) ? data.get(k) : null),
    setItem: (k, v) => data.set(k, String(v)),
    removeItem: (k) => data.delete(k),
    _data: data,
  };
}

describe("session helpers", () => {
  it("persists and reuses the same session id across reloads", () => {
    const store = memoryStorage();
    let seq = 0;
    const uuid = () => `uuid-${++seq}`;
    const first = loadOrCreateSessionId(store, uuid);
    const second = loadOrCreateSessionId(store, uuid);
    assert.equal(first, "uuid-1");
    assert.equal(second, "uuid-1");
    assert.equal(store.getItem(SESSION_STORAGE_KEY), "uuid-1");
  });

  it("creates and stores a new id on resetSessionId", () => {
    const store = memoryStorage();
    let seq = 0;
    const uuid = () => `uuid-${++seq}`;
    assert.equal(loadOrCreateSessionId(store, uuid), "uuid-1");
    assert.equal(resetSessionId(store, uuid), "uuid-2");
    assert.equal(loadOrCreateSessionId(store, uuid), "uuid-2");
  });

  it("tolerates unavailable localStorage without throwing", () => {
    const broken = {
      getItem: () => { throw new Error("SecurityError"); },
      setItem: () => { throw new Error("QuotaExceededError"); },
    };
    const id = loadOrCreateSessionId(broken, () => "fallback-id");
    assert.equal(id, "fallback-id");
    assert.equal(resetSessionId(broken, () => "fallback-id-2"), "fallback-id-2");
  });
});
