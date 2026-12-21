# ============================================================
# SCHEMAS - SAVANNAZ BABOON (ASSISTENTES)
# ============================================================
#
# Contratos HTTP dos Assistentes.
#
# IMPORTANTE:
#     - nenhuma resposta traz a chave de API do provedor; só
#       has_api_key;
#     - nenhuma resposta traz caminho de armazenamento ou a
#       referência interna de um arquivo de Fonte; o download
#       usa o id da referência.
# ============================================================

from datetime import datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


ProviderKind = Literal["anthropic", "openai_compatible"]
SourceMode = Literal["tools", "responder"]
# Quem escreve a resposta: a IA do Lion ou o código da Fonte.
AnsweredBy = Literal["lion_ai", "source_code"]


# ------------------------------------------------------------
# Provedores
# ------------------------------------------------------------

ProviderPurpose = Literal["conversa", "embeddings", "documentos"]


class ProviderSave(BaseModel):
    name: str = Field(..., min_length=1, max_length=80)
    model: str | None = Field(default=None, max_length=80)
    # Opcional na edição: vazio mantém a chave atual. Opcional quando o
    # provedor não pede chave (ex.: IA local).
    api_key: str | None = Field(default=None, max_length=400)
    # De onde vem a chave: digitada (api_key) ou de um campo de uma
    # credencial do Cofre. None mantém o que está salvo (pedido antigo).
    key_source: Literal["typed", "credential"] | None = None
    vault_credential_id: int | None = None
    vault_field_name: str | None = Field(default=None, max_length=1000)
    # Endereço base, ex.: https://api.anthropic.com/v1 ou
    # http://servidor-ia:11434/v1. O molde diz o caminho depois dele.
    base_url: str | None = Field(default=None, max_length=300)
    # Molde do provedor (baboon/provider_template.py). Validado no
    # servidor; até 256 KB.
    template: dict[str, Any] | None = None
    # Compatibilidade por uma versão: pedido antigo, sem molde, recebe o
    # molde pronto deste tipo. Com molde, é ignorado.
    kind: ProviderKind | None = None
    # Permite {chave} depois do "?" em pedido.caminho. Ligar exige
    # confirmation = "CHAVE NO ENDEREÇO" e fica na auditoria.
    key_in_url: bool = False
    confirmation: str | None = Field(default=None, max_length=40)
    # "Este provedor age" (computer use, por exemplo). None mantém o
    # que está salvo; só assistentes com "Pode agir" podem usá-lo.
    acts: bool | None = None
    # Modelos que os agentes podem escolher. None mantém a lista salva
    # (cliente antigo); [] limpa.
    model_options: list[str] | None = Field(default=None, max_length=200)
    # conversa: responde nos agentes; embeddings: transforma texto em
    # vetores para as bases. None mantém o uso salvo (novo: conversa).
    purpose: ProviderPurpose | None = None


class ProviderItem(BaseModel):
    id: int
    name: str
    # Só informativo (derivado do endereço); o comportamento vem do molde.
    kind: ProviderKind
    model: str
    base_url: str | None
    template: dict[str, Any]
    has_api_key: bool
    # Só o nome da credencial e do campo, e só para quem configura.
    vault_credential_id: int | None = None
    vault_credential_name: str | None = None
    vault_field_name: str | None = None
    # O que impede o provedor de funcionar agora (variável ou credencial
    # que sumiu, servidor trocado por variável). Só para quem configura.
    config_error: str | None = None
    key_in_url: bool
    acts: bool = False
    runs_in_cloud: bool
    updated_at: datetime | None
    # Modelos que os agentes podem escolher (só nomes, sem chave).
    model_options: list[str] = Field(default_factory=list)
    purpose: ProviderPurpose = "conversa"


class ProviderModelOption(BaseModel):
    """Modelo que o provedor diz ter (seção "modelos" do molde)."""

    id: str
    name: str


class ProviderTemplatePreset(BaseModel):
    id: str
    name: str
    base_url: str
    template: dict[str, Any]
    purpose: ProviderPurpose = "conversa"


class ActionResult(BaseModel):
    status: Literal["success"] = "success"
    message: str


class ProviderTestResult(ActionResult):
    """Teste de conexão. Sem medida da chamada, os dois campos ficam vazios."""

    model_requested: str | None = None
    # O nome que o provedor devolveu: é por ele que o preço é procurado.
    model_used: str | None = None


# ------------------------------------------------------------
# Fontes
# ------------------------------------------------------------

class SourceSave(BaseModel):
    name: str = Field(..., min_length=1, max_length=80)
    description: str | None = Field(default=None, max_length=500)
    config: dict[str, Any] = Field(default_factory=dict)
    vault_credential_id: int | None = None
    # Funções marcadas como "age"; o resto só lê. None mantém o que está salvo.
    acting_tools: list[str] | None = Field(default=None, max_length=200)


class SourceToolItem(BaseModel):
    name: str
    description: str


class SourceVersionItem(BaseModel):
    mode: SourceMode
    tools: list[SourceToolItem]
    can_download: bool
    id: int
    version_number: int
    sha256: str
    size_bytes: int
    original_filename: str
    notes: str | None
    published_at: datetime | None


class SourceItem(BaseModel):
    id: int
    name: str
    description: str | None
    config: dict[str, Any]
    vault_credential_id: int | None
    vault_credential_name: str | None
    current_version: SourceVersionItem | None
    acting_tools: list[str] = Field(default_factory=list)
    assistant_count: int
    updated_at: datetime | None
    # Se esta pessoa pode editar, testar, enviar versão e excluir.
    can_edit: bool = False


class SourceTestRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=4000)
    # Vazio: responder (se existir) ou a primeira função.
    function: str | None = Field(default=None, max_length=64)


class SourceTestExcerpt(BaseModel):
    text: str
    file: str


class SourceTestResult(BaseModel):
    ok: bool
    function: str | None = None
    error: str | None
    # Tipo do erro e linha dentro da Fonte; nunca a mensagem.
    error_detail: str | None
    # Etapa para "Ver detalhes do erro"; None quando não há o que buscar.
    error_step_id: int | None = None
    results: list[SourceTestExcerpt]
    # Texto livre devolvido pela função (ou a resposta, no modo responder).
    text: str | None = None
    # Nomes dos arquivos indicados no modo responder.
    files: list[str] = Field(default_factory=list)


class VaultCredentialOption(BaseModel):
    id: int
    name: str
    # Nomes dos campos. Nunca os valores.
    fields: list[str] = Field(default_factory=list)


class GlobalVariableOption(BaseModel):
    name: str
    hidden: bool


# ------------------------------------------------------------
# Assistentes (configuração)
# ------------------------------------------------------------

class McpToolLink(BaseModel):
    """Ferramentas de um servidor MCP que um agente usa."""

    server_id: int
    tools: list[str] = Field(default_factory=list, max_length=500)


# ------------------------------------------------------------
# Filtro de conteúdo (conferido por código, não pela IA)
# ------------------------------------------------------------

class ContentFilterCompany(BaseModel):
    """Padrão da empresa: vale para todos os agentes."""

    # A pergunta ou a resposta que cita um termo é recusada.
    blocked_terms: list[str] = Field(default_factory=list, max_length=200)
    # Dados escondidos antes da IA e antes de gravar.
    mask: list[Literal["cpf", "email", "cartao"]] = Field(default_factory=list, max_length=3)


class ContentFilterAgent(ContentFilterCompany):
    """Regras do agente, somadas às da empresa (nunca as desligam)."""

    # Com a lista preenchida, a pergunta precisa citar um destes termos.
    topic_terms: list[str] = Field(default_factory=list, max_length=200)


class FallbackProvider(BaseModel):
    """Provedor reserva. Sem modelo, vale o do provedor."""

    provider_id: int
    model: str | None = Field(default=None, max_length=200)


class AssistantSave(BaseModel):
    name: str = Field(..., min_length=1, max_length=80)
    description: str | None = Field(default=None, max_length=500)
    instructions: str = Field(default="", max_length=8000)
    provider_id: int | None = None
    folder_id: int | None = None
    role_ids: list[int] = Field(default_factory=list)
    source_ids: list[int] = Field(default_factory=list)
    # Exceções opcionais. Vazio usa as Configurações dos Assistentes.
    max_tool_calls: int | None = None
    answer_deadline_seconds: int | None = None
    # "Pode agir": None mantém. Ligar exige a permissão Agir e
    # confirmation = "PODE AGIR".
    can_act: bool | None = None
    confirmation: str | None = Field(default=None, max_length=40)
    # Máquinas de IA (agent_id) por onde o assistente roda. None mantém
    # as salvas (cliente antigo); [] tira todas. Nada vem marcado.
    ai_device_ids: list[str] | None = Field(default=None, max_length=500)
    # Versão (updated_at) que a pessoa abriu para editar. Se outra pessoa
    # alterou o agente depois, salvar dá 409 e nada é sobrescrito. None
    # (cliente antigo ou criação) salva como antes.
    expected_updated_at: datetime | None = None
    # Campos novos: quando não vêm (cliente antigo), o salvo é mantido.
    # Modelo do agente; vazio usa o do provedor.
    model: str | None = Field(default=None, max_length=200)
    # Criatividade (0 a 2); vazio não manda nada ao provedor.
    creativity: float | None = None
    # "text" (padrão) ou "json" conferido pelo esquema.
    output_format: Literal["text", "json"] | None = None
    output_schema: dict[str, Any] | None = None
    # Proteções (regras fixas). Vazio volta ao padrão. Só quem
    # gerencia muda.
    guardrails: str | None = Field(default=None, max_length=20000)
    # Filtro de conteúdo do agente. Não vir mantém; null tira as regras
    # do agente (as da empresa continuam). Só quem gerencia muda.
    content_filter: ContentFilterAgent | None = None
    # Bases de conhecimento do agente. Não vir (ou None) mantém; [] tira todas.
    knowledge_base_ids: list[int] | None = Field(default=None, max_length=200)
    # Ferramentas de servidores MCP. Não vir (ou None) mantém; [] tira todas.
    mcp_servers: list[McpToolLink] | None = Field(default=None, max_length=50)
    # Perfil. Não vir mantém; o serviço valida os valores.
    icon: str | None = Field(default=None, max_length=80)
    owner_user_id: int | None = None
    starter_prompts: list[str] | None = Field(default=None, max_length=50)
    memory_mode: str | None = Field(default=None, max_length=20)
    memory_turns: int | None = None
    fallback_model: str | None = Field(default=None, max_length=200)
    # Fixo estrito: só o modelo escolhido; reservas e troca do provedor ficam de fora.
    strict_model: bool | None = None
    # Caracteres de cada resultado de ferramenta que vão para a IA. null = sem corte.
    tool_result_max_chars: int | None = None
    history_max_chars: int | None = None
    # Provedores reserva na ordem. Não vir mantém; [] (ou null) tira todos.
    fallback_providers: list[FallbackProvider] | None = Field(default=None, max_length=20)
    chat_files_mode: str | None = Field(default=None, max_length=20)
    chat_files_base_id: int | None = None


