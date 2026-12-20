// ============================================================
// SAVANNAZ BABOON - MCP - FORMATAÇÃO
// ============================================================
//
// Funções puras de texto para a tela do MCP. As datas da API vêm
// em UTC sem fuso; parseApiDateTime faz a conversão correta.
// ============================================================

import type { McpRisk, McpScope, McpTokenSummary } from "../../types/baboon";
import { parseApiDateTime } from "../../utils/dateTime";
import { intlLocale } from "../../i18n/index.ts";
import { t } from "../../i18n/index.ts";

export const SCOPE_LABELS: Record<McpScope, string> = {
    get read() { return t("Somente leitura"); },
    get read_execute() { return t("Leitura e execução"); },
};

export const RISK_LABELS: Record<McpRisk, string> = {
    get read() { return t("Leitura"); },
    get execute() { return t("Execução"); },
};

export const AUDIT_EVENT_LABELS: Record<string, string> = {
    get "mcp.token.created"() { return t("Token criado"); },
    get "mcp.token.revoked"() { return t("Token revogado"); },
    get "mcp.settings.updated"() { return t("Configuração geral alterada"); },
    get "mcp.tool.updated"() { return t("Ferramenta alterada"); },
};

export function formatMcpDate(value: string | null): string {
    const date = parseApiDateTime(value);
    if (!date) return "—";
    return date.toLocaleString(intlLocale(), { dateStyle: "short", timeStyle: "short" });
}

export type McpTokenStatus = "active" | "expired" | "revoked";

export function tokenStatus(token: McpTokenSummary, now = Date.now()): McpTokenStatus {
    if (token.revoked) return "revoked";
    const expiresAt = parseApiDateTime(token.expires_at);
    if (expiresAt && expiresAt.getTime() <= now) return "expired";
    return "active";
}

export const TOKEN_STATUS_LABELS: Record<McpTokenStatus, string> = {
    get active() { return t("Ativo"); },
    get expired() { return t("Vencido"); },
    get revoked() { return t("Revogado"); },
};
