// ============================================================
// SAVANNAZ BABOON - ASSISTENTES - API
// ============================================================
//
// Chamadas HTTP dos Assistentes (/baboon/assistants), pelo
// cliente compartilhado (sessão e X-Client-Request-ID).
// ============================================================

import api from "./api";
import type {
    ActionResult,
    AdminCapabilities,
    AiDeviceOption,
    AskRequest,
    AskResult,
    DecisionRequest,
    AssistantAdminItem,
    AssistantAuditPage,
    AuditAssistantOption,
    AssistantPublicItem,
    AssistantReleaseItem,
    AssistantSave,
    AssistantSettings,
    AssistantSettingsSave,
    ConversationDetail,
    ConversationRename,
    ConversationSummary,
    FolderItem,
    FolderSave,
    GlobalVariableOption,
    ProviderItem,
    ProviderSave,
    ProviderTemplatePreset,
    RoleOption,
    SourceItem,
    SourceSave,
    SourceTestResult,
    SourceVersionItem,
    VaultCredentialOption,
} from "../types/baboonAssistants";

const BASE = "/baboon/assistants";

// Folga além do tempo total da pergunta: rede e gravação da resposta.
const ASK_MARGIN_SECONDS = 50;
const DEFAULT_ANSWER_DEADLINE_SECONDS = 150;

// Filtros da auditoria. start/end em ISO com fuso; end não incluído.
export interface AssistantAuditFilters {
    event?: string;
    assistant_id?: number;
    start?: string;
    end?: string;
    actor?: string;
    outcome?: string;
}

export interface AssistantAuditQuery extends AssistantAuditFilters {
    limit: number;
    offset: number;
}

function auditParams(filters: AssistantAuditFilters) {
    return {
        event: filters.event || undefined,
        assistant_id: filters.assistant_id || undefined,
        start: filters.start || undefined,
        end: filters.end || undefined,
        actor: filters.actor?.trim() || undefined,
        outcome: filters.outcome || undefined,
    };
}

function fileNameFrom(disposition: unknown, fallback: string): string {
    if (typeof disposition !== "string") return fallback;
    const utf8 = /filename\*=UTF-8''([^;]+)/i.exec(disposition);
    if (utf8?.[1]) {
        try {
            return decodeURIComponent(utf8[1]);
        } catch {
            // segue para o nome simples
        }
    }
    const plain = /filename="([^"]+)"/i.exec(disposition);
    return plain?.[1] ?? fallback;
}