class AssistantStats(BaseModel):
    """Números do agente publicado (sem os testes do rascunho)."""

    # Perguntas desde a meia-noite do fuso do SAVANNAZ.
    runs_today: int = 0
    # Respostas / (respostas + erros) nos últimos 7 dias; None sem dados.
    success_rate: float | None = None
    # Média das respostas com duração gravada, últimos 7 dias.
    avg_duration_ms: int | None = None


class AssistantPublish(BaseModel):
    published: bool
    # "all": no ar quando todas as máquinas estiverem prontas; "any": com a
    # primeira pronta. Sem o campo, entra na hora (como antes dele existir).
    wait_for: Literal["all", "any"] | None = None


class AssistantDeviceAdd(BaseModel):
    agent_id: str = Field(min_length=1, max_length=255)


class AssistantDeviceStatus(BaseModel):
    agent_id: str
    name: str
    status: Literal["pendente", "instalando", "pronta", "falhou"]
    error: str | None = None
    # Online e aceitando trabalho agora.
    available: bool
    # False: deixou de ter Função IA ou foi excluída.
    is_ai: bool


class AssistantDevicesStatus(BaseModel):
    """Máquinas da versão que está entrando no ar; sem ela, da publicada."""

    live_version: int | None
    pending_version: int | None
    pending_mode: Literal["all", "any"] | None
    devices: list[AssistantDeviceStatus]


class AssistantAdminItem(BaseModel):
    id: int
    name: str
    description: str | None
    instructions: str
    provider_id: int | None
    folder_id: int | None
    mode: SourceMode
    published: bool
    role_ids: list[int]
    source_ids: list[int]
    # Máquinas de IA escolhidas no rascunho.
    ai_device_ids: list[str] = Field(default_factory=list)
    # Publicado numa versão sem máquina de IA: não responde até alguém
    # escolher as máquinas e publicar de novo.
    live_without_ai_devices: bool = False
    max_tool_calls: int | None
    answer_deadline_seconds: int | None
    # Tempo total que vale hoje (exceção ou padrão, até o teto).
    effective_max_tool_calls: int
    effective_answer_deadline_seconds: int
    created_by_user_id: int | None
    updated_at: datetime | None
    can_edit: bool
    can_act: bool = False
    # Número da versão que quem conversa usa (None = nunca publicado).
    published_version: int | None = None
    # Versão esperando as máquinas de IA ficarem prontas.
    pending_version: int | None = None
    pending_mode: Literal["all", "any"] | None = None
    # O rascunho tem mudanças que ainda não foram publicadas.
    draft_changed: bool = False
    # Número que a próxima publicação recebe.
    next_version: int = 1
    model: str | None = None
    creativity: float | None = None
    output_format: Literal["text", "json"] = "text"
    output_schema: dict[str, Any] | None = None
    # None = proteções padrão (AdminCapabilities.default_guardrails).
    guardrails: str | None = None
    content_filter: ContentFilterAgent = Field(default_factory=ContentFilterAgent)
    knowledge_base_ids: list[int] = Field(default_factory=list)
    mcp_servers: list[McpToolLink] = Field(default_factory=list)
    icon: str | None = None
    # Responsável: informativo, não muda quem pode editar.
    owner_user_id: int | None = None
    owner_name: str | None = None
    starter_prompts: list[str] = Field(default_factory=list)
    memory_mode: Literal["none", "turns", "summary"] = "turns"
    memory_turns: int | None = None
    fallback_model: str | None = None
    strict_model: bool = False
    tool_result_max_chars: int | None = None
    history_max_chars: int | None = None
    fallback_providers: list[FallbackProvider] = Field(default_factory=list)
    chat_files_mode: Literal["request", "base"] = "request"
    chat_files_base_id: int | None = None
    # Favorito de quem pediu a lista.
    is_favorite: bool = False
    stats: AssistantStats = Field(default_factory=AssistantStats)


class AssistantReleaseItem(BaseModel):
    """Versão publicada: cópia congelada do rascunho, sem a chave."""

    id: int
    version_number: int
    published_at: datetime | None
    published_by_username: str | None
    # É a versão que quem conversa usa agora.
    live: bool
    # Esperando as máquinas de IA para entrar no ar.
    pending: bool = False
    provider_name: str | None
    model: str | None
    instructions: str


# ------------------------------------------------------------
# Configurações (limites padrão e tetos)
# ------------------------------------------------------------

class ReadingCeiling(BaseModel):
    """Teto de uma opção de leitura. None: vale só o campo da tela."""

    location: Literal["lion", "cheetah"]
    reader: str
    file_max_mb: int | None
    site_max_mb: int | None


