export type ThemePreference = "light" | "dark" | "system";

export interface StorageAdapter {
  getItem(key: string): string | null;
  setItem(key: string, value: string): void;
  removeItem(key: string): void;
}

export interface FrontendConfigInput {
  apiBaseUrl?: string;
  apiTimeoutMs?: number | string;
}

declare global {
  interface Window {
    __SAVANNAZ_RUNTIME_CONFIG__?: FrontendConfigInput;
    __DUET_RUNTIME_CONFIG__?: FrontendConfigInput;
  }
}

interface CompatibleConfigSources {
  canonicalRuntime?: FrontendConfigInput;
  canonicalBuild?: FrontendConfigInput;
  legacyRuntime?: FrontendConfigInput;
  legacyBuild?: FrontendConfigInput;
}

const THEME_KEY = "savannaz-theme";
const LEGACY_THEME_KEY = "duet-theme";

function isThemePreference(value: string | null): value is ThemePreference {
  return value === "light" || value === "dark" || value === "system";
}

export function migrateThemePreference(storage: StorageAdapter): ThemePreference {
  const current = storage.getItem(THEME_KEY);
  if (isThemePreference(current)) return current;

  const legacy = storage.getItem(LEGACY_THEME_KEY);
  if (isThemePreference(legacy)) {
    storage.setItem(THEME_KEY, legacy);
    storage.removeItem(LEGACY_THEME_KEY);
    return legacy;
  }

  return "system";
}

function firstDefined<T>(...values: Array<T | undefined>): T | undefined {
  return values.find((value) => value !== undefined);
}

export function readCompatibleFrontendConfig(sources: CompatibleConfigSources): FrontendConfigInput {
  return {
    apiBaseUrl: firstDefined(
      sources.canonicalRuntime?.apiBaseUrl,
      sources.canonicalBuild?.apiBaseUrl,
      sources.legacyRuntime?.apiBaseUrl,
      sources.legacyBuild?.apiBaseUrl,
    ),
    apiTimeoutMs: firstDefined(
      sources.canonicalRuntime?.apiTimeoutMs,
      sources.canonicalBuild?.apiTimeoutMs,
      sources.legacyRuntime?.apiTimeoutMs,
      sources.legacyBuild?.apiTimeoutMs,
    ),
  };
}

export function readBrowserCompatibleConfig(
  runtimeWindow: Window,
  buildEnvironment: ImportMetaEnv,
): FrontendConfigInput {
  return readCompatibleFrontendConfig({
    canonicalRuntime: runtimeWindow.__SAVANNAZ_RUNTIME_CONFIG__,
    canonicalBuild: {
      apiBaseUrl: buildEnvironment.VITE_SAVANNAZ_API_URL,
      apiTimeoutMs: buildEnvironment.VITE_SAVANNAZ_API_TIMEOUT_MS,
    },
    legacyRuntime: runtimeWindow.__DUET_RUNTIME_CONFIG__,
    legacyBuild: {
      apiBaseUrl: buildEnvironment.VITE_DUET_API_URL,
      apiTimeoutMs: buildEnvironment.VITE_DUET_API_TIMEOUT_MS,
    },
  });
}
