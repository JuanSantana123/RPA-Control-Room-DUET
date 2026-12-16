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
from typing import Any, Literal

from pydantic import BaseModel, Field


ProviderKind = Literal["anthropic", "openai_compatible"]
SourceMode = Literal["tools", "responder"]
# Quem escreve a resposta: a IA do Lion ou o código da Fonte.
AnsweredBy = Literal["lion_ai", "source_code"]


# ------------------------------------------------------------
# Provedores
# ------------------------------------------------------------

class ProviderSave(BaseModel):
    name: str = Field(..., min_length=1, max_length=80)
    model: str | None = Field(default=None, max_length=80)
    # Opcional na edição: vazio mantém a chave atual. Opcional quando o
    # provedor não pede chave (ex.: IA local).
    api_key: str | None = Field(default=None, max_length=400)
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


class ProviderItem(BaseModel):
    id: int
    name: str
    # Só informativo (derivado do endereço); o comportamento vem do molde.
    kind: ProviderKind
    model: str
    base_url: str | None
    template: dict[str, Any]
    has_api_key: bool
    key_in_url: bool
    runs_in_cloud: bool
    updated_at: datetime | None


class ProviderTemplatePreset(BaseModel):
    id: str
    name: str
    base_url: str
    template: dict[str, Any]


class ActionResult(BaseModel):
    status: Literal["success"] = "success"
    message: str


# ------------------------------------------------------------
# Fontes
# ------------------------------------------------------------

class SourceSave(BaseModel):
    name: str = Field(..., min_length=1, max_length=80)
    description: str | None = Field(default=None, max_length=500)
    config: dict[str, Any] = Field(default_factory=dict)
    vault_credential_id: int | None = None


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
    assistant_count: int
    updated_at: datetime | None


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
    results: list[SourceTestExcerpt]
    # Texto livre devolvido pela função (ou a resposta, no modo responder).
    text: str | None = None
    # Nomes dos arquivos indicados no modo responder.
    files: list[str] = Field(default_factory=list)


class VaultCredentialOption(BaseModel):
    id: int
    name: str


# ------------------------------------------------------------
# Assistentes (configuração)
# ------------------------------------------------------------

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


class AssistantPublish(BaseModel):
    published: bool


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
    max_tool_calls: int | None
    answer_deadline_seconds: int | None
    # Tempo total que vale hoje (exceção ou padrão, até o teto).
    effective_max_tool_calls: int
    effective_answer_deadline_seconds: int
    created_by_user_id: int | None
    updated_at: datetime | None
    can_edit: bool


# ------------------------------------------------------------
# Configurações (limites padrão e tetos)
# ------------------------------------------------------------

class AssistantSettings(BaseModel):
    max_tool_calls: int
    call_timeout_seconds: int
    answer_deadline_seconds: int
    max_response_mb: int
    questions_per_minute: int
    ceiling_tool_calls: int
    ceiling_deadline_seconds: int
    ceiling_response_mb: int
    updated_at: datetime | None


class AssistantSettingsSave(BaseModel):
    max_tool_calls: int
    call_timeout_seconds: int
    answer_deadline_seconds: int
    max_response_mb: int
    questions_per_minute: int
    ceiling_tool_calls: int
    ceiling_deadline_seconds: int
    ceiling_response_mb: int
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


class AdminCapabilities(BaseModel):
    can_create: bool
    can_manage: bool


# ------------------------------------------------------------
# Conversa
# ------------------------------------------------------------

class AssistantPublicItem(BaseModel):
    id: int
    name: str
    description: str | None
    # Nomes das pastas, da raiz até a pasta do assistente.
    folder_path: list[str] = Field(default_factory=list)
    answered_by: AnsweredBy = "lion_ai"
    # Tempo total da pergunta neste assistente, em segundos.
    answer_deadline_seconds: int = 150


class ConversationSummary(BaseModel):
    id: int
    assistant_id: int
    title: str
    updated_at: datetime | None


class MessageFile(BaseModel):
    id: int
    name: str


class MessageItem(BaseModel):
    id: int
    role: Literal["user", "assistant"]
    content: str
    files: list[MessageFile]
    notices: list[str]
    created_at: datetime | None


class ConversationDetail(ConversationSummary):
    messages: list[MessageItem]


class AskRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=4000)
    conversation_id: int | None = None


class AskResult(BaseModel):
    conversation: ConversationSummary
    message: MessageItem


# ------------------------------------------------------------
# Auditoria
# ------------------------------------------------------------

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


class AssistantAuditPage(BaseModel):
    items: list[AssistantAuditItem]
    total: int
    limit: int
    offset: int
