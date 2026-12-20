import { t } from "../../i18n/index.ts";
// ============================================================
// SAVANNAZ CORE - LOGS - PERÍODO
// ============================================================
//
// Converte a escolha de período da interface nos parâmetros
// `start`/`end` de GET /logs. O período é aplicado no servidor,
// antes do limite de registros, para que "últimos 7 dias" não
// mostre apenas as últimas horas de um dia movimentado.
// ============================================================

export type LogPeriodPreset = "recent" | "1h" | "24h" | "7d" | "30d" | "custom";

export interface LogPeriodSelection {
  preset: LogPeriodPreset;
  // Valores de <input type="datetime-local">, no fuso do navegador.
  customStart: string;
  customEnd: string;
}

export interface ResolvedLogPeriod {
  start?: string;
  end?: string;
  error?: string;
}

const PRESET_DURATION_MS: Record<Exclude<LogPeriodPreset, "recent" | "custom">, number> = {
  "1h": 60 * 60 * 1000,
  "24h": 24 * 60 * 60 * 1000,
  "7d": 7 * 24 * 60 * 60 * 1000,
  "30d": 30 * 24 * 60 * 60 * 1000,
};

export const LOG_PERIOD_OPTIONS: Array<{ value: LogPeriodPreset; label: string }> = [
  { value: "recent", get label() { return t("Mais recentes"); } },
  { value: "1h", get label() { return t("Última hora"); } },
  { value: "24h", get label() { return t("Últimas 24 horas"); } },
  { value: "7d", get label() { return t("Últimos 7 dias"); } },
  { value: "30d", get label() { return t("Últimos 30 dias"); } },
  { value: "custom", get label() { return t("Personalizado"); } },
];

function parseLocalDateTime(value: string): Date | null {
  if (!value) return null;
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? null : date;
}

/**
 * Resolve o período no momento da consulta: presets relativos deslizam a
 * cada atualização automática; o intervalo personalizado é fixo.
 */
export function resolveLogPeriod(selection: LogPeriodSelection, now = new Date()): ResolvedLogPeriod {
  if (selection.preset === "recent") return {};

  if (selection.preset !== "custom") {
    return { start: new Date(now.getTime() - PRESET_DURATION_MS[selection.preset]).toISOString() };
  }

  const start = parseLocalDateTime(selection.customStart);
  const end = parseLocalDateTime(selection.customEnd);
  if (!start && !end) {
    return { error: t("Informe o início, o fim ou os dois.") };
  }
  if (start && end && start > end) {
    return { error: t("O início deve ser anterior ao fim.") };
  }
  return {
    start: start?.toISOString(),
    end: end?.toISOString(),
  };
}

export function isLogPeriodActive(selection: LogPeriodSelection) {
  return selection.preset !== "recent";
}
