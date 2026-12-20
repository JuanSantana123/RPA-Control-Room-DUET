// ============================================================
// SAVANNAZ CORE - VARIÁVEIS GLOBAIS - FORMATAÇÃO
// ============================================================

import { parseApiDateTime } from "../../utils/dateTime";
import type { GlobalVariableUsage } from "../../types/variables";
import { intlLocale } from "../../i18n/index.ts";

export function formatVariableDate(value: string | null): string {
    const date = parseApiDateTime(value);
    if (!date || Number.isNaN(date.getTime())) return "—";
    return date.toLocaleString(intlLocale(), { dateStyle: "short", timeStyle: "short" });
}

/** "Robô Financeiro (v1, v3)" — versões publicadas que declaram a variável. */
export function formatUsage(usage: GlobalVariableUsage): string {
    const versions = usage.versions.map((version) => `v${version}`).join(", ");
    return versions ? `${usage.robot_name} (${versions})` : usage.robot_name;
}
