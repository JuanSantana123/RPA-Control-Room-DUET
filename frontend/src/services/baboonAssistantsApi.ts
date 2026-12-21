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
    AIBudgetItem,
    AIBudgetSave,
    AIBudgetTargets,
    AIPriceItem,
    AIPriceSave,
    AIUsageSummary,
    AdminCapabilities,
    AiDeviceOption,
    AskRequest,
    AskResult,
    DecisionRequest,
    AssistantAdminItem,
    AssistantDevicesStatus,
    AssistantPublish,
    AssistantAuditPage,
    AuditAssistantOption,
    AssistantPublicItem,
    AssistantReleaseItem,
    AssistantRunCancel,
    AssistantRunDetail,
    AssistantRunItem,
    AssistantRunPage,
    AssistantRunStatus,
    AssistantSave,
    AssistantSettings,
    AssistantSettingsSave,
    AffectedAgent,
    ChatAttachmentItem,
    ConversationDetail,
    ConversationRename,
    ConversationSummary,
    DeviceOccupancyItem,
    FolderItem,
    FolderSave,
    GlobalVariableOption,
    KnowledgeBaseItem,
    KnowledgeBaseSave,
    KnowledgeSemanticOptions,
    KnowledgeDocumentItem,
    ProviderItem,
    ProviderModelOption,
    PdfReaderPackageItem,
    PdfReaderPackageTest,
    ProviderPurpose,
    ProviderSave,
    ProviderTestResult,
    ProviderTemplatePreset,
    RoleOption,
    UserOption,
    SourceItem,
    SourceSave,
    SourceErrorDetail,
    SourceTestResult,
    SourceVersionItem,
    UiFlags,
    VaultCredentialOption,
    VectorStoreItem,
    VectorStoreSave,
    VectorStoreTemplatePreset,
    McpConnection,
    McpConnectStart,
    McpDiscoverRequest,
    McpDiscoverResult,
    McpOauthComplete,
    McpOauthCompleteResult,
    McpServerItem,
    McpServerOption,
    McpServerSave,
    McpTestRequest,
    McpTestResult,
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

// Filtros da tela Execuções. start/end em ISO com fuso; end não incluído.
export interface AssistantRunFilters {
    status?: AssistantRunStatus | "";
    assistant_id?: number;
    start?: string;
    end?: string;
}

