// ============================================================
// SAVANNAZ BABOON - MCP - FERRAMENTAS E CONFIGURAÇÃO
// ============================================================
//
// Estado de servidor de quem administra o MCP (MCP:manage):
// - interruptor geral e limites;
// - catálogo de ferramentas com o estado de cada uma;
// - Roles que podem ser escolhidas por ferramenta.
//
// Toda mudança exige motivo; o backend registra na auditoria.
// ============================================================

import { useCallback } from "react";

import { baboonApi } from "../../services/baboonApi";
import type { McpGeneralSettingsUpdate, McpToolUpdate } from "../../types/baboon";
import { useMcpResource } from "./useMcpResource";
import { t } from "../../i18n/index.ts";

export function useMcpTools({ enabled }: { enabled: boolean }) {
    const settings = useMcpResource(baboonApi.getSettings, {
        enabled,
        errorMessage: t("Não foi possível carregar a configuração geral do MCP."),
    });
    const tools = useMcpResource(baboonApi.listTools, {
        enabled,
        errorMessage: t("Não foi possível carregar as ferramentas MCP."),
    });
    const roles = useMcpResource(baboonApi.listRoles, {
        enabled,
        errorMessage: t("Não foi possível carregar os perfis de acesso."),
    });
    const replaceSettings = settings.replace;
    const replaceTools = tools.replace;

    const updateSettings = useCallback(async (payload: McpGeneralSettingsUpdate) => {
        const updated = await baboonApi.updateSettings(payload);
        replaceSettings(() => updated);
        return updated;
    }, [replaceSettings]);

    const updateTool = useCallback(async (toolName: string, payload: McpToolUpdate) => {
        const updated = await baboonApi.updateTool(toolName, payload);
        replaceTools((current) => current?.map((tool) => (tool.name === updated.name ? updated : tool)) ?? current);
        return updated;
    }, [replaceTools]);

    return { settings, tools, roles, updateSettings, updateTool };
}
