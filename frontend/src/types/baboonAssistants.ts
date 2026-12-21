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

// conversa: responde nos agentes. embeddings: transforma texto em vetores
// para a busca por significado das bases de conhecimento.
export type ProviderPurpose = "conversa" | "embeddings" | "documentos";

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
    // Modelos que os agentes podem escolher. Ausente mantém a lista salva.
    model_options?: string[] | null;
    // Ausente mantém o uso salvo (novo: conversa).
    purpose?: ProviderPurpose | null;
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
    // Modelos que os agentes podem escolher ([] = só o do provedor).
    model_options: string[];
    purpose: ProviderPurpose;
}

// Provedor reserva do agente. Modelo null = o do provedor.
export interface FallbackProvider {
    provider_id: number;
    model: string | null;
}

// Modelo devolvido pelo provedor em "Buscar modelos".
export interface ProviderModelOption {
    id: string;
    name: string;
}

export interface ProviderTemplatePreset {
    id: string;
    name: string;
    base_url: string;
    template: ProviderTemplate;
    purpose: ProviderPurpose;
}

export interface ActionResult {
    status: "success";
    message: string;
}

// Vazio quando a chamada de teste não foi medida.
export interface ProviderTestResult extends ActionResult {
    model_requested: string | null;
    model_used: string | null;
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
    // Se esta pessoa pode editar, testar, enviar versão e excluir.
    can_edit: boolean;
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
    // Etapa com detalhes do erro guardados na máquina, quando a função falhou.
    error_step_id: number | null;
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

// Filtro de conteúdo feito por código, sem depender da IA.
export type ContentFilterMask = "cpf" | "email" | "cartao";

// Padrão da empresa (Configurações): vale para todos os agentes.
export interface ContentFilterCompany {
    blocked_terms: string[];
    mask: ContentFilterMask[];
}

// Regras do agente: somam às da empresa, nunca as desligam.
export interface ContentFilterAgent extends ContentFilterCompany {
    // Vazio = sem restrição de tema.
    topic_terms: string[];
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
    // Campos novos: ausentes mantêm o que está salvo.
    // Modelo do agente; null usa o do provedor.
    model?: string | null;
    // Criatividade de 0 a 2; null não manda nada ao provedor.
    creativity?: number | null;
    output_format?: OutputFormat | null;
    output_schema?: Record<string, unknown> | null;
    // Proteções; null volta ao padrão. Só quem gerencia muda.
    guardrails?: string | null;
    // Filtro do agente. Ausente mantém. Só quem gerencia muda.
    content_filter?: ContentFilterAgent | null;
    // Bases de conhecimento. Ausente (ou null) mantém; [] tira todas.
    knowledge_base_ids?: number[] | null;
    // Ferramentas de servidores MCP. Ausente (ou null) mantém; [] tira todas.
    mcp_servers?: McpToolLink[] | null;
    // Perfil. Ausente mantém.
    icon?: string | null;
    owner_user_id?: number | null;
    starter_prompts?: string[] | null;
    memory_mode?: MemoryMode | null;
    memory_turns?: number | null;
    fallback_model?: string | null;
    // Fixo estrito: só o modelo escolhido, sem reservas. Ausente mantém.
    strict_model?: boolean | null;
    // Caracteres de cada resultado de ferramenta. null não corta; ausente mantém.
    tool_result_max_chars?: number | null;
    // Caracteres das mensagens antigas. null: vale só a quantidade; ausente mantém.
    history_max_chars?: number | null;
    // Na ordem de uso. Ausente mantém; [] tira todos.
    fallback_providers?: FallbackProvider[];
    chat_files_mode?: ChatFilesMode | null;
    chat_files_base_id?: number | null;
}

export type MemoryMode = "none" | "turns" | "summary";
export type ChatFilesMode = "request" | "base";

export type OutputFormat = "text" | "json";

// Números do agente publicado (sem os testes do rascunho).
export interface AssistantStats {
    runs_today: number;
    // 0 a 1 nos últimos 7 dias; null sem dados.
    success_rate: number | null;
    avg_duration_ms: number | null;
}

// "all": espera todas as máquinas de IA; "any": entra com a primeira pronta.
export type PublishWait = "all" | "any";

export interface AssistantPublish {
    published: boolean;
    wait_for?: PublishWait | null;
}

export interface AssistantDeviceAdd {
    agent_id: string;
}

export interface AssistantDeviceStatus {
    agent_id: string;
    name: string;
    status: "pendente" | "instalando" | "pronta" | "falhou";
    error: string | null;
    // Online e aceitando trabalho agora.
    available: boolean;
    // false = deixou de ter Função IA ou foi excluída.
    is_ai: boolean;
}

// Máquinas da versão que está entrando no ar; sem ela, da publicada.
export interface AssistantDevicesStatus {
    live_version: number | null;
    pending_version: number | null;
    pending_mode: PublishWait | null;
    devices: AssistantDeviceStatus[];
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
    // Versão esperando as máquinas de IA ficarem prontas.
    pending_version: number | null;
    pending_mode: PublishWait | null;
    // O rascunho tem mudanças ainda não publicadas.
    draft_changed: boolean;
    // Número que a próxima publicação recebe.
    next_version: number;
    model: string | null;
    creativity: number | null;
    output_format: OutputFormat;
    output_schema: Record<string, unknown> | null;
    // null = proteções padrão (AdminCapabilities.default_guardrails).
    guardrails: string | null;
    content_filter: ContentFilterAgent;
    knowledge_base_ids: number[];
    mcp_servers: McpToolLink[];
    icon: string | null;
    // Responsável: informativo, não muda quem pode editar.
    owner_user_id: number | null;
    owner_name: string | null;
    starter_prompts: string[];
    memory_mode: MemoryMode;
    memory_turns: number | null;
    fallback_model: string | null;
    strict_model: boolean;
    tool_result_max_chars: number | null;
    history_max_chars: number | null;
    fallback_providers: FallbackProvider[];
    chat_files_mode: ChatFilesMode;
    chat_files_base_id: number | null;
    // Favorito de quem pede a lista.
    is_favorite: boolean;
    stats: AssistantStats;
}

// Versão publicada: cópia congelada do rascunho, sem a chave.
export interface AssistantReleaseItem {
    id: number;
    version_number: number;
    published_at: string | null;
    published_by_username: string | null;
    // É a versão que quem conversa usa agora.
    live: boolean;
    // Esperando as máquinas de IA para entrar no ar.
    pending: boolean;
    provider_name: string | null;
    model: string | null;
    instructions: string;
}

// Limites padrão das perguntas e os tetos.
// Maior arquivo e maior página que cada opção lê. null: vale só o campo.
export interface ReadingCeiling {
    location: PdfReaderLocation;
    reader: PdfReader;
    file_max_mb: number | null;
    site_max_mb: number | null;
}

export type PdfReaderLocation = "lion" | "cheetah";
export type PdfReader = "pypdf" | "pdfminer" | "pypdfium2" | "externo" | "proprio";

// Leitor de PDF que o dev enviou em ZIP.
export interface PdfReaderPackageItem {
    id: number;
    name: string;
    sha256: string;
    size_bytes: number;
    created_at: string;
    created_by: string;
    in_use: boolean;
    can_edit: boolean;
}

// Resultado do teste. O PDF usado não é guardado.
export interface PdfReaderPackageTest {
    ok: boolean;
    pages: number;
    preview: string;
    error: string | null;
    // Tipo do erro e "arquivo.py:linha" no código do cliente.
    error_detail: string | null;
}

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
    // Arquivos: Conhecimento, sites e anexos do chat.
    knowledge_max_file_mb: number;
    site_max_mb: number;
    site_timeout_seconds: number;
    site_max_redirects: number;
    attachment_types: string[];
    attachment_max_mb: number;
    attachment_max_files: number;
    attachment_expiry_days: number;
    attachment_text_max_chars: number;
    content_filter: ContentFilterCompany;
    // Onde arquivos e sites são lidos, e o leitor de PDF ("externo" usa o provedor).
    pdf_reader_location: PdfReaderLocation;
    pdf_reader: PdfReader;
    pdf_reader_provider_id: number | null;
    // "proprio": o leitor enviado em ZIP e quanto a leitura de um PDF pode demorar.
    pdf_reader_package_id: number | null;
    pdf_reader_timeout_seconds: number;
    reading_ceilings: ReadingCeiling[];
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
    knowledge_max_file_mb?: number | null;
    site_max_mb?: number | null;
    site_timeout_seconds?: number | null;
    site_max_redirects?: number | null;
    attachment_types?: string[] | null;
    attachment_max_mb?: number | null;
    attachment_max_files?: number | null;
    attachment_expiry_days?: number | null;
    attachment_text_max_chars?: number | null;
    content_filter?: ContentFilterCompany | null;
    // Leitura de PDF. Ausente mantém o salvo.
    pdf_reader_location?: PdfReaderLocation | null;
    pdf_reader?: PdfReader | null;
    pdf_reader_provider_id?: number | null;
    pdf_reader_package_id?: number | null;
    pdf_reader_timeout_seconds?: number | null;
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

// Usuário ativo que pode ser o responsável do agente.
export interface UserOption {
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
    // Proteções padrão, para mostrar e restaurar no editor.
    default_guardrails: string;
}

// Chaves das telas dos Agentes (qualquer permissão dos Agentes lê).
export interface UiFlags {
    new_screens: boolean;
}

export interface NewScreensSave {
    new_screens: boolean;
}

export interface FavoriteSave {
    favorite: boolean;
}

export type AssistantToolKind = "knowledge" | "source" | "mcp";

export interface AssistantToolGroup {
    kind: AssistantToolKind;
    // Nome do servidor MCP; null em Documentos e Fontes.
    name: string | null;
    icon: string | null;
    items: string[];
}

export interface AssistantPublicItem {
    id: number;
    name: string;
    description: string | null;
    icon: string | null;
    // Perguntas prontas da versão publicada.
    starter_prompts: string[];
    // Nomes das pastas, da raiz até a pasta do assistente.
    folder_path: string[];
    answered_by: AnsweredBy;
    // Tempo total da pergunta neste assistente, em segundos.
    answer_deadline_seconds: number;
    // Tipos de ferramenta da versão publicada. Lion antigo não manda.
    tool_kinds?: AssistantToolKind[];
    // Nomes do que está liberado para a pessoa. Lion antigo não manda.
    tool_groups?: AssistantToolGroup[];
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
    // Página de site citada: abre pelo endereço, não baixa.
    url?: string | null;
}

// Anexo que a pessoa enviou com a pergunta: só nome e estado.
export interface MessageAttachment {
    id: number;
    name: string;
    status: "pronto" | "sem_texto" | "vencido";
}

export interface MessageItem {
    id: number;
    role: "user" | "assistant";
    content: string;
    files: MessageFile[];
    notices: string[];
    // Só imagens embutidas (data:image png/jpeg/webp), nunca endereço.
    images: string[];
    attachments: MessageAttachment[];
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

// Última pergunta da conversa: estado, tempo e ferramentas usadas.
export interface ConversationRunSummary {
    status: AssistantRunStatus;
    started_at: string;
    duration_ms: number | null;
    tools: { kind: AssistantRunStepKind; name: string | null }[];
}

export interface ConversationDetail extends ConversationSummary {
    messages: MessageItem[];
    pending_action: PendingAction | null;
    last_run?: ConversationRunSummary | null;
}

export interface AskRequest {
    question: string;
    conversation_id: number | null;
    // Anexos esperando envio deste agente (de quem pergunta).
    attachment_ids?: number[] | null;
    // Identificador gerado pela tela para poder cancelar esta pergunta.
    run_key?: string | null;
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
    // Duração da pergunta; null em eventos antigos e nos outros eventos.
    duration_ms: number | null;
}

export interface AssistantAuditPage {
    items: AssistantAuditItem[];
    total: number;
    limit: number;
    offset: number;
}

// ------------------------------------------------------------
// Execuções dos agentes e ocupação das máquinas de IA
// ------------------------------------------------------------

export type AssistantRunStatus =
    | "na_fila"
    | "rodando"
    | "aguardando_aprovacao"
    | "concluida"
    | "falhou"
    | "cancelada"
    | "interrompida";
export type AssistantRunStepKind = "ia" | "fonte" | "conhecimento" | "aprovacao" | "mcp" | "leitor_pdf";
export type AssistantRunStepStatus =
    | "rodando"
    | "ok"
    | "falhou"
    | "cancelada"
    | "aguardando"
    | "aprovada"
    | "negada"
    | "interrompida";

// Uma pergunta a um agente. Nunca traz o texto da pergunta nem da resposta.
export interface AssistantRunItem {
    id: number;
    assistant_id: number | null;
    assistant_name: string | null;
    user_id: number | null;
    user_name: string | null;
    conversation_id: number | null;
    is_draft: boolean;
    status: AssistantRunStatus;
    error_code: string | null;
    error_message: string | null;
    cancel_requested: boolean;
    // Máquinas que a pergunta esperava quando estava na fila.
    queue_devices: string[];
    started_at: string;
    finished_at: string | null;
    duration_ms: number | null;
    // Quem perguntou ou quem gerencia, enquanto a pergunta não terminou.
    can_cancel: boolean;
}

export interface AssistantRunStep {
    id: number;
    position: number;
    kind: AssistantRunStepKind;
    name: string | null;
    agent_id: string | null;
    device_name: string | null;
    attempt: number | null;
    status: AssistantRunStepStatus;
    error_code: string | null;
    started_at: string;
    finished_at: string | null;
    duration_ms: number | null;
    has_error_detail: boolean;
}

export interface SourceErrorItem {
    when: string | null;
    operation: string | null;
    result: string | null;
    // Escrito pela Fonte: conteúdo não confiável, mostrar só como texto.
    text: string;
}

export interface SourceErrorDetail {
    step_id: number;
    device_name: string | null;
    items: SourceErrorItem[];
}

export interface AssistantRunDetail extends AssistantRunItem {
    steps: AssistantRunStep[];
    // Tokens e custo de cada chamada à IA nesta execução.
    usage?: AIRunUsage | null;
}

// ------------------------------------------------------------
// Uso da IA e preços. Valores decimais chegam como texto.
// ------------------------------------------------------------

export type AIUsageKind = "conversa" | "reserva" | "resumo" | "conserto_json" | "embeddings" | "teste_conexao";
export type AIUsageOrigin = "medido" | "estimado" | "desconhecido";

export interface AIPriceSave {
    provider_id: number;
    model: string;
    currency: string;
    input_per_million?: string | null;
    output_per_million?: string | null;
    cache_read_per_million?: string | null;
    cache_write_per_million?: string | null;
    valid_from?: string | null;
}

export interface AIPriceItem {
    id: number;
    provider_id: number | null;
    provider_name: string | null;
    model: string;
    version: number;
    currency: string;
    valid_from: string;
    created_at: string | null;
    current: boolean;
    input_per_million: string | null;
    output_per_million: string | null;
    cache_read_per_million: string | null;
    cache_write_per_million: string | null;
}

export interface AIBudgetEmail {
    enabled: boolean;
    to: string[];
    subject: string;
    body: string;
}

export interface AIBudgetSave {
    scope: "agent" | "folder" | "global";
    assistant_id?: number | null;
    folder_id?: number | null;
    period: "day" | "month";
    unit: "tokens" | "money";
    currency?: string | null;
    limit_value: string;
    email?: AIBudgetEmail;
}

export interface AIBudgetItem {
    id: number;
    scope: "agent" | "folder" | "global";
    assistant_id: number | null;
    folder_id: number | null;
    target_name: string | null;
    period: "day" | "month";
    unit: "tokens" | "money";
    currency: string | null;
    limit_value: string;
    spent: string;
    uncounted_calls: number;
    reached: boolean;
    // Vazio em to, subject e body para quem só consulta.
    email: AIBudgetEmail & { status: "sending" | "sent" | "partial" | "failed" | null };
}

export interface AIBudgetTarget {
    id: number;
    name: string;
}

export interface AIBudgetTargets {
    agents: AIBudgetTarget[];
    folders: AIBudgetTarget[];
    email_ready: boolean;
}

export interface AIUsageTokens {
    calls: number;
    input_tokens: number;
    input_uncached_tokens: number;
    cache_read_tokens: number;
    cache_write_tokens: number;
    output_tokens: number;
    reasoning_tokens: number;
}

export interface AIUsageCost {
    currency: string;
    amount: string;
}

export interface AIUsageTotals {
    calls: number;
    measured: AIUsageTokens;
    estimated: AIUsageTokens;
    unknown_calls: number;
    calls_without_cost: number;
    costs: AIUsageCost[];
}

export type AIUsageNoCostReason = "modelo_sem_preco" | "parte_sem_preco" | "tokens_desconhecidos";

export interface AIUsageInputParts {
    rules: number;
    instructions: number;
    tools: number;
    history: number;
    tool_results: number;
    attachments: number;
    message: number;
}

export interface AIUsageCall {
    id: number;
    kind: AIUsageKind;
    attempt: number | null;
    provider_name: string | null;
    model_requested: string | null;
    model_used: string | null;
    origin: AIUsageOrigin;
    input_tokens: number | null;
    input_uncached_tokens: number | null;
    cache_read_tokens: number | null;
    cache_write_tokens: number | null;
    output_tokens: number | null;
    reasoning_tokens: number | null;
    cost: string | null;
    currency: string | null;
    no_cost_reason: AIUsageNoCostReason | null;
    input_parts: AIUsageInputParts | null;
    // Otimizações ligadas, como "resultado=20000". null: nenhuma.
    strategy: string | null;
    created_at: string;
}

export interface AIRunUsage {
    cost_visible: boolean;
    calls: AIUsageCall[];
    totals: AIUsageTotals;
}

export interface AIUsageGroup {
    assistant_id: number | null;
    assistant_name: string | null;
    provider_name: string | null;
    model: string | null;
    totals: AIUsageTotals;
}

export interface AIUsageSummary {
    days: number;
    start: string;
    end: string;
    totals: AIUsageTotals;
    groups: AIUsageGroup[];
}

export interface AssistantRunPage {
    items: AssistantRunItem[];
    total: number;
    limit: number;
    offset: number;
}

// Pela chave gerada no chat ou pelo número (tela Execuções).
export interface AssistantRunCancel {
    run_key?: string | null;
    run_id?: number | null;
}

// Máquina com Função IA ou RPA e IA que não foi removida.
export interface DeviceOccupancyItem {
    agent_id: string;
    name: string;
    workload_role: string;
    accepting_work: boolean;
    maintenance_reason: string | null;
    // Perguntas rodando agora e o limite da máquina.
    running: number;
    limit: number;
    // Perguntas esperando uma vaga nesta máquina.
    waiting: number;
    // Robô rodando nela agora, quando há um.
    robot_name: string | null;
}

// ------------------------------------------------------------
// Conhecimento (bases de documentos) e anexos do chat
// ------------------------------------------------------------

export type KnowledgeLevel = "ler" | "contribuir" | "promover";
export type KnowledgeDocumentState = "pendente" | "processando" | "pronta" | "falha" | "revogada";
// Vetores de um documento (busca por significado). "desligada": a base não busca por significado.
export type KnowledgeVectorState = "desligada" | "pendente" | "processando" | "pronta" | "falha";
export type ChatAttachmentStatus = "pronto" | "sem_texto" | "vencido";

export interface KnowledgeRole {
    role_id: number;
    level: KnowledgeLevel;
}

export interface KnowledgeBaseSave {
    name: string;
    description?: string | null;
    // Ausente: padrão ao criar, valor atual ao editar.
    chunk_size?: number | null;
    chunk_overlap?: number | null;
    top_k?: number | null;
    roles: KnowledgeRole[];
    // Busca por significado. Ausente mantém como está.
    semantic_enabled?: boolean | null;
    embedding_provider_id?: number | null;
    embedding_model?: string | null;
    vector_store_id?: number | null;
}

export type VectorStoreKind = 'lion' | 'postgres' | 'http'

export interface VectorStoreOption {
  id: number
  name: string
  kind: VectorStoreKind
  // Se o banco pode ser usado agora e, se não, o motivo (sem segredo).
  available: boolean
  unavailable_reason: string | null
}

export type VectorStoreCallVia = 'lion' | 'maquinas_ia'

// Cadastro de banco de vetores. O do Lion só aceita trocar o nome.
export interface VectorStoreSave {
  name: string
  // Ausente na edição mantém o tipo atual.
  kind?: 'postgres' | 'http' | null
  // postgres: postgresql://usuario@servidor:5432/banco, sem senha.
  base_url?: string | null
  template?: Record<string, unknown> | null
  // Senha (postgres) ou chave (http). Vazio na edição mantém a atual.
  api_key?: string | null
  key_source?: 'typed' | 'credential' | null
  vault_credential_id?: number | null
  vault_field_name?: string | null
  key_in_url?: boolean
  // Obrigatória ("CHAVE NO ENDEREÇO") só ao ligar key_in_url.
  confirmation?: string | null
  // http: quem chama o serviço. postgres sempre é chamado pelo Lion.
  call_via?: VectorStoreCallVia | null
}

export interface VectorStoreItem {
  id: number
  name: string
  kind: VectorStoreKind
  // Nunca o endereço do banco do Lion.
  base_url: string | null
  template: Record<string, unknown> | null
  has_api_key: boolean
  vault_credential_id: number | null
  vault_credential_name: string | null
  vault_field_name: string | null
  key_in_url: boolean
  call_via: VectorStoreCallVia
  available: boolean
  unavailable_reason: string | null
  // Bases que guardam vetores neste banco.
  bases: string[]
  updated_at: string | null
}

export interface VectorStoreTemplatePreset {
  id: string
  name: string
  base_url: string
  template: Record<string, unknown>
}

export interface EmbeddingProviderOption {
  id: number
  name: string
  model: string
  model_options: string[]
}

export interface KnowledgeSemanticOptions {
  providers: EmbeddingProviderOption[]
  vector_stores: VectorStoreOption[]
}

export interface KnowledgeBaseItem {
    id: number;
    name: string;
    description: string | null;
    chunk_size: number;
    chunk_overlap: number;
    top_k: number;
    roles: KnowledgeRole[];
    my_level: KnowledgeLevel | null;
    // Documentos por estado.
    documents: Partial<Record<KnowledgeDocumentState, number>>;
    used_by: string[];
    updated_at: string | null;
    semantic_enabled: boolean;
    embedding_provider_id: number | null;
    embedding_provider_name: string | null;
    embedding_model: string | null;
    vector_store_id: number | null;
    vector_store_name: string | null;
    vector_generation: number;
    // Documentos por estado dos vetores.
    vectors: Partial<Record<KnowledgeVectorState, number>>;
}

export interface KnowledgeSiteAdd {
    url: string;
}

export interface KnowledgeDocumentItem {
    id: number;
    base_id: number;
    kind: "arquivo" | "site";
    title: string;
    url: string | null;
    content_type: string | null;
    size_bytes: number;
    status: KnowledgeDocumentState;
    status_detail: string | null;
    chunk_count: number;
    processed_at: string | null;
    created_at: string | null;
    vector_status: KnowledgeVectorState;
    vector_detail: string | null;
}

export interface ChatAttachmentItem {
    id: number;
    name: string;
    type: string;
    size_bytes: number;
    status: ChatAttachmentStatus;
    expires_at: string | null;
    created_at: string | null;
}

export interface AttachmentIncorporate {
    base_id: number;
}

export interface AffectedAgent {
    id: number;
    name: string;
    reasons: string[];
}

// ------------------------------------------------------------
// Servidores MCP de fora
// ------------------------------------------------------------

export type McpTransport = "stdio" | "http";
// none: sem login; vault: token ou variáveis do Vault; client_credentials:
// app da empresa; oauth_user: cada pessoa entra com a própria conta.
export type McpAuthMode = "none" | "vault" | "client_credentials" | "oauth_user";
// off: desligada; read: pode usar; act: pede aprovação (padrão).
export type McpToolPolicy = "off" | "read" | "act";

export interface McpToolLink {
    server_id: number;
    tools: string[];
}

// Cadastro. Segredos ficam só no Vault: aqui vão nomes de campos.
export interface McpServerSave {
    name: string;
    description?: string | null;
    transport: McpTransport;
    command?: string | null;
    args?: string[];
    env?: Record<string, string>;
    url?: string | null;
    headers?: Record<string, string>;
    auth_mode?: McpAuthMode;
    auth?: Record<string, unknown>;
    vault_credential_id?: number | null;
    // Variável de ambiente -> campo da credencial do Vault.
    secret_env?: Record<string, string>;
    timeout_seconds?: number;
    // null mantém a atual; "" deixa o Lion escolher.
    protocol_version?: string | null;
    device_ids?: string[];
    // null mantém as escolhas atuais.
    tool_policies?: Record<string, McpToolPolicy> | null;
}

export interface McpToolItem {
    name: string;
    title: string | null;
    description: string;
    input_schema: Record<string, unknown> | null;
    // Dicas do próprio servidor: só informam, não decidem.
    annotations: Record<string, unknown>;
    policy: McpToolPolicy;
}

// Para escolher no agente: sem comando, URL, cabeçalhos nem login.
export interface McpServerOption {
    id: number;
    name: string;
    description: string | null;
    transport: McpTransport;
    auth_mode: McpAuthMode;
    tools: McpToolItem[];
}

export interface McpAgentRef {
    id: number;
    name: string;
}

export interface McpServerItem {
    id: number;
    name: string;
    description: string | null;
    transport: McpTransport;
    command: string | null;
    args: string[];
    env: Record<string, string>;
    url: string | null;
    headers: Record<string, string>;
    auth_mode: McpAuthMode;
    auth: Record<string, unknown>;
    vault_credential_id: number | null;
    vault_credential_name: string | null;
    secret_env: Record<string, string>;
    timeout_seconds: number;
    protocol_version: string | null;
    /** data:image que o próprio servidor mandou no último teste; null usa o ícone genérico. */
    icon?: string | null;
    device_ids: string[];
    tools: McpToolItem[];
    tools_updated_at: string | null;
    used_by: McpAgentRef[];
    updated_at: string | null;
    can_edit: boolean;
}

export interface McpTestRequest {
    agent_id?: string | null;
}

export interface McpTestResult {
    ok: boolean;
    machine: string | null;
    message: string;
    tools_count: number;
    protocol_version: string | null;
}

export interface McpDiscoverRequest {
    url: string;
    agent_id?: string | null;
}

export interface McpDiscoverResult {
    ok: boolean;
    message: string | null;
    authorization_endpoint: string | null;
    token_endpoint: string | null;
    registration_endpoint: string | null;
    scopes_supported: string[] | null;
    resource: string | null;
    pkce_s256: boolean | null;
}

// Conta da pessoa num servidor com login por pessoa. Nunca traz token.
export interface McpConnection {
    server_id: number;
    name: string;
    connected: boolean;
    expires_at: string | null;
}

export interface McpConnectRequest {
    redirect_uri: string;
}

export interface McpConnectStart {
    authorization_url: string;
}

export interface McpOauthComplete {
    state: string;
    code: string;
}

export interface McpOauthCompleteResult {
    server_id: number;
    name: string;
    connected: boolean;
}
