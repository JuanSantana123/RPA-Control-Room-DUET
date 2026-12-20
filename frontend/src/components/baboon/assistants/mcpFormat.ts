// ============================================================
// SAVANNAZ BABOON - AGENTES - TEXTOS E ENDEREÇOS DO MCP
// ============================================================
//
// Compartilhado pelo editor do agente, por "Servidores MCP" e por
// "Contas conectadas". As dicas vêm do próprio servidor: só
// informam; quem decide é a escolha feita em Servidores MCP.
// ============================================================

import type { McpToolPolicy } from "../../../types/baboonAssistants";
import { t } from "../../../i18n/index.ts";

export const MCP_POLICY_LABELS: Record<McpToolPolicy, string> = {
    get off() { return t("Desligada"); },
    get read() { return t("Pode usar"); },
    get act() { return t("Pede aprovação"); },
};

export function mcpAnnotationHint(annotations: Record<string, unknown> | null | undefined): string {
    if (!annotations) return "";
    if (annotations.destructiveHint === true) return t("o servidor diz que pode apagar ou mudar dados");
    if (annotations.readOnlyHint === true) return t("o servidor diz que só lê");
    return "";
}

export const MCP_RETURN_PATH = "/agentes/mcp-retorno";

export function mcpReturnUri(): string {
    return `${window.location.origin}${MCP_RETURN_PATH}`;
}
