// ============================================================
// SAVANNAZ BABOON - MCP - API
// ============================================================
//
// Chamadas HTTP da administração do MCP (/baboon/mcp).
// Usa o cliente compartilhado: cookie de sessão e
// X-Client-Request-ID vêm de services/api.
//
// A criação de token só funciona pela sessão do navegador;
// o backend recusa um token de API no cabeçalho Authorization.
// ============================================================

import api from "./api";
import type {
    McpAuditPage,
    McpGeneralSettings,
    McpGeneralSettingsUpdate,
    McpRoleOption,
    McpTokenAdminSummary,
    McpTokenCreate,
    McpTokenCreated,
    McpTokenSummary,
    McpToolState,
    McpToolUpdate,
} from "../types/baboon";

const BASE = "/baboon/mcp";

export interface McpAuditQuery {
    limit: number;
    offset: number;
    event?: string;
    tool_name?: string;
}

export const baboonApi = {
    listMyTokens: async (signal?: AbortSignal) =>
        (await api.get<McpTokenSummary[]>(`${BASE}/tokens`, { signal })).data,

    createToken: async (payload: McpTokenCreate) =>
        (await api.post<McpTokenCreated>(`${BASE}/tokens`, payload)).data,

    revokeMyToken: async (tokenId: number) =>
        (await api.post<McpTokenSummary>(`${BASE}/tokens/${tokenId}/revoke`)).data,

    listAllTokens: async (signal?: AbortSignal) =>
        (await api.get<McpTokenAdminSummary[]>(`${BASE}/admin/tokens`, { signal })).data,

    revokeAnyToken: async (tokenId: number) =>
        (await api.post<McpTokenSummary>(`${BASE}/admin/tokens/${tokenId}/revoke`)).data,

    listTools: async (signal?: AbortSignal) =>
        (await api.get<McpToolState[]>(`${BASE}/tools`, { signal })).data,

    updateTool: async (toolName: string, payload: McpToolUpdate) =>
        (await api.put<McpToolState>(`${BASE}/tools/${encodeURIComponent(toolName)}`, payload)).data,

    listRoles: async (signal?: AbortSignal) =>
        (await api.get<McpRoleOption[]>(`${BASE}/roles`, { signal })).data,

    getSettings: async (signal?: AbortSignal) =>
        (await api.get<McpGeneralSettings>(`${BASE}/settings`, { signal })).data,

    updateSettings: async (payload: McpGeneralSettingsUpdate) =>
        (await api.put<McpGeneralSettings>(`${BASE}/settings`, payload)).data,

    listAudit: async (query: McpAuditQuery, signal?: AbortSignal) =>
        (await api.get<McpAuditPage>(`${BASE}/audit`, {
            params: {
                limit: query.limit,
                offset: query.offset,
                event: query.event || undefined,
                tool_name: query.tool_name || undefined,
            },
            signal,
        })).data,
};
