import { readBrowserCompatibleConfig } from "./legacyCompatibility";

const DEFAULT_DEVELOPMENT_API_PORT = "9000";
const DEFAULT_API_TIMEOUT_MS = 60_000;
const MIN_API_TIMEOUT_MS = 5_000;
const MAX_API_TIMEOUT_MS = 300_000;

const configured = readBrowserCompatibleConfig(window, import.meta.env);

function normalizeHttpUrl(value: string): string | undefined {
  try {
    const url = new URL(value, window.location.origin);
    if (url.protocol !== "http:" && url.protocol !== "https:") return undefined;
    return url.toString().replace(/\/$/, "");
  } catch {
    return undefined;
  }
}

function resolveApiBaseUrl(): string {
  const configuredUrl = configured.apiBaseUrl?.trim();
  const normalized = configuredUrl ? normalizeHttpUrl(configuredUrl) : undefined;
  if (normalized) return normalized;

  if (import.meta.env.DEV) {
    return `${window.location.protocol}//${window.location.hostname}:${DEFAULT_DEVELOPMENT_API_PORT}`;
  }

  return normalizeHttpUrl("/api") as string;
}

function resolveApiTimeout(): number {
  const timeout = Number(configured.apiTimeoutMs);
  if (!Number.isFinite(timeout) || timeout <= 0) return DEFAULT_API_TIMEOUT_MS;
  return Math.min(MAX_API_TIMEOUT_MS, Math.max(MIN_API_TIMEOUT_MS, timeout));
}

export const runtimeConfig = Object.freeze({
  apiBaseUrl: resolveApiBaseUrl(),
  apiTimeoutMs: resolveApiTimeout(),
});

export function getWebSocketBaseUrl(): string {
  return runtimeConfig.apiBaseUrl.replace(/^http/, "ws");
}