class AssistantSettings(BaseModel):
    max_tool_calls: int
    call_timeout_seconds: int
    answer_deadline_seconds: int
    max_response_mb: int
    questions_per_minute: int
    ceiling_tool_calls: int
    ceiling_deadline_seconds: int
    ceiling_response_mb: int
    source_tool_timeout_seconds: int
    source_answer_timeout_seconds: int
    source_download_timeout_seconds: int
    # Arquivos: Conhecimento, sites e anexos do chat.
    knowledge_max_file_mb: int
    site_max_mb: int
    site_timeout_seconds: int
    site_max_redirects: int
    attachment_types: list[str]
    attachment_max_mb: int
    attachment_max_files: int
    attachment_expiry_days: int
    attachment_text_max_chars: int
    content_filter: ContentFilterCompany = Field(default_factory=ContentFilterCompany)
    # Onde os arquivos e sites são lidos, e o leitor de PDF ("externo" usa o provedor).
    pdf_reader_location: Literal["lion", "cheetah"]
    pdf_reader: Literal["pypdf", "pdfminer", "pypdfium2", "externo", "proprio"] = "pypdf"
    pdf_reader_provider_id: int | None = None
    # "proprio": o leitor enviado em ZIP e quanto ele pode demorar por PDF.
    pdf_reader_package_id: int | None = None
    pdf_reader_timeout_seconds: int = 300
    # Para a tela avisar o limite que vale de verdade em cada opção.
    reading_ceilings: list[ReadingCeiling]
    updated_at: datetime | None


class PdfReaderPackageItem(BaseModel):
    """Leitor de PDF próprio, enviado em ZIP."""

    id: int
    name: str
    sha256: str
    size_bytes: int
    created_at: datetime
    created_by: str
    in_use: bool
    # Se esta pessoa pode testar e excluir.
    can_edit: bool = False


class PdfReaderPackageTest(BaseModel):
    """Resultado do teste. O PDF usado não é guardado."""

    ok: bool
    pages: int
    preview: str
    error: str | None
    # Tipo do erro e "arquivo.py:linha" no código do cliente.
    error_detail: str | None


class AssistantSettingsSave(BaseModel):
    max_tool_calls: int
    call_timeout_seconds: int
    answer_deadline_seconds: int
    max_response_mb: int
    questions_per_minute: int
    ceiling_tool_calls: int
    ceiling_deadline_seconds: int
    ceiling_response_mb: int
    # Sem estes campos (cliente antigo), valem os valores salvos.
    source_tool_timeout_seconds: int | None = None
    source_answer_timeout_seconds: int | None = None
    source_download_timeout_seconds: int | None = None
    knowledge_max_file_mb: int | None = None
    site_max_mb: int | None = None
    site_timeout_seconds: int | None = None
    site_max_redirects: int | None = None
    attachment_types: list[str] | None = None
    attachment_max_mb: int | None = None
    attachment_max_files: int | None = None
    attachment_expiry_days: int | None = None
    attachment_text_max_chars: int | None = None
    # Filtro de conteúdo da empresa. Não vir (cliente antigo) mantém o salvo.
    content_filter: ContentFilterCompany | None = None
    # Leitura de PDF. Não vir (cliente antigo) mantém o salvo.
    pdf_reader_location: str | None = Field(default=None, max_length=20)
    pdf_reader: str | None = Field(default=None, max_length=20)
    pdf_reader_provider_id: int | None = None
    pdf_reader_package_id: int | None = None
    pdf_reader_timeout_seconds: int | None = None
    # Obrigatória ("ALTERAR LIMITES") só quando um teto muda.
    confirmation: str | None = Field(default=None, max_length=40)


class FolderSave(BaseModel):
    name: str = Field(..., min_length=1, max_length=80)
    parent_id: int | None = None


class FolderItem(BaseModel):
    id: int
    name: str
    parent_id: int | None
    updated_at: datetime | None


class RoleOption(BaseModel):
    id: int
    name: str


class UserOption(BaseModel):
    id: int
    name: str


class AiDeviceOption(BaseModel):
    """Device com Função IA ou RPA e IA para escolher no assistente.
    Sem endereço, certificado ou token."""

    agent_id: str
    name: str
    workload_role: Literal["ai", "rpa_ai"]
    # Online e aceitando trabalho agora.
    available: bool


class AdminCapabilities(BaseModel):
    can_create: bool
    can_manage: bool
    # Pode ligar "Pode agir" num assistente.
    can_act: bool = False
    # Texto das proteções padrão, para mostrar e restaurar no editor.
    default_guardrails: str = ""


class UiFlags(BaseModel):
    # "Telas novas de Agentes": desligada por padrão.
    new_screens: bool = False


class NewScreensSave(BaseModel):
    new_screens: bool


class FavoriteSave(BaseModel):
    favorite: bool


# ------------------------------------------------------------
# Conversa
# ------------------------------------------------------------

class AssistantToolGroup(BaseModel):
    """Um grupo do botão Ferramentas: Documentos, Fontes ou um servidor MCP."""

    kind: Literal["knowledge", "source", "mcp"]
    # Nome do servidor MCP; None em Documentos e Fontes.
    name: str | None = None
    # Ícone conferido que o servidor MCP mandou (data:image).
    icon: str | None = None
    items: list[str]


class AssistantPublicItem(BaseModel):
    id: int
    name: str
    description: str | None
    icon: str | None = None
    # Perguntas prontas da versão publicada.
    starter_prompts: list[str] = Field(default_factory=list)
    # Nomes das pastas, da raiz até a pasta do assistente.
    folder_path: list[str] = Field(default_factory=list)
    answered_by: AnsweredBy = "lion_ai"
    # Tempo total da pergunta neste assistente, em segundos.
    answer_deadline_seconds: int = 150
    # Tipos de ferramenta da versão publicada.
    tool_kinds: list[Literal["knowledge", "source", "mcp"]] = Field(default_factory=list)
    # Nomes do que está liberado hoje para esta pessoa, sem ids nem endereços.
    tool_groups: list[AssistantToolGroup] = Field(default_factory=list)