export interface AssistantRunQuery extends AssistantRunFilters {
    limit: number;
    offset: number;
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

// A leitura pode esperar a vaga, a primeira instalação na máquina de IA (até
// 21 min) e a leitura em si (até 20 min). Quem encerra antes é o servidor.
const PDF_READING_TIMEOUT_MS = 45 * 60_000;

function attachmentForm(file: File) {
    const form = new FormData();
    form.append("file", file);
    return form;
}

async function downloadBlob(path: string, fallbackName: string) {
    const response = await api.get<Blob>(path, { responseType: "blob", timeout: 120_000 });
    return {
        blob: response.data,
        name: fileNameFrom(response.headers?.["content-disposition"], fallbackName),
    };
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

    // Chave "Telas novas de Agentes"
    uiFlags: async (signal?: AbortSignal) =>
        (await api.get<UiFlags>(`${BASE}/ui-flags`, { signal })).data,

    saveNewScreens: async (newScreens: boolean) =>
        (await api.put<UiFlags>(`${BASE}/admin/settings/new-screens`, { new_screens: newScreens })).data,

    // Assistentes
    capabilities: async (signal?: AbortSignal) =>
        (await api.get<AdminCapabilities>(`${BASE}/admin/capabilities`, { signal })).data,

    listAssistants: async (signal?: AbortSignal) =>
        (await api.get<AssistantAdminItem[]>(`${BASE}/admin/assistants`, { signal })).data,

    createAssistant: async (payload: AssistantSave) =>
        (await api.post<AssistantAdminItem>(`${BASE}/admin/assistants`, payload)).data,

    updateAssistant: async (assistantId: number, payload: AssistantSave) =>
        (await api.put<AssistantAdminItem>(`${BASE}/admin/assistants/${assistantId}`, payload)).data,

    duplicateAssistant: async (assistantId: number) =>
        (await api.post<AssistantAdminItem>(`${BASE}/admin/assistants/${assistantId}/duplicate`)).data,

    setFavorite: async (assistantId: number, favorite: boolean) =>
        (await api.put<ActionResult>(`${BASE}/admin/assistants/${assistantId}/favorite`, { favorite })).data,

    publishAssistant: async (assistantId: number, payload: AssistantPublish) =>
        (await api.put<AssistantAdminItem>(`${BASE}/admin/assistants/${assistantId}/publication`, payload)).data,

    cancelPublication: async (assistantId: number) =>
        (await api.delete<AssistantAdminItem>(`${BASE}/admin/assistants/${assistantId}/publication/pending`)).data,

    assistantDevices: async (assistantId: number, signal?: AbortSignal) =>
        (await api.get<AssistantDevicesStatus>(`${BASE}/admin/assistants/${assistantId}/devices`, { signal })).data,

    addAssistantDevice: async (assistantId: number, agentId: string) =>
        (await api.post<AssistantDevicesStatus>(`${BASE}/admin/assistants/${assistantId}/devices`, { agent_id: agentId })).data,

    removeAssistantDevice: async (assistantId: number, agentId: string) =>
        (await api.delete<AssistantDevicesStatus>(`${BASE}/admin/assistants/${assistantId}/devices/${encodeURIComponent(agentId)}`)).data,

    retryAssistantDevice: async (assistantId: number, agentId: string) =>
        (await api.post<AssistantDevicesStatus>(`${BASE}/admin/assistants/${assistantId}/devices/${encodeURIComponent(agentId)}/retry`)).data,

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

    listOwnerOptions: async (signal?: AbortSignal) =>
        (await api.get<UserOption[]>(`${BASE}/admin/owner-options`, { signal })).data,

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

    listPdfReaders: async (signal?: AbortSignal) =>
        (await api.get<PdfReaderPackageItem[]>(`${BASE}/admin/pdf-readers`, { signal })).data,

    uploadPdfReader: async (name: string, file: File) => {
        const form = attachmentForm(file);
        form.append("name", name);
        return (await api.post<PdfReaderPackageItem>(`${BASE}/admin/pdf-readers`, form, { timeout: 120_000 })).data;
    },

    deletePdfReader: async (readerId: number) =>
        (await api.delete<ActionResult>(`${BASE}/admin/pdf-readers/${readerId}`)).data,

    testPdfReader: async (readerId: number, file: File) =>
        (await api.post<PdfReaderPackageTest>(
            `${BASE}/admin/pdf-readers/${readerId}/test`,
            attachmentForm(file),
            { timeout: PDF_READING_TIMEOUT_MS },
        )).data,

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

    // Prévia: nada é gravado.
    affectedAgents: async (payload: AssistantSettingsSave) =>
        (await api.post<AffectedAgent[]>(`${BASE}/admin/settings/affected-agents`, payload)).data,

    // Anexos do chat (só de quem anexou)
    listAttachments: async (assistantId: number, draft: boolean, signal?: AbortSignal) =>
        (await api.get<ChatAttachmentItem[]>(
            draft
                ? `${BASE}/admin/assistants/${assistantId}/draft/attachments`
                : `${BASE}/available/${assistantId}/attachments`,
            { signal },
        )).data,

    uploadAttachment: async (assistantId: number, draft: boolean, file: File) =>
        (await api.post<ChatAttachmentItem>(
            draft
                ? `${BASE}/admin/assistants/${assistantId}/draft/attachments`
                : `${BASE}/available/${assistantId}/attachments`,
            attachmentForm(file),
            { timeout: PDF_READING_TIMEOUT_MS },
        )).data,

    removeAttachment: async (attachmentId: number) => {
        await api.delete(`${BASE}/attachments/${attachmentId}`);
    },

    downloadAttachment: async (attachmentId: number, fallbackName: string) =>
        downloadBlob(`${BASE}/attachments/${attachmentId}/file`, fallbackName),

    incorporateAttachment: async (attachmentId: number, baseId: number) =>
        (await api.post<KnowledgeDocumentItem>(`${BASE}/attachments/${attachmentId}/incorporate`, { base_id: baseId })).data,

    // Conhecimento
    listKnowledgeBases: async (signal?: AbortSignal) =>
        (await api.get<KnowledgeBaseItem[]>(`${BASE}/knowledge/bases`, { signal })).data,

    knowledgeSemanticOptions: async (signal?: AbortSignal) =>
        (await api.get<KnowledgeSemanticOptions>(`${BASE}/knowledge/semantic-options`, { signal })).data,

    createKnowledgeBase: async (payload: KnowledgeBaseSave) =>
        (await api.post<KnowledgeBaseItem>(`${BASE}/knowledge/bases`, payload)).data,

    updateKnowledgeBase: async (baseId: number, payload: KnowledgeBaseSave) =>
        (await api.put<KnowledgeBaseItem>(`${BASE}/knowledge/bases/${baseId}`, payload)).data,

    deleteKnowledgeBase: async (baseId: number) => {
        await api.delete(`${BASE}/knowledge/bases/${baseId}`);
    },

    listKnowledgeDocuments: async (baseId: number, signal?: AbortSignal) =>
        (await api.get<KnowledgeDocumentItem[]>(`${BASE}/knowledge/bases/${baseId}/documents`, { signal })).data,

    uploadKnowledgeFile: async (baseId: number, file: File) =>
        (await api.post<KnowledgeDocumentItem>(`${BASE}/knowledge/bases/${baseId}/files`, attachmentForm(file), {
            timeout: 300_000,
        })).data,

    addKnowledgeSite: async (baseId: number, url: string) =>
        (await api.post<KnowledgeDocumentItem>(`${BASE}/knowledge/bases/${baseId}/sites`, { url })).data,

    downloadKnowledgeDocument: async (documentId: number, fallbackName: string) =>
        downloadBlob(`${BASE}/knowledge/documents/${documentId}/file`, fallbackName),

    revokeKnowledgeDocument: async (documentId: number) =>
        (await api.post<KnowledgeDocumentItem>(`${BASE}/knowledge/documents/${documentId}/revoke`)).data,

    reprocessKnowledgeDocument: async (documentId: number) =>
        (await api.post<KnowledgeDocumentItem>(`${BASE}/knowledge/documents/${documentId}/reprocess`)).data,

    // Preços dos modelos e uso de tokens (IA > Uso e custos)
    listAiPrices: async (signal?: AbortSignal) =>
        (await api.get<AIPriceItem[]>(`${BASE}/admin/ai-prices`, { signal })).data,

    createAiPrice: async (payload: AIPriceSave) =>
        (await api.post<AIPriceItem>(`${BASE}/admin/ai-prices`, payload)).data,

    listAiBudgets: async (signal?: AbortSignal) =>
        (await api.get<AIBudgetItem[]>(`${BASE}/admin/ai-budgets`, { signal })).data,

    listAiBudgetTargets: async (signal?: AbortSignal) =>
        (await api.get<AIBudgetTargets>(`${BASE}/admin/ai-budgets/targets`, { signal })).data,

    createAiBudget: async (payload: AIBudgetSave) =>
        (await api.post<AIBudgetItem>(`${BASE}/admin/ai-budgets`, payload)).data,

    updateAiBudget: async (budgetId: number, payload: AIBudgetSave) =>
        (await api.put<AIBudgetItem>(`${BASE}/admin/ai-budgets/${budgetId}`, payload)).data,

    deleteAiBudget: async (budgetId: number) =>
        (await api.delete<ActionResult>(`${BASE}/admin/ai-budgets/${budgetId}`)).data,

    aiUsageSummary: async (days: number, signal?: AbortSignal) =>
        (await api.get<AIUsageSummary>(`${BASE}/admin/ai-usage/summary`, { params: { days }, signal })).data,

    // Bancos de vetores do Conhecimento
    listVectorStores: async (signal?: AbortSignal) =>
        (await api.get<VectorStoreItem[]>(`${BASE}/admin/vector-stores`, { signal })).data,

    vectorStoreTemplates: async (signal?: AbortSignal) =>
        (await api.get<VectorStoreTemplatePreset[]>(`${BASE}/admin/vector-store-templates`, { signal })).data,

    createVectorStore: async (payload: VectorStoreSave) =>
        (await api.post<VectorStoreItem>(`${BASE}/admin/vector-stores`, payload)).data,

    updateVectorStore: async (storeId: number, payload: VectorStoreSave) =>
        (await api.put<VectorStoreItem>(`${BASE}/admin/vector-stores/${storeId}`, payload)).data,

    deleteVectorStore: async (storeId: number) =>
        (await api.delete<ActionResult>(`${BASE}/admin/vector-stores/${storeId}`)).data,

    testVectorStore: async (storeId: number) =>
        (await api.post<ActionResult>(`${BASE}/admin/vector-stores/${storeId}/test`, undefined, { timeout: 90_000 })).data,

    // Servidores MCP de fora
    listMcpServers: async (signal?: AbortSignal) =>
        (await api.get<McpServerItem[]>(`${BASE}/admin/mcp-servers`, { signal })).data,

    createMcpServer: async (payload: McpServerSave) =>
        (await api.post<McpServerItem>(`${BASE}/admin/mcp-servers`, payload)).data,

    updateMcpServer: async (serverId: number, payload: McpServerSave) =>
        (await api.put<McpServerItem>(`${BASE}/admin/mcp-servers/${serverId}`, payload)).data,

    deleteMcpServer: async (serverId: number) =>
        (await api.delete<ActionResult>(`${BASE}/admin/mcp-servers/${serverId}`)).data,

    // Servidor local pode demorar para subir na primeira vez.
    testMcpServer: async (serverId: number, payload: McpTestRequest = {}) =>
        (await api.post<McpTestResult>(`${BASE}/admin/mcp-servers/${serverId}/test`, payload, { timeout: 240_000 })).data,

    discoverMcpLogin: async (payload: McpDiscoverRequest) =>
        (await api.post<McpDiscoverResult>(`${BASE}/admin/mcp-discover`, payload, { timeout: 90_000 })).data,

    mcpServerOptions: async (signal?: AbortSignal) =>
        (await api.get<McpServerOption[]>(`${BASE}/admin/mcp-server-options`, { signal })).data,

    listMcpConnections: async (signal?: AbortSignal) =>
        (await api.get<McpConnection[]>(`${BASE}/mcp/connections`, { signal })).data,

    connectMcpServer: async (serverId: number, redirectUri: string) =>
        (await api.post<McpConnectStart>(`${BASE}/mcp/servers/${serverId}/connect`, { redirect_uri: redirectUri })).data,

    completeMcpLogin: async (payload: McpOauthComplete) =>
        (await api.post<McpOauthCompleteResult>(`${BASE}/mcp/oauth/complete`, payload, { timeout: 120_000 })).data,

    disconnectMcpServer: async (serverId: number) =>
        (await api.delete<ActionResult>(`${BASE}/mcp/servers/${serverId}/connection`)).data,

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

    // O provedor de documentos pode responder só depois da espera do molde.
    testProvider: async (providerId: number, purpose: ProviderPurpose) =>
        (await api.post<ProviderTestResult>(`${BASE}/admin/providers/${providerId}/test`, undefined, {
            timeout: purpose === "documentos" ? PDF_READING_TIMEOUT_MS : 60_000,
        })).data,

    // Pela máquina de IA, com várias páginas: mesma folga do teste de Fonte.
    fetchProviderModels: async (providerId: number) =>
        (await api.post<ProviderModelOption[]>(
            `${BASE}/admin/providers/${providerId}/models/fetch`,
            undefined,
            { timeout: 200_000 },
        )).data,

    // Execuções e ocupação das máquinas
    listRuns: async (query: AssistantRunQuery, signal?: AbortSignal) =>
        (await api.get<AssistantRunPage>(`${BASE}/runs`, {
            params: {
                limit: query.limit,
                offset: query.offset,
                status: query.status || undefined,
                assistant_id: query.assistant_id || undefined,
                start: query.start || undefined,
                end: query.end || undefined,
            },
            signal,
        })).data,

    getRun: async (runId: number, signal?: AbortSignal) =>
        (await api.get<AssistantRunDetail>(`${BASE}/runs/${runId}`, { signal })).data,

    // Busca na máquina: o servidor espera até 30 s e registra quem abriu.
    getSourceError: async (stepId: number, signal?: AbortSignal) =>
        (await api.get<SourceErrorDetail>(`${BASE}/admin/run-steps/${stepId}/error`, { signal, timeout: 45_000 })).data,

    cancelRun: async (payload: AssistantRunCancel) =>
        (await api.post<AssistantRunItem>(`${BASE}/runs/cancel`, payload)).data,

    listDeviceOccupancy: async (signal?: AbortSignal) =>
        (await api.get<DeviceOccupancyItem[]>(`${BASE}/devices/occupancy`, { signal })).data,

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
