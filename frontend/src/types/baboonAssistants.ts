// ============================================================
// SAVANNAZ BABOON - ASSISTENTES - TIPOS
// ============================================================
//
// Espelho de schemas/baboon_assistants.py. O teste
// tests/test_baboon_assistants_frontend_contract.py compara os
// campos para que frontend e backend não divirjam em silêncio.
//
// Nenhum tipo carrega a chave de API: só has_api_key.
// ============================================================

export type ProviderKind = "anthropic" | "openai_compatible";

// tools: a IA do Lion usa as funções da Fonte.
// responder: o código da Fonte escreve a resposta sozinho.
export type SourceMode = "tools" | "responder";

// Quem escreve a resposta que o usuário recebe.
export type AnsweredBy = "lion_ai" | "source_code";

// Molde do provedor: como montar o pedido e onde ler a resposta.
// O servidor valida; a tela só confere se é um objeto JSON.
export type ProviderTemplate = Record<string, unknown>;

export interface ProviderSave {
    name: string;
    model: string | null;
    api_key?: string | null;
    base_url: string;
    template: ProviderTemplate;
    // Só para clientes antigos, sem molde: a tela nova não envia.
    kind?: ProviderKind | null;
    // Permite {chave} depois do "?" em pedido.caminho.
    key_in_url: boolean;
    // Obrigatória ("CHAVE NO ENDEREÇO") só ao ligar key_in_url.
    confirmation?: string | null;
}

export interface ProviderItem {
    id: number;
    name: string;
    // Só informativo (derivado do endereço); quem manda é o molde.
    kind: ProviderKind;
    model: string;
    base_url: string | null;
    template: ProviderTemplate;
    has_api_key: boolean;
    key_in_url: boolean;
    runs_in_cloud: boolean;
    updated_at: string | null;
}

export interface ProviderTemplatePreset {
    id: string;
    name: string;
    base_url: string;
    template: ProviderTemplate;
}

export interface ActionResult {
    status: "success";
    message: string;
}

export interface SourceSave {
    name: string;
    description: string | null;
    config: Record<string, unknown>;
    vault_credential_id: number | null;
}

export interface SourceToolItem {
    name: string;
    description: string;
}

export interface SourceVersionItem {
    mode: SourceMode;
    tools: SourceToolItem[];
    can_download: boolean;
    id: number;
    version_number: number;
    sha256: string;
    size_bytes: number;
    original_filename: string;
    notes: string | null;
    published_at: string | null;
}

export interface SourceItem {
    id: number;
    name: string;
    description: string | null;
    config: Record<string, unknown>;
    vault_credential_id: number | null;
    vault_credential_name: string | null;
    current_version: SourceVersionItem | null;
    assistant_count: number;
    updated_at: string | null;
}

export interface SourceTestRequest {
    question: string;
    function?: string | null;
}

export interface SourceTestExcerpt {
    text: string;
    file: string;
}

export interface SourceTestResult {
    ok: boolean;
    function: string | null;
    error: string | null;
    error_detail: string | null;
    results: SourceTestExcerpt[];
    text: string | null;
    files: string[];
}

export interface VaultCredentialOption {
    id: number;
    name: string;
}

export interface AssistantSave {
    name: string;
    description: string | null;
    instructions: string;
    provider_id: number | null;
    folder_id: number | null;
    role_ids: number[];
    source_ids: number[];
    // Exceções opcionais. null usa as Configurações.
    max_tool_calls: number | null;
    answer_deadline_seconds: number | null;
}

export interface AssistantPublish {
    published: boolean;
}

export interface AssistantAdminItem {
    id: number;
    name: string;
    description: string | null;
    instructions: string;
    provider_id: number | null;
    folder_id: number | null;
    mode: SourceMode;
    published: boolean;
    role_ids: number[];
    source_ids: number[];
    max_tool_calls: number | null;
    answer_deadline_seconds: number | null;
    // Tempo total que vale hoje (exceção ou padrão, até o teto).
    effective_max_tool_calls: number;
    effective_answer_deadline_seconds: number;
    created_by_user_id: number | null;
    updated_at: string | null;
    can_edit: boolean;
}

// Limites padrão das perguntas e os tetos.
export interface AssistantSettings {
    max_tool_calls: number;
    call_timeout_seconds: number;
    answer_deadline_seconds: number;
    max_response_mb: number;
    questions_per_minute: number;
    ceiling_tool_calls: number;
    ceiling_deadline_seconds: number;
    ceiling_response_mb: number;
    updated_at: string | null;
}

export interface AssistantSettingsSave {
    max_tool_calls: number;
    call_timeout_seconds: number;
    answer_deadline_seconds: number;
    max_response_mb: number;
    questions_per_minute: number;
    ceiling_tool_calls: number;
    ceiling_deadline_seconds: number;
    ceiling_response_mb: number;
    // Obrigatória ("ALTERAR LIMITES") só quando um teto muda.
    confirmation?: string | null;
}

export interface FolderSave {
    name: string;
    parent_id: number | null;
}

export interface FolderItem {
    id: number;
    name: string;
    parent_id: number | null;
    updated_at: string | null;
}

export interface RoleOption {
    id: number;
    name: string;
}

export interface AdminCapabilities {
    can_create: boolean;
    can_manage: boolean;
}

export interface AssistantPublicItem {
    id: number;
    name: string;
    description: string | null;
    // Nomes das pastas, da raiz até a pasta do assistente.
    folder_path: string[];
    answered_by: AnsweredBy;
    // Tempo total da pergunta neste assistente, em segundos.
    answer_deadline_seconds: number;
}

export interface ConversationSummary {
    id: number;
    assistant_id: number;
    title: string;
    updated_at: string | null;
}

export interface MessageFile {
    id: number;
    name: string;
}

export interface MessageItem {
    id: number;
    role: "user" | "assistant";
    content: string;
    files: MessageFile[];
    notices: string[];
    created_at: string | null;
}

export interface ConversationDetail extends ConversationSummary {
    messages: MessageItem[];
}

export interface AskRequest {
    question: string;
    conversation_id: number | null;
}

export interface AskResult {
    conversation: ConversationSummary;
    message: MessageItem;
}

export interface AssistantAuditItem {
    id: number;
    created_at: string;
    event: string;
    outcome: string;
    actor_user_id: number | null;
    actor_username: string | null;
    assistant_id: number | null;
    assistant_name: string | null;
    source_id: number | null;
    source_name: string | null;
    detail: string | null;
    client_ip: string | null;
    request_id: string | null;
}

export interface AssistantAuditPage {
    items: AssistantAuditItem[];
    total: number;
    limit: number;
    offset: number;
}