class ConversationSummary(BaseModel):
    id: int
    assistant_id: int
    title: str
    updated_at: datetime | None


class ConversationRename(BaseModel):
    title: str = Field(..., min_length=1, max_length=120)


class MessageFile(BaseModel):
    id: int
    name: str
    # Documento de site citado: abre pelo endereço (não há arquivo para baixar).
    url: str | None = None


class MessageAttachment(BaseModel):
    """Anexo que a pessoa enviou com a pergunta: só nome e estado."""

    id: int
    name: str
    status: Literal["pronto", "sem_texto", "vencido"]


class MessageItem(BaseModel):
    id: int
    role: Literal["user", "assistant"]
    content: str
    files: list[MessageFile]
    notices: list[str]
    # Só imagens embutidas (data:image png/jpeg/webp), nunca endereço.
    images: list[str] = Field(default_factory=list)
    attachments: list[MessageAttachment] = Field(default_factory=list)
    created_at: datetime | None


class PendingAction(BaseModel):
    """O que o assistente quer fazer e espera Aprovar ou Negar."""

    kind: Literal["provider", "source"]
    description: str
    # Função da Fonte (kind = "source").
    name: str | None = None
    expires_at: datetime
    # Falso quando o molde do provedor só sabe negar este pedido.
    can_approve: bool = True


AssistantRunStatus = Literal[
    "na_fila", "rodando", "aguardando_aprovacao", "concluida", "falhou", "cancelada", "interrompida",
]
AssistantRunStepKind = Literal["ia", "fonte", "conhecimento", "aprovacao", "mcp", "leitor_pdf"]


class ConversationRunTool(BaseModel):
    kind: AssistantRunStepKind
    name: str | None = None


class ConversationRunSummary(BaseModel):
    """Última execução da conversa: sem máquina, erro técnico nem ids."""

    status: AssistantRunStatus
    started_at: datetime
    duration_ms: int | None = None
    tools: list[ConversationRunTool] = Field(default_factory=list)


class ConversationDetail(ConversationSummary):
    messages: list[MessageItem]
    pending_action: PendingAction | None = None
    last_run: ConversationRunSummary | None = None


class AskRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=4000)
    conversation_id: int | None = None
    # Anexos esperando envio (do mesmo agente e de quem pergunta).
    attachment_ids: list[int] | None = Field(default=None, max_length=50)
    # Identificador que a tela gera para poder cancelar esta pergunta.
    run_key: str | None = Field(default=None, max_length=36)


# ============================================================
# CONHECIMENTO E ANEXOS DO CHAT
# ============================================================

KnowledgeLevel = Literal["ler", "contribuir", "promover"]
KnowledgeDocumentState = Literal["pendente", "processando", "pronta", "falha", "revogada"]
KnowledgeVectorState = Literal["desligada", "pendente", "processando", "pronta", "falha"]


class KnowledgeRole(BaseModel):
    role_id: int
    level: KnowledgeLevel


