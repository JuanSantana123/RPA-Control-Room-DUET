// ============================================================
// SAVANNAZ BABOON - MCP - TYPES
// ============================================================
//
// Contratos da administração do MCP. Espelham schemas/baboon.py.
// tests/test_baboon_frontend_contract.py compara os campos daqui
// com os modelos Pydantic para que não divirjam em silêncio.
//
// Somente McpTokenCreated carrega o token completo, e apenas na
// resposta de criação.
// ============================================================

export type McpScope = "read" | "read_execute";
export type McpRisk = "read" | "execute";

export interface McpTokenSummary {
    id: number;
    name: string;
    token_prefix: string;
    scope: McpScope;
    created_at: string;
    expires_at: string;
    last_used_at: string | null;
    revoked: boolean;
    revoked_at: string | null;
}

export interface McpTokenAdminSummary extends McpTokenSummary {
    user_id: number;
    username: string | null;
}

export interface McpTokenCreated extends McpTokenSummary {
    token: string;
}

export interface McpTokenCreate {
    name: string;
    scope: McpScope;
    expires_in_days: number;
}

export interface McpToolState {
    name: string;
    title: string;
    description: string;
    risk: McpRisk;
    required_permissions: string[];
    enabled: boolean;
    role_ids: number[];
    updated_at: string | null;
    updated_by_user_id: number | null;
    update_reason: string | null;
}

export interface McpToolUpdate {
    enabled: boolean;
    role_ids: number[];
    reason: string;
}

export interface McpRoleOption {
    id: number;
    name: string;
}

export interface McpGeneralSettings {
    enabled: boolean;
    calls_per_minute: number;
    executions_per_hour: number;
    updated_at: string | null;
    updated_by_user_id: number | null;
    update_reason: string | null;
}

export interface McpGeneralSettingsUpdate {
    enabled: boolean;
    calls_per_minute: number;
    executions_per_hour: number;
    reason: string;
}

export interface McpAuditEventItem {
    id: number;
    created_at: string;
    event: string;
    outcome: string;
    actor_user_id: number | null;
    actor_username: string | null;
    token_prefix: string | null;
    tool_name: string | null;
    detail: string | null;
    reason: string | null;
    client_ip: string | null;
    request_id: string | null;
}

export interface McpAuditPage {
    total: number;
    items: McpAuditEventItem[];
}