export const baboonAssistantsApi = {
    // Conversa
    listAvailable: async (signal?: AbortSignal) =>
        (await api.get<AssistantPublicItem[]>(`${BASE}/available`, { signal })).data,

    listConversations: async (assistantId: number, signal?: AbortSignal) =>
        (await api.get<ConversationSummary[]>(`${BASE}/available/${assistantId}/conversations`, { signal })).data,

    getConversation: async (conversationId: number, signal?: AbortSignal) =>
        (await api.get<ConversationDetail>(`${BASE}/conversations/${conversationId}`, { signal })).data,

    deleteConversation: async (conversationId: number) =>
        (await api.delete<ActionResult>(`${BASE}/conversations/${conversationId}`)).data,

    renameConversation: async (conversationId: number, payload: ConversationRename) =>
        (await api.put<ConversationSummary>(`${BASE}/conversations/${conversationId}/title`, payload)).data,

    ask: async (assistantId: number, payload: AskRequest, answerDeadlineSeconds = DEFAULT_ANSWER_DEADLINE_SECONDS) =>
        (await api.post<AskResult>(`${BASE}/available/${assistantId}/ask`, payload, {
            timeout: (answerDeadlineSeconds + ASK_MARGIN_SECONDS) * 1000,
        })).data,

    decide: async (conversationId: number, payload: DecisionRequest, answerDeadlineSeconds = DEFAULT_ANSWER_DEADLINE_SECONDS) =>
        (await api.post<AskResult>(`${BASE}/conversations/${conversationId}/decision`, payload, {
            timeout: (answerDeadlineSeconds + ASK_MARGIN_SECONDS) * 1000,
        })).data,

    downloadFile: async (referenceId: number, fallbackName: string) => {
        const response = await api.get<Blob>(`${BASE}/files/${referenceId}`, { responseType: "blob", timeout: 120_000 });
        return {
            blob: response.data,
            name: fileNameFrom(response.headers?.["content-disposition"], fallbackName),
        };
    },

    // Assistentes
    capabilities: async (signal?: AbortSignal) =>
        (await api.get<AdminCapabilities>(`${BASE}/admin/capabilities`, { signal })).data,

    listAssistants: async (signal?: AbortSignal) =>
        (await api.get<AssistantAdminItem[]>(`${BASE}/admin/assistants`, { signal })).data,

    createAssistant: async (payload: AssistantSave) =>
        (await api.post<AssistantAdminItem>(`${BASE}/admin/assistants`, payload)).data,

    updateAssistant: async (assistantId: number, payload: AssistantSave) =>
        (await api.put<AssistantAdminItem>(`${BASE}/admin/assistants/${assistantId}`, payload)).data,

    publishAssistant: async (assistantId: number, published: boolean) =>
        (await api.put<AssistantAdminItem>(`${BASE}/admin/assistants/${assistantId}/publication`, { published })).data,

    listReleases: async (assistantId: number, signal?: AbortSignal) =>
        (await api.get<AssistantReleaseItem[]>(`${BASE}/admin/assistants/${assistantId}/releases`, { signal })).data,

    restoreRelease: async (assistantId: number, releaseId: number) =>
        (await api.post<AssistantAdminItem>(`${BASE}/admin/assistants/${assistantId}/releases/${releaseId}/restore`)).data,

    askDraft: async (assistantId: number, payload: AskRequest, answerDeadlineSeconds = DEFAULT_ANSWER_DEADLINE_SECONDS) =>
        (await api.post<AskResult>(`${BASE}/admin/assistants/${assistantId}/draft/ask`, payload, {
            timeout: (answerDeadlineSeconds + ASK_MARGIN_SECONDS) * 1000,
        })).data,

    decideDraft: async (conversationId: number, payload: DecisionRequest, answerDeadlineSeconds = DEFAULT_ANSWER_DEADLINE_SECONDS) =>
        (await api.post<AskResult>(`${BASE}/admin/conversations/${conversationId}/decision`, payload, {
            timeout: (answerDeadlineSeconds + ASK_MARGIN_SECONDS) * 1000,
        })).data,

    deleteAssistant: async (assistantId: number) =>
        (await api.delete<ActionResult>(`${BASE}/admin/assistants/${assistantId}`)).data,

    listRoles: async (signal?: AbortSignal) =>
        (await api.get<RoleOption[]>(`${BASE}/admin/roles`, { signal })).data,

    aiDeviceOptions: async (signal?: AbortSignal) =>
        (await api.get<AiDeviceOption[]>(`${BASE}/admin/ai-device-options`, { signal })).data,

    providerOptions: async (signal?: AbortSignal) =>
        (await api.get<ProviderItem[]>(`${BASE}/admin/provider-options`, { signal })).data,

    sourceOptions: async (signal?: AbortSignal) =>
        (await api.get<SourceItem[]>(`${BASE}/admin/source-options`, { signal })).data,

    // Pastas
    listFolders: async (signal?: AbortSignal) =>
        (await api.get<FolderItem[]>(`${BASE}/admin/folders`, { signal })).data,

    createFolder: async (payload: FolderSave) =>
        (await api.post<FolderItem>(`${BASE}/admin/folders`, payload)).data,

    updateFolder: async (folderId: number, payload: FolderSave) =>
        (await api.put<FolderItem>(`${BASE}/admin/folders/${folderId}`, payload)).data,

    deleteFolder: async (folderId: number) =>
        (await api.delete<ActionResult>(`${BASE}/admin/folders/${folderId}`)).data,

    // Fontes
    listSources: async (signal?: AbortSignal) =>
        (await api.get<SourceItem[]>(`${BASE}/admin/sources`, { signal })).data,

    createSource: async (payload: SourceSave) =>
        (await api.post<SourceItem>(`${BASE}/admin/sources`, payload)).data,

    updateSource: async (sourceId: number, payload: SourceSave) =>
        (await api.put<SourceItem>(`${BASE}/admin/sources/${sourceId}`, payload)).data,

    deleteSource: async (sourceId: number) =>
        (await api.delete<ActionResult>(`${BASE}/admin/sources/${sourceId}`)).data,

    listVersions: async (sourceId: number, signal?: AbortSignal) =>
        (await api.get<SourceVersionItem[]>(`${BASE}/admin/sources/${sourceId}/versions`, { signal })).data,

    publishVersion: async (sourceId: number, file: File, notes: string) => {
        const form = new FormData();
        form.append("file", file);
        if (notes.trim()) form.append("notes", notes.trim());
        return (await api.post<SourceVersionItem>(`${BASE}/admin/sources/${sourceId}/versions`, form)).data;
    },

    testSource: async (sourceId: number, question: string, fn: string | null) =>
        (await api.post<SourceTestResult>(
            `${BASE}/admin/sources/${sourceId}/test`,
            { question, function: fn },
            { timeout: 200_000 },
        )).data,

    listVaultCredentials: async (signal?: AbortSignal) =>
        (await api.get<VaultCredentialOption[]>(`${BASE}/admin/vault-credentials`, { signal })).data,

    listGlobalVariables: async (signal?: AbortSignal) =>
        (await api.get<GlobalVariableOption[]>(`${BASE}/admin/global-variables`, { signal })).data,

    // Provedores
    // Configurações (limites padrão e tetos)
    getSettings: async (signal?: AbortSignal) =>
        (await api.get<AssistantSettings>(`${BASE}/admin/settings`, { signal })).data,

    saveSettings: async (payload: AssistantSettingsSave) =>
        (await api.put<AssistantSettings>(`${BASE}/admin/settings`, payload)).data,

    listProviders: async (signal?: AbortSignal) =>
        (await api.get<ProviderItem[]>(`${BASE}/admin/providers`, { signal })).data,

    providerTemplates: async (signal?: AbortSignal) =>
        (await api.get<ProviderTemplatePreset[]>(`${BASE}/admin/provider-templates`, { signal })).data,

    createProvider: async (payload: ProviderSave) =>
        (await api.post<ProviderItem>(`${BASE}/admin/providers`, payload)).data,

    updateProvider: async (providerId: number, payload: ProviderSave) =>
        (await api.put<ProviderItem>(`${BASE}/admin/providers/${providerId}`, payload)).data,

    deleteProvider: async (providerId: number) =>
        (await api.delete<ActionResult>(`${BASE}/admin/providers/${providerId}`)).data,

    testProvider: async (providerId: number) =>
        (await api.post<ActionResult>(`${BASE}/admin/providers/${providerId}/test`, undefined, { timeout: 60_000 })).data,

    // Auditoria
    listAudit: async (query: AssistantAuditQuery, signal?: AbortSignal) =>
        (await api.get<AssistantAuditPage>(`${BASE}/audit`, {
            params: { limit: query.limit, offset: query.offset, ...auditParams(query) },
            signal,
        })).data,

    listAuditAssistants: async (signal?: AbortSignal) =>
        (await api.get<AuditAssistantOption[]>(`${BASE}/audit/assistants`, { signal })).data,

    exportAudit: async (filters: AssistantAuditFilters) => {
        const response = await api.get<Blob>(`${BASE}/audit/export.csv`, {
            params: auditParams(filters),
            responseType: "blob",
            timeout: 120_000,
        });
        return {
            blob: response.data,
            name: fileNameFrom(response.headers?.["content-disposition"], "auditoria-agentes.csv"),
        };
    },
};
