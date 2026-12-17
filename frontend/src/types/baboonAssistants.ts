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
    // De onde vem a chave. Ausente mantém o que está salvo.
    key_source?: "typed" | "credential" | null;
    vault_credential_id?: number | null;
    vault_field_name?: string | null;
    base_url: string;
    template: ProviderTemplate;
    // Só para clientes antigos, sem molde: a tela nova não envia.
    kind?: ProviderKind | null;
    // Permite {chave} depois do "?" em pedido.caminho.
    key_in_url: boolean;
    // Obrigatória ("CHAVE NO ENDEREÇO") só ao ligar key_in_url.
    confirmation?: string | null;
    // "Este provedor age". Ausente mantém o que está salvo.
    acts?: boolean | null;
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
    // Só nomes, e só para quem configura provedores.
    vault_credential_id: number | null;
    vault_credential_name: string | null;
    vault_field_name: string | null;
    // O que impede o provedor de funcionar agora.
    config_error: string | null;
    key_in_url: boolean;
    acts: boolean;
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
    // Funções marcadas como "age". Ausente mantém o que está salvo.
    acting_tools?: string[] | null;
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
    acting_tools: string[];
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
    // Nomes dos campos, nunca os valores.
    fields: string[];
}

export interface GlobalVariableOption {
    name: string;
    hidden: boolean;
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
    // "Pode agir". Ausente mantém; ligar pede confirmation = "PODE AGIR".
    can_act?: boolean | null;
    confirmation?: string | null;
    // Máquinas de IA (agent_id). Ausente mantém as salvas; [] tira todas.
    ai_device_ids?: string[] | null;
    // updated_at que a pessoa abriu, igual veio da API (sem converter).
    // Se outra pessoa alterou depois, salvar dá 409 e nada é sobrescrito.
    expected_updated_at?: string | null;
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
    // Máquinas de IA escolhidas no rascunho.
    ai_device_ids: string[];
    // Publicado numa versão sem máquina de IA: não responde.
    live_without_ai_devices: boolean;
    max_tool_calls: number | null;
    answer_deadline_seconds: number | null;
    // Tempo total que vale hoje (exceção ou padrão, até o teto).
    effective_max_tool_calls: number;
    effective_answer_deadline_seconds: number;
    created_by_user_id: number | null;
    updated_at: string | null;
    can_edit: boolean;
    can_act: boolean;
    // Versão que quem conversa usa (null = nunca publicado).
    published_version: number | null;
    // O rascunho tem mudanças ainda não publicadas.
    draft_changed: boolean;
    // Número que a próxima publicação recebe.
    next_version: number;
}

// Versão publicada: cópia congelada do rascunho, sem a chave.
export interface AssistantReleaseItem {
    id: number;
    version_number: number;
    published_at: string | null;
    published_by_username: string | null;
    // É a versão que quem conversa usa agora.
    live: boolean;
    provider_name: string | null;
    model: string | null;
    instructions: string;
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
    source_tool_timeout_seconds: number;
    source_answer_timeout_seconds: number;
    source_download_timeout_seconds: number;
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
    source_tool_timeout_seconds: number;
    source_answer_timeout_seconds: number;
    source_download_timeout_seconds: number;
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

// Device com Função IA ou RPA e IA para escolher no assistente.
export interface AiDeviceOption {
    agent_id: string;
    name: string;
    workload_role: "ai" | "rpa_ai";
    // Online e aceitando trabalho agora.
    available: boolean;
}

export interface AdminCapabilities {
    can_create: boolean;
    can_manage: boolean;
    // Pode ligar "Pode agir" num assistente.
    can_act: boolean;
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

export interface ConversationRename {
    title: string;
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
    // Só imagens embutidas (data:image png/jpeg/webp), nunca endereço.
    images: string[];
    created_at: string | null;
}

// O que o assistente quer fazer e espera Aprovar ou Negar.
export interface PendingAction {
    kind: "provider" | "source";
    description: string;
    name: string | null;
    expires_at: string;
    // Falso quando o molde do provedor só sabe negar este pedido.
    can_approve: boolean;
}

export interface ConversationDetail extends ConversationSummary {
    messages: MessageItem[];
    pending_action: PendingAction | null;
}

export interface AskRequest {
    question: string;
    conversation_id: number | null;
}

export interface AskResult {
    conversation: ConversationSummary;
    message: MessageItem;
    status: "answered" | "awaiting_approval";
    pending_action: PendingAction | null;
}

export interface DecisionRequest {
    approve: boolean;
}

// Agente no filtro da auditoria: só id e nome.
export interface AuditAssistantOption {
    id: number;
    name: string;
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
