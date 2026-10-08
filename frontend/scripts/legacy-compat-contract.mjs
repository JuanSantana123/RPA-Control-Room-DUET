import assert from "node:assert/strict";
import {
  migrateThemePreference,
  readCompatibleFrontendConfig,
} from "../src/config/legacyCompatibility.ts";

function createStorage(values = {}) {
  const state = new Map(Object.entries(values));
  return {
    getItem: (key) => state.get(key) ?? null,
    setItem: (key, value) => state.set(key, value),
    removeItem: (key) => state.delete(key),
    snapshot: () => Object.fromEntries(state),
  };
}

const canonicalStorage = createStorage({
  "savannaz-theme": "light",
  "duet-theme": "dark",
});
assert.equal(migrateThemePreference(canonicalStorage), "light");

const legacyStorage = createStorage({ "duet-theme": "dark" });
assert.equal(migrateThemePreference(legacyStorage), "dark");
assert.deepEqual(legacyStorage.snapshot(), { "savannaz-theme": "dark" });

const config = readCompatibleFrontendConfig({
  canonicalRuntime: { apiBaseUrl: "https://savannaz.example/api" },
  legacyRuntime: { apiBaseUrl: "https://legacy.example/api", apiTimeoutMs: 10000 },
  canonicalBuild: { apiTimeoutMs: "20000" },
  legacyBuild: { apiBaseUrl: "https://build-legacy.example/api" },
});
assert.equal(config.apiBaseUrl, "https://savannaz.example/api");
assert.equal(config.apiTimeoutMs, "20000");

console.log("legacy compatibility contract: 5/5");
