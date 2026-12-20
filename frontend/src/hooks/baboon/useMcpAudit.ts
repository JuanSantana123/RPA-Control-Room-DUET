// ============================================================
// SAVANNAZ BABOON - MCP - AUDITORIA
// ============================================================
//
// Lê a auditoria do MCP (MCP:audit) com filtros e paginação.
// Leitura sob demanda: o botão Atualizar recarrega a página atual.
// ============================================================

import { useCallback, useState } from "react";

import { baboonApi } from "../../services/baboonApi";
import { useMcpResource } from "./useMcpResource";
import { t } from "../../i18n/index.ts";

export const MCP_AUDIT_PAGE_SIZE = 50;

export interface McpAuditFilters {
    event: string;
    toolName: string;
}

export function useMcpAudit({ enabled }: { enabled: boolean }) {
    const [filters, setFiltersState] = useState<McpAuditFilters>({ event: "", toolName: "" });
    const [offset, setOffset] = useState(0);

    const load = useCallback(
        (signal: AbortSignal) => baboonApi.listAudit({
            limit: MCP_AUDIT_PAGE_SIZE,
            offset,
            event: filters.event,
            tool_name: filters.toolName,
        }, signal),
        [filters.event, filters.toolName, offset],
    );

    const page = useMcpResource(load, {
        enabled,
        errorMessage: t("Não foi possível carregar a auditoria do MCP."),
    });
    const setFilters = useCallback((next: McpAuditFilters) => {
        setFiltersState(next);
        setOffset(0);
    }, []);

    return { page, filters, setFilters, offset, setOffset };
}