class KnowledgeBaseSave(BaseModel):
    name: str = Field(..., max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    # Ausente: padrão ao criar, valor atual ao editar.
    chunk_size: int | None = None
    chunk_overlap: int | None = None
    top_k: int | None = None
    roles: list[KnowledgeRole] = Field(default_factory=list, max_length=500)
    # Busca por significado. None mantém como está; ligar exige provedor
    # de embeddings, modelo e banco de vetores.
    semantic_enabled: bool | None = None
    embedding_provider_id: int | None = None
    embedding_model: str | None = Field(default=None, max_length=80)
    vector_store_id: int | None = None


VectorStoreKind = Literal["lion", "postgres", "http"]


class VectorStoreOption(BaseModel):
    id: int
    name: str
    kind: VectorStoreKind
    # Se o banco pode ser usado agora e, se não, o motivo (sem segredo).
    available: bool = True
    unavailable_reason: str | None = None


VectorStoreCallVia = Literal["lion", "maquinas_ia"]


class VectorStoreSave(BaseModel):
    """Cadastro de banco de vetores. O do Lion só aceita trocar o nome."""

    name: str = Field(..., min_length=1, max_length=80)
    # postgres ou http; vazio na edição mantém o tipo atual.
    kind: Literal["postgres", "http"] | None = None
    # postgres: postgresql://usuario@servidor:5432/banco, sem senha.
    # http: endereço base do serviço; o molde diz o caminho.
    base_url: str | None = Field(default=None, max_length=300)
    template: dict[str, Any] | None = None
    # Senha (postgres) ou chave (http). Vazio na edição mantém a atual.
    api_key: str | None = Field(default=None, max_length=400)
    key_source: Literal["typed", "credential"] | None = None
    vault_credential_id: int | None = None
    vault_field_name: str | None = Field(default=None, max_length=1000)
    key_in_url: bool = False
    confirmation: str | None = Field(default=None, max_length=40)
    # http: quem chama o serviço. postgres sempre é chamado pelo Lion.
    call_via: VectorStoreCallVia | None = None


class VectorStoreItem(BaseModel):
    id: int
    name: str
    kind: VectorStoreKind
    # Nunca o endereço do banco do Lion: ele vem só da configuração do servidor.
    base_url: str | None = None
    template: dict[str, Any] | None = None
    has_api_key: bool
    vault_credential_id: int | None = None
    vault_credential_name: str | None = None
    vault_field_name: str | None = None
    key_in_url: bool = False
    call_via: VectorStoreCallVia
    available: bool
    unavailable_reason: str | None = None
    # Nomes das bases que guardam vetores aqui.
    bases: list[str] = Field(default_factory=list)
    updated_at: datetime | None = None


# ------------------------------------------------------------
# SERVIDORES MCP DE FORA
# ------------------------------------------------------------

McpTransport = Literal["stdio", "http"]
McpAuthMode = Literal["none", "vault", "client_credentials", "oauth_user"]
McpToolPolicy = Literal["off", "read", "act"]


class McpServerSave(BaseModel):
    """Cadastro de servidor MCP. Segredos ficam só no Vault."""

    name: str = Field(..., min_length=1, max_length=80)
    description: str | None = Field(default=None, max_length=500)
    transport: McpTransport
    command: str | None = Field(default=None, max_length=300)
    args: list[str] = Field(default_factory=list, max_length=100)
    env: dict[str, str] = Field(default_factory=dict)
    url: str | None = Field(default=None, max_length=500)
    headers: dict[str, str] = Field(default_factory=dict)
    auth_mode: McpAuthMode = "none"
    auth: dict[str, Any] = Field(default_factory=dict)
    vault_credential_id: int | None = None
    secret_env: dict[str, str] = Field(default_factory=dict)
    timeout_seconds: int = 60
    # None mantém a atual; "" deixa o Lion escolher a versão.
    protocol_version: str | None = Field(default=None, max_length=20)
    device_ids: list[str] = Field(default_factory=list, max_length=200)
    # None mantém as escolhas atuais.
    tool_policies: dict[str, McpToolPolicy] | None = None


class McpToolItem(BaseModel):
    name: str
    title: str | None = None
    description: str = ""
    input_schema: dict[str, Any] | None = None
    # Dicas do servidor (readOnlyHint, destructiveHint...): só informam.
    annotations: dict[str, Any] = Field(default_factory=dict)
    policy: McpToolPolicy = "act"


class McpServerOption(BaseModel):
    """Servidor para escolher no agente: sem comando, URL, cabeçalhos nem login."""

    id: int
    name: str
    description: str | None = None
    transport: McpTransport
    auth_mode: McpAuthMode
    tools: list[McpToolItem] = Field(default_factory=list)


class McpAgentRef(BaseModel):
    id: int
    name: str


class McpServerItem(BaseModel):
    id: int
    name: str
    description: str | None = None
    transport: McpTransport
    command: str | None = None
    args: list[str] = Field(default_factory=list)
    env: dict[str, str] = Field(default_factory=dict)
    url: str | None = None
    headers: dict[str, str] = Field(default_factory=dict)
    auth_mode: McpAuthMode
    auth: dict[str, Any] = Field(default_factory=dict)
    vault_credential_id: int | None = None
    vault_credential_name: str | None = None
    secret_env: dict[str, str] = Field(default_factory=dict)
    timeout_seconds: int
    protocol_version: str | None = None
    # Ícone que o próprio servidor mandou no último teste (data:image), já conferido.
    icon: str | None = None
    device_ids: list[str] = Field(default_factory=list)
    tools: list[McpToolItem] = Field(default_factory=list)
    tools_updated_at: datetime | None = None
    used_by: list[McpAgentRef] = Field(default_factory=list)
    updated_at: datetime | None = None
    # Se esta pessoa pode editar, testar e excluir.
    can_edit: bool = False


class McpTestRequest(BaseModel):
    agent_id: str | None = Field(default=None, max_length=120)


class McpTestResult(BaseModel):
    ok: bool
    machine: str | None = None
    message: str
    tools_count: int = 0
    protocol_version: str | None = None


class McpDiscoverRequest(BaseModel):
    url: str = Field(..., min_length=1, max_length=500)
    agent_id: str | None = Field(default=None, max_length=120)


class McpDiscoverResult(BaseModel):
    ok: bool
    message: str | None = None
    authorization_endpoint: str | None = None
    token_endpoint: str | None = None
    registration_endpoint: str | None = None
    scopes_supported: list[str] | None = None
    resource: str | None = None
    pkce_s256: bool | None = None


class McpConnection(BaseModel):
    """Conta da pessoa num servidor com login por pessoa. Nunca leva token."""

    server_id: int
    name: str
    connected: bool
    expires_at: datetime | None = None


class McpConnectRequest(BaseModel):
    redirect_uri: str = Field(..., min_length=1, max_length=500)


class McpConnectStart(BaseModel):
    authorization_url: str


class McpOauthComplete(BaseModel):
    state: str = Field(..., min_length=1, max_length=200)
    code: str = Field(..., min_length=1, max_length=4000)


class McpOauthCompleteResult(BaseModel):
    server_id: int
    name: str
    connected: bool


class VectorStoreTemplatePreset(BaseModel):
    id: str
    name: str
    base_url: str
    template: dict[str, Any]


class EmbeddingProviderOption(BaseModel):
    id: int
    name: str
    model: str
    model_options: list[str] = Field(default_factory=list)


class KnowledgeSemanticOptions(BaseModel):
    """Escolhas da busca por significado na tela da base (sem chave, molde nem endereço)."""

    providers: list[EmbeddingProviderOption]
    vector_stores: list[VectorStoreOption]


class KnowledgeBaseItem(BaseModel):
    id: int
    name: str
    description: str | None = None
    chunk_size: int
    chunk_overlap: int
    top_k: int
    roles: list[KnowledgeRole] = Field(default_factory=list)
    # Nível de quem pediu; None não aparece (a lista só traz quem lê).
    my_level: KnowledgeLevel | None = None
    # Documentos por estado.
    documents: dict[str, int] = Field(default_factory=dict)
    used_by: list[str] = Field(default_factory=list)
    updated_at: str | None = None
    semantic_enabled: bool = False
    embedding_provider_id: int | None = None
    embedding_provider_name: str | None = None
    embedding_model: str | None = None
    vector_store_id: int | None = None
    vector_store_name: str | None = None
    vector_generation: int = 0
    # Documentos por estado dos vetores.
    vectors: dict[str, int] = Field(default_factory=dict)


class KnowledgeSiteAdd(BaseModel):
    url: str = Field(..., min_length=1, max_length=2000)


class KnowledgeDocumentItem(BaseModel):
    id: int
    base_id: int
    kind: Literal["arquivo", "site"]
    title: str
    url: str | None = None
    content_type: str | None = None
    size_bytes: int = 0
    status: KnowledgeDocumentState
    status_detail: str | None = None
    chunk_count: int = 0
    processed_at: str | None = None
    created_at: str | None = None
    vector_status: KnowledgeVectorState = "desligada"
    vector_detail: str | None = None


class ChatAttachmentItem(BaseModel):
    id: int
    name: str
    type: str
    size_bytes: int
    status: Literal["pronto", "sem_texto", "vencido"]
    expires_at: str | None = None
    created_at: str | None = None


class AttachmentIncorporate(BaseModel):
    base_id: int


class AffectedAgent(BaseModel):
    id: int
    name: str
    reasons: list[str] = Field(default_factory=list)


class AskResult(BaseModel):
    conversation: ConversationSummary
    message: MessageItem
    status: Literal["answered", "awaiting_approval"] = "answered"
    pending_action: PendingAction | None = None


class DecisionRequest(BaseModel):
    approve: bool


# ------------------------------------------------------------
# Auditoria
# ------------------------------------------------------------

# Resultados gravados na auditoria dos Assistentes (filtro da tela e do CSV).
AuditOutcome = Literal["allowed", "changed", "denied", "error", "approved", "canceled", "denied_auto", "expired"]


class AuditAssistantOption(BaseModel):
    """Agente para o filtro da auditoria: só id e nome."""

    id: int
    name: str


class AssistantAuditItem(BaseModel):
    id: int
    created_at: datetime
    event: str
    outcome: str
    actor_user_id: int | None
    actor_username: str | None
    assistant_id: int | None
    # Nome atual; None quando o assistente/fonte já foi excluído.
    assistant_name: str | None = None
    source_id: int | None
    source_name: str | None = None
    detail: str | None
    client_ip: str | None
    request_id: str | None
    # Duração da pergunta; None em eventos antigos e nos outros eventos.
    duration_ms: int | None = None


class AssistantAuditPage(BaseModel):
    items: list[AssistantAuditItem]
    total: int
    limit: int
    offset: int


# ============================================================
# EXECUÇÕES E OCUPAÇÃO DAS MÁQUINAS
# ============================================================

AssistantRunStepStatus = Literal[
    "rodando", "ok", "falhou", "cancelada", "aguardando", "aprovada", "negada", "interrompida",
]


# ============================================================
# USO DA IA E PREÇOS
# ============================================================

UsageKind = Literal["conversa", "reserva", "resumo", "conserto_json", "embeddings", "teste_conexao"]
UsageOrigin = Literal["medido", "estimado", "desconhecido"]
UsageNoCostReason = Literal["modelo_sem_preco", "parte_sem_preco", "tokens_desconhecidos"]


class AIPriceSave(BaseModel):
    """Nova versão do preço por milhão de tokens. Preço vazio fica sem custo, nunca 0."""

    provider_id: int
    model: str = Field(max_length=80)
    currency: str = Field(max_length=3)
    input_per_million: Decimal | str | None = None
    output_per_million: Decimal | str | None = None
    cache_read_per_million: Decimal | str | None = None
    cache_write_per_million: Decimal | str | None = None
    valid_from: datetime | None = None


class AIPriceItem(BaseModel):
    id: int
    provider_id: int | None
    provider_name: str | None
    model: str
    version: int
    currency: str
    valid_from: datetime
    created_at: datetime | None
    current: bool
    input_per_million: Decimal | None
    output_per_million: Decimal | None
    cache_read_per_million: Decimal | None
    cache_write_per_million: Decimal | None


BudgetScope = Literal["agent", "folder", "global"]
BudgetPeriod = Literal["day", "month"]
BudgetUnit = Literal["tokens", "money"]


class AIBudgetEmail(BaseModel):
    """E-mail do orçamento. Assunto e texto aceitam {{nome}}, {{gasto}}, {{limite}} e {{periodo}}."""

    enabled: bool = False
    to: list[str] = Field(default_factory=list, max_length=100)
    subject: str = Field(default="", max_length=1000)
    body: str = Field(default="", max_length=20000)


class AIBudgetEmailItem(AIBudgetEmail):
    # Envio do período de agora; vazio quando ainda não houve.
    status: Literal["sending", "sent", "partial", "failed"] | None


class AIBudgetSave(BaseModel):
    """Limite de tokens ou de dinheiro para avisar. Só o alvo do scope escolhido vale."""

    scope: BudgetScope
    assistant_id: int | None = None
    folder_id: int | None = None
    period: BudgetPeriod
    unit: BudgetUnit
    currency: str | None = Field(default=None, max_length=3)
    limit_value: Decimal | str
    # Ausente: o e-mail salvo não muda.
    email: AIBudgetEmail | None = None


class AIBudgetItem(BaseModel):
    """Orçamento com o que já foi gasto no período de agora."""

    id: int
    scope: BudgetScope
    assistant_id: int | None
    folder_id: int | None
    target_name: str | None
    period: BudgetPeriod
    unit: BudgetUnit
    currency: str | None
    limit_value: Decimal
    spent: Decimal
    # Chamadas do período sem custo nesta moeda ou sem medida de tokens.
    uncounted_calls: int
    reached: bool
    email: AIBudgetEmailItem


class AIBudgetTarget(BaseModel):
    id: int
    name: str


class AIBudgetTargets(BaseModel):
    agents: list[AIBudgetTarget]
    folders: list[AIBudgetTarget]
    # E-mail do Lion configurado e testado.
    email_ready: bool


class AIUsageTokens(BaseModel):
    calls: int
    input_tokens: int
    input_uncached_tokens: int
    cache_read_tokens: int
    cache_write_tokens: int
    output_tokens: int
    reasoning_tokens: int


class AIUsageCost(BaseModel):
    currency: str
    amount: Decimal


class AIUsageTotals(BaseModel):
    """Medido e estimado separados; desconhecido só conta a chamada."""

    calls: int
    measured: AIUsageTokens
    estimated: AIUsageTokens
    unknown_calls: int
    calls_without_cost: int
    costs: list[AIUsageCost]


class AIUsageInputParts(BaseModel):
    """Entrada de uma chamada por parte: estimada, somando input_tokens."""

    model_config = ConfigDict(extra="forbid")

    rules: int
    instructions: int
    tools: int
    history: int
    tool_results: int
    attachments: int
    message: int


class AIUsageCall(BaseModel):
    id: int
    kind: UsageKind
    attempt: int | None
    provider_name: str | None
    model_requested: str | None
    model_used: str | None
    origin: UsageOrigin
    input_tokens: int | None
    input_uncached_tokens: int | None
    cache_read_tokens: int | None
    cache_write_tokens: int | None
    output_tokens: int | None
    reasoning_tokens: int | None
    cost: Decimal | None
    currency: str | None
    no_cost_reason: UsageNoCostReason | None
    input_parts: AIUsageInputParts | None
    # Otimizações ligadas na chamada, como "resultado=20000". null = nenhuma.
    strategy: str | None
    created_at: datetime


class AIRunUsage(BaseModel):
    """Custo só para quem vê os preços ('AIConnections:view')."""

    cost_visible: bool
    calls: list[AIUsageCall]
    totals: AIUsageTotals


class AIUsageGroup(BaseModel):
    assistant_id: int | None
    assistant_name: str | None
    provider_name: str | None
    model: str | None
    totals: AIUsageTotals


class AIUsageSummary(BaseModel):
    days: int
    start: datetime
    end: datetime
    totals: AIUsageTotals
    groups: list[AIUsageGroup]


class AssistantRunItem(BaseModel):
    """Uma pergunta a um agente. Nunca traz o texto da pergunta nem da resposta."""

    id: int
    assistant_id: int | None
    assistant_name: str | None
    user_id: int | None
    user_name: str | None
    conversation_id: int | None
    is_draft: bool
    status: AssistantRunStatus
    error_code: str | None
    error_message: str | None
    cancel_requested: bool
    # Máquinas que a pergunta esperava quando estava na fila.
    queue_devices: list[str]
    started_at: datetime
    finished_at: datetime | None
    duration_ms: int | None
    # Quem perguntou ou quem gerencia, enquanto a pergunta não terminou.
    can_cancel: bool


class AssistantRunStep(BaseModel):
    id: int
    position: int
    kind: AssistantRunStepKind
    name: str | None
    agent_id: str | None
    device_name: str | None
    attempt: int | None
    status: AssistantRunStepStatus
    error_code: str | None
    started_at: datetime
    finished_at: datetime | None
    duration_ms: int | None
    # A máquina pode ter o texto do erro. Só quem gerencia consegue abrir.
    has_error_detail: bool


class SourceErrorItem(BaseModel):
    when: str | None
    operation: str | None
    result: str | None
    # Escrito pela Fonte: conteúdo não confiável, mostrar só como texto.
    text: str


class SourceErrorDetail(BaseModel):
    """Erros da Fonte neste pedido e nesta máquina."""

    step_id: int
    device_name: str | None
    items: list[SourceErrorItem]


class AssistantRunDetail(AssistantRunItem):
    steps: list[AssistantRunStep]
    # Tokens e custo de cada chamada à IA nesta execução.
    usage: AIRunUsage | None = None


class AssistantRunPage(BaseModel):
    items: list[AssistantRunItem]
    total: int
    limit: int
    offset: int


class AssistantRunCancel(BaseModel):
    """Pela chave que a tela gerou (no chat) ou pelo número (tela Execuções)."""

    run_key: str | None = Field(default=None, max_length=36)
    run_id: int | None = Field(default=None, ge=1)


class DeviceOccupancyItem(BaseModel):
    """Máquina com Função IA ou RPA e IA que não foi removida."""

    agent_id: str
    name: str
    workload_role: str
    accepting_work: bool
    maintenance_reason: str | None
    # Perguntas rodando agora e o limite da máquina.
    running: int
    limit: int
    # Perguntas esperando uma vaga nesta máquina.
    waiting: int
    # Robô rodando nela agora, quando há um.
    robot_name: str | None
