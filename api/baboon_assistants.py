# ============================================================
# SAVANNAZ BABOON - ASSISTENTES
# ============================================================
#
# Camada HTTP dos Assistentes:
#     - conversa (Assistants:use, mais os papéis de cada assistente);
#     - assistentes (Assistants:create edita os próprios;
#       Assistants:manage edita todos, publica e exclui);
#     - pastas dos assistentes (Assistants:create ou manage
#       lê; Assistants:manage cria, edita e exclui);
#     - fontes, servidores MCP e leitores de PDF (AITools);
#     - provedores de IA e bancos de vetores (AIConnections);
#       nos dois, Assistants:manage também vale;
#     - auditoria (Assistants:audit).
#
# As regras ficam em baboon/assistants_service.py.
# ============================================================

import functools
import inspect
import math
from datetime import datetime
from urllib.parse import quote

import anyio
import anyio.to_thread
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import Response
from sqlalchemy.orm import Session

from auth.permissions import get_db, get_usuario_atual, require_permission, usuario_tem_permissao
from baboon import ai_access
from baboon import assistants_service as service
from baboon import chat_attachments, knowledge_service, sources
from baboon import budgets, mcp_service, pdf_custom, pdf_remote, pricing, usage_report, vector_store_service
from models import Role, User, VaultCredential
from schemas.baboon_assistants import (
    AIBudgetItem,
    AIBudgetSave,
    AIBudgetTargets,
    AIPriceItem,
    AIPriceSave,
    AIRunUsage,
    AIUsageSummary,
    ActionResult,
    AdminCapabilities,
    AffectedAgent,
    AiDeviceOption,
    AskRequest,
    AskResult,
    AssistantAdminItem,
    AssistantAuditItem,
    AssistantAuditPage,
    AssistantPublicItem,
    AssistantDeviceAdd,
    AssistantDevicesStatus,
    AssistantPublish,
    AssistantReleaseItem,
    AssistantRunCancel,
    AssistantRunDetail,
    AssistantRunItem,
    AssistantRunPage,
    AssistantSave,
    AssistantSettings,
    AssistantSettingsSave,
    AttachmentIncorporate,
    AuditAssistantOption,
    ChatAttachmentItem,
    AuditOutcome,
    ConversationDetail,
    ConversationRename,
    ConversationSummary,
    DecisionRequest,
    DeviceOccupancyItem,
    FavoriteSave,
    FolderItem,
    GlobalVariableOption,
    FolderSave,
    KnowledgeBaseItem,
    KnowledgeBaseSave,
    KnowledgeDocumentItem,
    KnowledgeSemanticOptions,
    KnowledgeSiteAdd,
    NewScreensSave,
    PdfReaderPackageItem,
    PdfReaderPackageTest,
    ProviderItem,
    ProviderModelOption,
    ProviderSave,
    ProviderTestResult,
    ProviderTemplatePreset,
    RoleOption,
    UserOption,
    SourceErrorDetail,
    SourceItem,
    SourceSave,
    SourceTestRequest,
    SourceTestResult,
    SourceVersionItem,
    UiFlags,
    VaultCredentialOption,
    VectorStoreItem,
    VectorStoreSave,
    VectorStoreTemplatePreset,
    McpConnectRequest,
    McpConnectStart,
    McpConnection,
    McpDiscoverRequest,
    McpDiscoverResult,
    McpOauthComplete,
    McpOauthCompleteResult,
    McpServerItem,
    McpServerOption,
    McpServerSave,
    McpTestRequest,
    McpTestResult,
)


router = APIRouter(
    prefix="/baboon/assistants",
    tags=["Baboon Agentes"],
)

RESOURCE = service.RESOURCE


# As rotas comuns dividem 40 threads (telas, robôs e Devices). Uma rota
# que espera a IA ou o Cheetah usa este grupo separado, sem limite, para
# uma fila de perguntas nunca parar o resto do Control Room.
_THREADS_DE_ESPERA = anyio.CapacityLimiter(math.inf)


def _fora_da_fila_comum(rota):
    """Roda a rota numa thread do grupo separado. Contrato e RBAC não mudam."""

    async def executar(**argumentos):
        return await anyio.to_thread.run_sync(
            functools.partial(rota, **argumentos), limiter=_THREADS_DE_ESPERA
        )

    functools.update_wrapper(executar, rota)
    # O FastAPI lê daqui os parâmetros; sem __wrapped__ para não tratar como síncrona.
    executar.__signature__ = inspect.signature(rota)
    del executar.__wrapped__
    return executar


def _erro(error: service.AssistantServiceError) -> HTTPException:
    return HTTPException(status_code=error.status_code, detail=error.message)


def _exigir_criar_ou_gerenciar(
    usuario: User = Depends(get_usuario_atual),
    db: Session = Depends(get_db),
) -> User:
    if usuario_tem_permissao(usuario, db, RESOURCE, "create") or usuario_tem_permissao(
        usuario, db, RESOURCE, "manage"
    ):
        return usuario
    raise HTTPException(status_code=403, detail="Permissão insuficiente")


def _exigir_algum_acesso(
    usuario: User = Depends(get_usuario_atual),
    db: Session = Depends(get_db),
) -> User:
    """Qualquer permissão dos Agentes (usar, criar, gerenciar ou auditar)."""

    for acao in ("use", "create", "manage", "audit"):
        if usuario_tem_permissao(usuario, db, RESOURCE, acao):
            return usuario
    raise HTTPException(status_code=403, detail="Permissão insuficiente")


def _exigir_ia(recurso: str, acao: str):
    """Permissão separada de ferramentas ou conexões de IA (baboon/ai_access.py)."""

    def conferir(
        usuario: User = Depends(get_usuario_atual),
        db: Session = Depends(get_db),
    ) -> User:
        if ai_access.pode(db, usuario, recurso, acao):
            return usuario
        raise HTTPException(status_code=403, detail="Permissão insuficiente")

    return conferir


def _exigir_um_destes(*opcoes: tuple[str, str], agentes: tuple[str, ...] = ()):
    """Qualquer uma das permissões de IA, ou uma das ações dos Agentes."""

    def conferir(
        usuario: User = Depends(get_usuario_atual),
        db: Session = Depends(get_db),
    ) -> User:
        if any(usuario_tem_permissao(usuario, db, RESOURCE, acao) for acao in agentes) or any(
            ai_access.pode(db, usuario, recurso, acao) for recurso, acao in opcoes
        ):
            return usuario
        raise HTTPException(status_code=403, detail="Permissão insuficiente")

    return conferir


# Só nomes de credenciais, para ligar a uma Fonte, servidor MCP ou conexão.
_exigir_escolher_credencial = _exigir_um_destes(
    (ai_access.FERRAMENTAS, "create"), (ai_access.CONEXOES, "manage")
)
_exigir_escolher_maquina = _exigir_um_destes((ai_access.FERRAMENTAS, "create"), agentes=("create", "manage"))
# Saber quais telas existem não abre conversas, bases nem execuções.
_exigir_alguma_tela = _exigir_um_destes(
    (ai_access.FERRAMENTAS, "view"), (ai_access.CONEXOES, "view"), agentes=("use", "create", "manage", "audit")
)
# Testar um servidor com login por pessoa pede a conta de quem testa.
_exigir_conta_mcp = _exigir_um_destes(
    (ai_access.FERRAMENTAS, "create"), agentes=("use", "create", "manage", "audit")
)


def _fonte_para(db: Session, usuario: User, fonte) -> SourceItem:
    return SourceItem(**service.serializar_fonte(db, fonte), can_edit=ai_access.pode_editar(db, usuario, fonte))


# Campos novos do agente: o que não vier no pedido fica como está.
_CAMPOS_QUE_MANTEM = (
    "model", "creativity", "output_format", "output_schema", "guardrails", "content_filter", "knowledge_base_ids",
    "icon", "owner_user_id", "starter_prompts", "memory_mode", "memory_turns", "fallback_model",
    "fallback_providers", "strict_model", "tool_result_max_chars", "history_max_chars",
    "chat_files_mode", "chat_files_base_id", "mcp_servers",
)


def _dados_do_agente(payload: AssistantSave) -> dict:
    dados = payload.model_dump()
    for campo in _CAMPOS_QUE_MANTEM:
        if campo not in payload.model_fields_set:
            dados.pop(campo, None)
    return dados


def _assistente_admin(
    db: Session, usuario: User, assistente, *, favoritos: set[int] | None = None, numeros: dict | None = None,
) -> AssistantAdminItem:
    dados = service.serializar_assistente_admin(db, assistente)
    pode = service.pode_gerenciar(db, usuario) or assistente.created_by_user_id == usuario.id
    if favoritos is None:
        favoritos = service.favoritos_da_pessoa(db, usuario)
    if numeros is None:
        numeros = service.numeros_dos_assistentes(db)
    return AssistantAdminItem(
        **dados, can_edit=pode, is_favorite=assistente.id in favoritos, stats=numeros.get(assistente.id) or {},
    )


# ============================================================
# CONVERSA
# ============================================================

@router.get(
    "/available",
    response_model=list[AssistantPublicItem],
    summary="Agentes disponíveis para mim",
    description="Agentes publicados ligados a um dos meus perfis. Requer 'Assistants:use'.",
)
def listar_disponiveis(
    db: Session = Depends(get_db),
    usuario=Depends(require_permission(RESOURCE, "use")),
):
    mapa = service.mapa_pastas(db)
    return [
        AssistantPublicItem(**service.serializar_assistente_publico(db, a, mapa, usuario=usuario))
        for a in service.assistentes_disponiveis(db, usuario)
    ]


@router.get(
    "/available/{assistant_id}/conversations",
    response_model=list[ConversationSummary],
    summary="Minhas conversas com um agente",
)
def listar_conversas(
    assistant_id: int,
    db: Session = Depends(get_db),
    usuario=Depends(require_permission(RESOURCE, "use")),
):
    try:
        conversas = service.listar_conversas(db, usuario, assistant_id)
    except service.AssistantServiceError as erro:
        raise _erro(erro) from erro
    return [ConversationSummary(**service.serializar_conversa_resumo(c)) for c in conversas]


@router.get(
    "/conversations/{conversation_id}",
    response_model=ConversationDetail,
    summary="Abrir uma conversa minha",
)
@_fora_da_fila_comum
def obter_conversa(
    conversation_id: int,
    db: Session = Depends(get_db),
    usuario=Depends(require_permission(RESOURCE, "use")),
):
    try:
        return ConversationDetail(**service.obter_conversa(db, usuario, conversation_id))
    except service.AssistantServiceError as erro:
        raise _erro(erro) from erro


@router.delete(
    "/conversations/{conversation_id}",
    response_model=ActionResult,
    summary="Apagar uma conversa minha",
)
@_fora_da_fila_comum
def excluir_conversa(
    conversation_id: int,
    db: Session = Depends(get_db),
    usuario=Depends(require_permission(RESOURCE, "use")),
):
    try:
        service.excluir_conversa(db, usuario, conversation_id)
    except service.AssistantServiceError as erro:
        raise _erro(erro) from erro
    return ActionResult(message="Conversa apagada.")


@router.put(
    "/conversations/{conversation_id}/title",
    response_model=ConversationSummary,
    summary="Renomear uma conversa minha",
)
def renomear_conversa(
    conversation_id: int,
    payload: ConversationRename,
    db: Session = Depends(get_db),
    usuario=Depends(require_permission(RESOURCE, "use")),
):
    try:
        conversa = service.renomear_conversa(db, usuario, conversation_id, payload.title)
    except service.AssistantServiceError as erro:
        raise _erro(erro) from erro
    return ConversationSummary(**service.serializar_conversa_resumo(conversa))


@router.post(
    "/available/{assistant_id}/ask",
    response_model=AskResult,
    summary="Perguntar a um agente",
    description=(
        "Modo ferramentas: a IA do provedor chama as funções das fontes do "
        "agente (no máximo 5) e responde. Modo responder: o código da "
        "fonte responde sozinho, sem o provedor. O acesso ao agente é "
        "conferido de novo em toda pergunta."
    ),
)
@_fora_da_fila_comum
def perguntar(
    assistant_id: int,
    payload: AskRequest,
    db: Session = Depends(get_db),
    usuario=Depends(require_permission(RESOURCE, "use")),
):
    try:
        return AskResult(
            **service.enviar_pergunta(
                db,
                usuario,
                assistant_id=assistant_id,
                conversation_id=payload.conversation_id,
                question=payload.question,
                attachment_ids=payload.attachment_ids,
                run_key=payload.run_key,
            )
        )
    except service.AssistantServiceError as erro:
        raise _erro(erro) from erro


@router.post(
    "/conversations/{conversation_id}/decision",
    response_model=AskResult,
    summary="Aprovar ou negar a ação que o agente espera",
    description=(
        "Só quem conversa, uma vez por pedido. Negar avisa o provedor. Se o "
        "agente mudou ou desligou \"Pode agir\" durante a espera, a ação é "
        "negada e a sessão é encerrada."
    ),
)
@_fora_da_fila_comum
def decidir(
    conversation_id: int,
    payload: DecisionRequest,
    db: Session = Depends(get_db),
    usuario=Depends(require_permission(RESOURCE, "use")),
):
    try:
        return AskResult(
            **service.decidir_acao(db, usuario, conversation_id, approve=payload.approve, draft=False)
        )
    except service.AssistantServiceError as erro:
        raise _erro(erro) from erro


@router.get(
    "/files/{reference_id}",
    summary="Baixar um arquivo citado",
    description=(
        "Entrega um arquivo citado numa conversa minha. A fonte busca o "
        "arquivo na hora; o caminho de origem nunca é exposto."
    ),
    responses={200: {"content": {"application/octet-stream": {}}}},
)
@_fora_da_fila_comum
def baixar_arquivo(
    reference_id: int,
    db: Session = Depends(get_db),
    usuario=Depends(require_permission(RESOURCE, "use")),
):
    try:
        nome, conteudo = service.baixar_referencia(db, usuario, reference_id)
    except service.AssistantServiceError as erro:
        raise _erro(erro) from erro
    seguro = "".join(c if c.isascii() and (c.isalnum() or c in "._- ") else "_" for c in nome) or "arquivo"
    return Response(
        content=conteudo,
        media_type="application/octet-stream",
        headers={
            "Content-Disposition": f"attachment; filename=\"{seguro}\"; filename*=UTF-8''{quote(nome)}",
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store",
        },
    )


def _entrega(nome: str, conteudo: bytes) -> Response:
    """Arquivo como download: nunca abre no navegador, nunca fica em cache."""

    seguro = "".join(c if c.isascii() and (c.isalnum() or c in "._- ") else "_" for c in nome) or "arquivo"
    return Response(
        content=conteudo,
        media_type="application/octet-stream",
        headers={
            "Content-Disposition": f"attachment; filename=\"{seguro}\"; filename*=UTF-8''{quote(nome)}",
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store",
        },
    )


def _ler_envio(file: UploadFile, limite: int) -> bytes:
    """Lê no máximo limite + 1 bytes: o serviço recusa o excesso com a mensagem certa."""

    return file.file.read(limite + 1)


# ============================================================
# ANEXOS DO CHAT (SÓ DE QUEM ANEXOU)
# ============================================================

def _limite_do_anexo(db: Session) -> int:
    return int(service.obter_configuracoes(db)["attachment_max_mb"]) * 1024 * 1024


@router.get(
    "/available/{assistant_id}/attachments",
    response_model=list[ChatAttachmentItem],
    summary="Meus anexos esperando envio",
    description="Anexos que eu enviei a este agente e ainda não foram numa pergunta.",
)
def listar_meus_anexos(
    assistant_id: int,
    db: Session = Depends(get_db),
    usuario=Depends(require_permission(RESOURCE, "use")),
):
    try:
        service.autorizar_assistente(db, usuario, assistant_id)
    except service.AssistantServiceError as erro:
        raise _erro(erro) from erro
    return [ChatAttachmentItem(**chat_attachments.serializar(a))
            for a in chat_attachments.listar_esperando(db, usuario, assistant_id)]


@router.post(
    "/available/{assistant_id}/attachments",
    response_model=ChatAttachmentItem,
    status_code=201,
    summary="Anexar um arquivo ao próximo pedido",
    description=(
        "O anexo pertence a este pedido e só quem anexou vê. Tipos e tamanho "
        "seguem as Configurações; vence sozinho no prazo configurado."
    ),
)
def anexar_arquivo(
    assistant_id: int,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    usuario=Depends(require_permission(RESOURCE, "use")),
):
    try:
        conteudo = _ler_envio(file, _limite_do_anexo(db))
        anexo = chat_attachments.anexar(db, usuario, assistant_id, file.filename or "arquivo", conteudo)
    except service.AssistantServiceError as erro:
        raise _erro(erro) from erro
    return ChatAttachmentItem(**chat_attachments.serializar(anexo))


@router.get(
    "/admin/assistants/{assistant_id}/draft/attachments",
    response_model=list[ChatAttachmentItem],
    summary="Meus anexos no teste do rascunho",
)
def listar_anexos_do_rascunho(
    assistant_id: int,
    db: Session = Depends(get_db),
    usuario=Depends(_exigir_criar_ou_gerenciar),
):
    try:
        service._assistente_para_testar_rascunho(db, usuario, assistant_id)
    except service.AssistantServiceError as erro:
        raise _erro(erro) from erro
    return [ChatAttachmentItem(**chat_attachments.serializar(a))
            for a in chat_attachments.listar_esperando(db, usuario, assistant_id)]


@router.post(
    "/admin/assistants/{assistant_id}/draft/attachments",
    response_model=ChatAttachmentItem,
    status_code=201,
    summary="Anexar um arquivo ao teste do rascunho",
)
def anexar_no_rascunho(
    assistant_id: int,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    usuario=Depends(_exigir_criar_ou_gerenciar),
):
    try:
        conteudo = _ler_envio(file, _limite_do_anexo(db))
        anexo = chat_attachments.anexar(
            db, usuario, assistant_id, file.filename or "arquivo", conteudo, draft=True,
        )
    except service.AssistantServiceError as erro:
        raise _erro(erro) from erro
    return ChatAttachmentItem(**chat_attachments.serializar(anexo))


@router.get(
    "/attachments/{attachment_id}/file",
    summary="Baixar um anexo meu",
    responses={200: {"content": {"application/octet-stream": {}}}},
)
def baixar_anexo(
    attachment_id: int,
    db: Session = Depends(get_db),
    usuario=Depends(get_usuario_atual),
):
    try:
        caminho, nome, _tipo = chat_attachments.baixar(db, usuario, attachment_id)
        conteudo = caminho.read_bytes()
    except service.AssistantServiceError as erro:
        raise _erro(erro) from erro
    except OSError as falha:
        raise HTTPException(status_code=410, detail="Este anexo venceu e foi apagado.") from falha
    return _entrega(nome, conteudo)


@router.delete(
    "/attachments/{attachment_id}",
    status_code=204,
    summary="Remover um anexo ainda não enviado",
)
def remover_anexo(
    attachment_id: int,
    db: Session = Depends(get_db),
    usuario=Depends(get_usuario_atual),
):
    try:
        chat_attachments.excluir(db, usuario, attachment_id)
    except service.AssistantServiceError as erro:
        raise _erro(erro) from erro
    return Response(status_code=204)


@router.post(
    "/attachments/{attachment_id}/incorporate",
    response_model=KnowledgeDocumentItem,
    status_code=201,
    summary="Incorporar um anexo meu a uma base",
    description="Exige o nível contribuir na base. O documento passa a ser visto por quem lê a base.",
)
def incorporar_anexo(
    attachment_id: int,
    payload: AttachmentIncorporate,
    db: Session = Depends(get_db),
    usuario=Depends(get_usuario_atual),
):
    try:
        documento = chat_attachments.incorporar(db, usuario, attachment_id, payload.base_id)
    except service.AssistantServiceError as erro:
        raise _erro(erro) from erro
    return KnowledgeDocumentItem(**knowledge_service.serializar_documento(documento))


# ============================================================
# CONHECIMENTO (BASES DE DOCUMENTOS)
# ============================================================
# Os níveis de cada base (ler, contribuir, promover) são conferidos
# no serviço; sem acesso responde 404, para não revelar a base.

@router.get(
    "/knowledge/bases",
    response_model=list[KnowledgeBaseItem],
    summary="Bases de conhecimento que eu leio",
)
def listar_bases(
    db: Session = Depends(get_db),
    usuario=Depends(_exigir_algum_acesso),
):
    return [KnowledgeBaseItem(**b) for b in knowledge_service.listar_bases(db, usuario)]


@router.get(
    "/knowledge/semantic-options",
    response_model=KnowledgeSemanticOptions,
    summary="Provedores de embeddings e bancos de vetores para escolher na base",
    description="Requer 'Assistants:create' ou 'Assistants:manage'. Sem chave, molde nem endereço do banco.",
)
def opcoes_de_significado(
    db: Session = Depends(get_db),
    usuario=Depends(_exigir_criar_ou_gerenciar),
):
    return KnowledgeSemanticOptions(**knowledge_service.opcoes_de_significado(db))


@router.post(
    "/knowledge/bases",
    response_model=KnowledgeBaseItem,
    status_code=201,
    summary="Criar base de conhecimento",
    description="Requer 'Assistants:create' ou 'Assistants:manage'. Quem cria fica com o nível promover.",
)
def criar_base(
    payload: KnowledgeBaseSave,
    db: Session = Depends(get_db),
    usuario=Depends(_exigir_algum_acesso),
):
    dados = payload.model_dump()
    padroes = {"chunk_size": 1200, "chunk_overlap": 150, "top_k": 5}
    for campo, padrao in padroes.items():
        if dados[campo] is None:
            dados[campo] = padrao
    dados["roles"] = [(p["role_id"], p["level"]) for p in dados["roles"]]
    try:
        base = knowledge_service.salvar_base(db, usuario, base_id=None, **dados)
        return KnowledgeBaseItem(**knowledge_service.serializar_base(db, usuario, base))
    except service.AssistantServiceError as erro:
        raise _erro(erro) from erro


@router.put(
    "/knowledge/bases/{base_id}",
    response_model=KnowledgeBaseItem,
    summary="Editar base de conhecimento",
    description="Exige o nível promover. Campo de tamanho ausente mantém o valor atual.",
)
def editar_base(
    base_id: int,
    payload: KnowledgeBaseSave,
    db: Session = Depends(get_db),
    usuario=Depends(_exigir_algum_acesso),
):
    dados = payload.model_dump()
    dados["roles"] = [(p["role_id"], p["level"]) for p in dados["roles"]]
    try:
        atual = knowledge_service.obter_base(db, usuario, base_id)
        for campo in ("chunk_size", "chunk_overlap", "top_k"):
            if dados[campo] is None:
                dados[campo] = getattr(atual, campo)
        base = knowledge_service.salvar_base(db, usuario, base_id=base_id, **dados)
        return KnowledgeBaseItem(**knowledge_service.serializar_base(db, usuario, base))
    except service.AssistantServiceError as erro:
        raise _erro(erro) from erro


@router.delete(
    "/knowledge/bases/{base_id}",
    status_code=204,
    summary="Excluir base de conhecimento",
    description="Exige o nível promover. Base usada por um agente não é excluída (409).",
)
def excluir_base(
    base_id: int,
    db: Session = Depends(get_db),
    usuario=Depends(_exigir_algum_acesso),
):
    try:
        knowledge_service.excluir_base(db, usuario, base_id)
    except service.AssistantServiceError as erro:
        raise _erro(erro) from erro
    return Response(status_code=204)


@router.get(
    "/knowledge/bases/{base_id}/documents",
    response_model=list[KnowledgeDocumentItem],
    summary="Documentos da base",
)
def listar_documentos(
    base_id: int,
    db: Session = Depends(get_db),
    usuario=Depends(_exigir_algum_acesso),
):
    try:
        return [KnowledgeDocumentItem(**d) for d in knowledge_service.listar_documentos(db, usuario, base_id)]
    except service.AssistantServiceError as erro:
        raise _erro(erro) from erro


@router.post(
    "/knowledge/bases/{base_id}/files",
    response_model=KnowledgeDocumentItem,
    status_code=201,
    summary="Enviar arquivo para a base",
    description="Exige o nível contribuir. O texto é lido em segundo plano (estado pendente).",
)
def enviar_arquivo_da_base(
    base_id: int,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    usuario=Depends(_exigir_algum_acesso),
):
    try:
        conteudo = _ler_envio(file, knowledge_service._limite_arquivo_bytes(db))
        documento = knowledge_service.adicionar_arquivo(db, usuario, base_id, file.filename or "arquivo", conteudo)
    except service.AssistantServiceError as erro:
        raise _erro(erro) from erro
    return KnowledgeDocumentItem(**knowledge_service.serializar_documento(documento))


@router.post(
    "/knowledge/bases/{base_id}/sites",
    response_model=KnowledgeDocumentItem,
    status_code=201,
    summary="Adicionar página de site à base",
    description="Exige o nível contribuir. A página é baixada em segundo plano.",
)
def adicionar_site_da_base(
    base_id: int,
    payload: KnowledgeSiteAdd,
    db: Session = Depends(get_db),
    usuario=Depends(_exigir_algum_acesso),
):
    try:
        documento = knowledge_service.adicionar_site(db, usuario, base_id, payload.url)
    except service.AssistantServiceError as erro:
        raise _erro(erro) from erro
    return KnowledgeDocumentItem(**knowledge_service.serializar_documento(documento))


@router.get(
    "/knowledge/documents/{document_id}/file",
    summary="Baixar documento da base",
    responses={200: {"content": {"application/octet-stream": {}}}},
)
def baixar_documento_da_base(
    document_id: int,
    db: Session = Depends(get_db),
    usuario=Depends(_exigir_algum_acesso),
):
    try:
        nome, conteudo = knowledge_service.baixar_documento(db, usuario, document_id)
    except service.AssistantServiceError as erro:
        raise _erro(erro) from erro
    return _entrega(nome, conteudo)


@router.post(
    "/knowledge/documents/{document_id}/revoke",
    response_model=KnowledgeDocumentItem,
    summary="Revogar documento",
    description="Exige o nível promover. O documento sai das respostas na hora.",
)
def revogar_documento_da_base(
    document_id: int,
    db: Session = Depends(get_db),
    usuario=Depends(_exigir_algum_acesso),
):
    try:
        documento = knowledge_service.revogar_documento(db, usuario, document_id)
    except service.AssistantServiceError as erro:
        raise _erro(erro) from erro
    return KnowledgeDocumentItem(**knowledge_service.serializar_documento(documento))


@router.post(
    "/knowledge/documents/{document_id}/reprocess",
    response_model=KnowledgeDocumentItem,
    summary="Processar documento de novo",
)
def reprocessar_documento_da_base(
    document_id: int,
    db: Session = Depends(get_db),
    usuario=Depends(_exigir_algum_acesso),
):
    try:
        documento = knowledge_service.reprocessar_documento(db, usuario, document_id)
    except service.AssistantServiceError as erro:
        raise _erro(erro) from erro
    return KnowledgeDocumentItem(**knowledge_service.serializar_documento(documento))


# ============================================================
# ASSISTENTES (CONFIGURAÇÃO)
# ============================================================

@router.get(
    "/admin/capabilities",
    response_model=AdminCapabilities,
    summary="O que eu posso configurar",
)
def capacidades(
    db: Session = Depends(get_db),
    usuario=Depends(_exigir_criar_ou_gerenciar),
):
    return AdminCapabilities(
        can_create=usuario_tem_permissao(usuario, db, RESOURCE, "create"),
        can_manage=service.pode_gerenciar(db, usuario),
        can_act=usuario_tem_permissao(usuario, db, RESOURCE, "act"),
        default_guardrails=service.PROTECOES_PADRAO,
    )


@router.get(
    "/ui-flags",
    response_model=UiFlags,
    summary="Chaves das telas dos Agentes",
    description="Se as telas novas de Agentes estão ligadas. Qualquer permissão dos Agentes, de ferramentas ou de conexões de IA lê.",
)
def ler_chaves_das_telas(
    db: Session = Depends(get_db),
    usuario=Depends(_exigir_alguma_tela),
):
    return UiFlags(new_screens=service.ler_telas_novas(db))


@router.put(
    "/admin/settings/new-screens",
    response_model=UiFlags,
    summary="Ligar ou desligar as telas novas de Agentes",
    description="Vale para todos. Requer 'Assistants:manage' e fica na auditoria.",
)
def salvar_chave_das_telas(
    payload: NewScreensSave,
    db: Session = Depends(get_db),
    usuario=Depends(require_permission(RESOURCE, "manage")),
):
    return UiFlags(new_screens=service.salvar_telas_novas(db, usuario, payload.new_screens))


@router.get(
    "/admin/assistants",
    response_model=list[AssistantAdminItem],
    summary="Listar agentes para configurar",
)
def listar_assistentes(
    db: Session = Depends(get_db),
    usuario=Depends(_exigir_criar_ou_gerenciar),
):
    favoritos = service.favoritos_da_pessoa(db, usuario)
    numeros = service.numeros_dos_assistentes(db)
    return [
        _assistente_admin(db, usuario, a, favoritos=favoritos, numeros=numeros)
        for a in service.listar_assistentes_admin(db)
    ]


@router.post(
    "/admin/assistants",
    response_model=AssistantAdminItem,
    status_code=201,
    summary="Criar agente",
    description="Todo agente novo nasce não publicado.",
)
def criar_assistente(
    payload: AssistantSave,
    db: Session = Depends(get_db),
    usuario=Depends(_exigir_criar_ou_gerenciar),
):
    try:
        assistente = service.salvar_assistente(db, usuario, assistant_id=None, **_dados_do_agente(payload))
    except service.AssistantServiceError as erro:
        raise _erro(erro) from erro
    return _assistente_admin(db, usuario, assistente)


@router.put(
    "/admin/assistants/{assistant_id}",
    response_model=AssistantAdminItem,
    summary="Editar agente",
)
def editar_assistente(
    assistant_id: int,
    payload: AssistantSave,
    db: Session = Depends(get_db),
    usuario=Depends(_exigir_criar_ou_gerenciar),
):
    try:
        assistente = service.salvar_assistente(db, usuario, assistant_id=assistant_id, **_dados_do_agente(payload))
    except service.AssistantServiceError as erro:
        raise _erro(erro) from erro
    return _assistente_admin(db, usuario, assistente)


@router.post(
    "/admin/assistants/{assistant_id}/duplicate",
    response_model=AssistantAdminItem,
    status_code=201,
    summary="Duplicar agente",
    description='Cria um rascunho "Cópia de ..." sem publicação, sem conversas e sem "Pode agir".',
)
def duplicar_assistente(
    assistant_id: int,
    db: Session = Depends(get_db),
    usuario=Depends(_exigir_criar_ou_gerenciar),
):
    try:
        copia = service.duplicar_assistente(db, usuario, assistant_id)
    except service.AssistantServiceError as erro:
        raise _erro(erro) from erro
    return _assistente_admin(db, usuario, copia)


@router.put(
    "/admin/assistants/{assistant_id}/favorite",
    response_model=ActionResult,
    summary="Marcar ou desmarcar agente favorito",
    description="Favorito é de cada pessoa.",
)
def marcar_favorito(
    assistant_id: int,
    payload: FavoriteSave,
    db: Session = Depends(get_db),
    usuario=Depends(_exigir_criar_ou_gerenciar),
):
    try:
        favorito = service.marcar_favorito(db, usuario, assistant_id, payload.favorite)
    except service.AssistantServiceError as erro:
        raise _erro(erro) from erro
    return ActionResult(message="Agente marcado como favorito." if favorito else "Agente tirado dos favoritos.")


@router.put(
    "/admin/assistants/{assistant_id}/publication",
    response_model=AssistantAdminItem,
    summary="Publicar ou despublicar agente",
)
def publicar_assistente(
    assistant_id: int,
    payload: AssistantPublish,
    db: Session = Depends(get_db),
    usuario=Depends(require_permission(RESOURCE, "manage")),
):
    try:
        assistente = service.publicar_assistente(
            db, usuario, assistant_id, payload.published, wait_for=payload.wait_for
        )
    except service.AssistantServiceError as erro:
        raise _erro(erro) from erro
    return _assistente_admin(db, usuario, assistente)


@router.delete(
    "/admin/assistants/{assistant_id}/publication/pending",
    response_model=AssistantAdminItem,
    summary="Cancelar a publicação que espera as máquinas de IA",
    description="A versão no ar não muda.",
)
def cancelar_publicacao(
    assistant_id: int,
    db: Session = Depends(get_db),
    usuario=Depends(require_permission(RESOURCE, "manage")),
):
    try:
        assistente = service.cancelar_publicacao(db, usuario, assistant_id)
    except service.AssistantServiceError as erro:
        raise _erro(erro) from erro
    return _assistente_admin(db, usuario, assistente)


@router.get(
    "/admin/assistants/{assistant_id}/devices",
    response_model=AssistantDevicesStatus,
    summary="Máquinas de IA do agente publicado e o preparo de cada uma",
)
def listar_maquinas_do_agente(
    assistant_id: int,
    db: Session = Depends(get_db),
    usuario=Depends(_exigir_criar_ou_gerenciar),
):
    try:
        return AssistantDevicesStatus(**service.maquinas_do_agente(db, usuario, assistant_id))
    except service.AssistantServiceError as erro:
        raise _erro(erro) from erro


def _mudar_maquina(mudar, db: Session, usuario: User, assistant_id: int, agent_id: str) -> AssistantDevicesStatus:
    try:
        mudar(db, usuario, assistant_id, agent_id)
        return AssistantDevicesStatus(**service.maquinas_do_agente(db, usuario, assistant_id))
    except service.AssistantServiceError as erro:
        raise _erro(erro) from erro


@router.post(
    "/admin/assistants/{assistant_id}/devices",
    response_model=AssistantDevicesStatus,
    summary="Adicionar máquina de IA sem publicar versão nova",
    description="Instala tudo nela e ela passa a atender quando ficar pronta.",
)
def adicionar_maquina(
    assistant_id: int,
    payload: AssistantDeviceAdd,
    db: Session = Depends(get_db),
    usuario=Depends(require_permission(RESOURCE, "manage")),
):
    return _mudar_maquina(service.adicionar_maquina, db, usuario, assistant_id, payload.agent_id)


@router.delete(
    "/admin/assistants/{assistant_id}/devices/{agent_id}",
    response_model=AssistantDevicesStatus,
    summary="Tirar máquina de IA sem publicar versão nova",
)
def tirar_maquina(
    assistant_id: int,
    agent_id: str,
    db: Session = Depends(get_db),
    usuario=Depends(require_permission(RESOURCE, "manage")),
):
    return _mudar_maquina(service.tirar_maquina, db, usuario, assistant_id, agent_id)


@router.post(
    "/admin/assistants/{assistant_id}/devices/{agent_id}/retry",
    response_model=AssistantDevicesStatus,
    summary="Tentar preparar a máquina de IA de novo",
)
def tentar_maquina_de_novo(
    assistant_id: int,
    agent_id: str,
    db: Session = Depends(get_db),
    usuario=Depends(require_permission(RESOURCE, "manage")),
):
    return _mudar_maquina(service.tentar_maquina_de_novo, db, usuario, assistant_id, agent_id)


@router.get(
    "/admin/assistants/{assistant_id}/releases",
    response_model=list[AssistantReleaseItem],
    summary="Versões publicadas do agente",
    description="Cópias congeladas a cada publicação, da mais nova para a mais antiga. Nunca trazem a chave.",
)
def listar_versoes_do_assistente(
    assistant_id: int,
    db: Session = Depends(get_db),
    usuario=Depends(_exigir_criar_ou_gerenciar),
):
    try:
        return [AssistantReleaseItem(**v) for v in service.listar_versoes_do_assistente(db, usuario, assistant_id)]
    except service.AssistantServiceError as erro:
        raise _erro(erro) from erro


@router.post(
    "/admin/assistants/{assistant_id}/releases/{release_id}/restore",
    response_model=AssistantAdminItem,
    summary="Voltar para uma versão publicada",
    description="Quem conversa passa a usar esta versão. O rascunho não muda.",
)
def voltar_para_versao(
    assistant_id: int,
    release_id: int,
    db: Session = Depends(get_db),
    usuario=Depends(require_permission(RESOURCE, "manage")),
):
    try:
        assistente = service.voltar_para_versao(db, usuario, assistant_id, release_id)
    except service.AssistantServiceError as erro:
        raise _erro(erro) from erro
    return _assistente_admin(db, usuario, assistente)


@router.post(
    "/admin/assistants/{assistant_id}/draft/ask",
    response_model=AskResult,
    summary="Testar o rascunho do agente",
    description=(
        "Só quem edita o agente. Usa o rascunho (não a versão publicada) "
        "numa conversa de teste que não aparece para quem conversa."
    ),
)
@_fora_da_fila_comum
def testar_rascunho(
    assistant_id: int,
    payload: AskRequest,
    db: Session = Depends(get_db),
    usuario=Depends(_exigir_criar_ou_gerenciar),
):
    try:
        return AskResult(
            **service.enviar_pergunta(
                db,
                usuario,
                assistant_id=assistant_id,
                conversation_id=payload.conversation_id,
                question=payload.question,
                draft=True,
                attachment_ids=payload.attachment_ids,
                run_key=payload.run_key,
            )
        )
    except service.AssistantServiceError as erro:
        raise _erro(erro) from erro


@router.post(
    "/admin/conversations/{conversation_id}/decision",
    response_model=AskResult,
    summary="Aprovar ou negar a ação no teste do rascunho",
)
@_fora_da_fila_comum
def decidir_no_rascunho(
    conversation_id: int,
    payload: DecisionRequest,
    db: Session = Depends(get_db),
    usuario=Depends(_exigir_criar_ou_gerenciar),
):
    try:
        return AskResult(
            **service.decidir_acao(db, usuario, conversation_id, approve=payload.approve, draft=True)
        )
    except service.AssistantServiceError as erro:
        raise _erro(erro) from erro


@router.delete(
    "/admin/assistants/{assistant_id}",
    response_model=ActionResult,
    summary="Excluir agente",
    description="Apaga também as conversas com este agente.",
)
def excluir_assistente(
    assistant_id: int,
    db: Session = Depends(get_db),
    usuario=Depends(require_permission(RESOURCE, "manage")),
):
    try:
        service.excluir_assistente(db, usuario, assistant_id)
    except service.AssistantServiceError as erro:
        raise _erro(erro) from erro
    return ActionResult(message="Agente excluído.")


@router.get(
    "/admin/folders",
    response_model=list[FolderItem],
    summary="Listar pastas dos agentes",
)
def listar_pastas(
    db: Session = Depends(get_db),
    usuario=Depends(_exigir_criar_ou_gerenciar),
):
    return [FolderItem(**service.serializar_pasta(p)) for p in service.listar_pastas(db)]


@router.post(
    "/admin/folders",
    response_model=FolderItem,
    status_code=201,
    summary="Criar pasta de agentes",
)
def criar_pasta(
    payload: FolderSave,
    db: Session = Depends(get_db),
    usuario=Depends(require_permission(RESOURCE, "manage")),
):
    try:
        pasta = service.salvar_pasta(db, usuario, folder_id=None, name=payload.name, parent_id=payload.parent_id)
    except service.AssistantServiceError as erro:
        raise _erro(erro) from erro
    return FolderItem(**service.serializar_pasta(pasta))


@router.put(
    "/admin/folders/{folder_id}",
    response_model=FolderItem,
    summary="Renomear ou mover pasta de agentes",
)
def editar_pasta(
    folder_id: int,
    payload: FolderSave,
    db: Session = Depends(get_db),
    usuario=Depends(require_permission(RESOURCE, "manage")),
):
    try:
        pasta = service.salvar_pasta(
            db, usuario, folder_id=folder_id, name=payload.name, parent_id=payload.parent_id
        )
    except service.AssistantServiceError as erro:
        raise _erro(erro) from erro
    return FolderItem(**service.serializar_pasta(pasta))


@router.delete(
    "/admin/folders/{folder_id}",
    response_model=ActionResult,
    summary="Excluir pasta vazia de agentes",
)
def excluir_pasta(
    folder_id: int,
    db: Session = Depends(get_db),
    usuario=Depends(require_permission(RESOURCE, "manage")),
):
    try:
        service.excluir_pasta(db, usuario, folder_id)
    except service.AssistantServiceError as erro:
        raise _erro(erro) from erro
    return ActionResult(message="Pasta excluída.")


@router.get(
    "/admin/roles",
    response_model=list[RoleOption],
    summary="Listar perfis para escolher quem usa o agente",
)
def listar_perfis(
    db: Session = Depends(get_db),
    usuario=Depends(_exigir_criar_ou_gerenciar),
):
    return [RoleOption(id=r.id, name=r.name) for r in db.query(Role).order_by(Role.name).all()]


@router.get(
    "/admin/owner-options",
    response_model=list[UserOption],
    summary="Listar usuários ativos para escolher o responsável do agente",
)
def listar_responsaveis(
    db: Session = Depends(get_db),
    usuario=Depends(_exigir_criar_ou_gerenciar),
):
    ativos = db.query(User).filter(User.is_active.is_(True)).all()
    opcoes = [UserOption(id=u.id, name=u.name or u.username) for u in ativos]
    return sorted(opcoes, key=lambda o: o.name.casefold())


@router.get(
    "/admin/ai-device-options",
    response_model=list[AiDeviceOption],
    summary="Listar máquinas de IA para escolher no agente",
)
def opcoes_maquinas_ia(
    db: Session = Depends(get_db),
    usuario=Depends(_exigir_escolher_maquina),
):
    return [AiDeviceOption(**item) for item in service.opcoes_de_maquinas_ia(db)]


@router.get(
    "/admin/provider-options",
    response_model=list[ProviderItem],
    summary="Listar provedores para escolher no agente",
)
def opcoes_provedores(
    db: Session = Depends(get_db),
    usuario=Depends(_exigir_criar_ou_gerenciar),
):
    return [
        ProviderItem(**service.serializar_provedor(p, para_quem_configura=False))
        for p in service.listar_provedores(db, purpose=service.USO_CONVERSA)
    ]


@router.get(
    "/admin/source-options",
    response_model=list[SourceItem],
    summary="Listar fontes para escolher no agente",
)
def opcoes_fontes(
    db: Session = Depends(get_db),
    usuario=Depends(_exigir_criar_ou_gerenciar),
):
    return [SourceItem(**service.serializar_fonte(db, f)) for f in service.listar_fontes(db)]


# ============================================================
# FONTES
# ============================================================

@router.get("/admin/sources", response_model=list[SourceItem], summary="Listar fontes")
def listar_fontes(
    db: Session = Depends(get_db),
    usuario=Depends(_exigir_ia(ai_access.FERRAMENTAS, "view")),
):
    return [_fonte_para(db, usuario, f) for f in service.listar_fontes(db)]


@router.post("/admin/sources", response_model=SourceItem, status_code=201, summary="Criar fonte")
def criar_fonte(
    payload: SourceSave,
    db: Session = Depends(get_db),
    usuario=Depends(_exigir_ia(ai_access.FERRAMENTAS, "create")),
):
    try:
        fonte = service.salvar_fonte(db, usuario, source_id=None, **payload.model_dump())
    except service.AssistantServiceError as erro:
        raise _erro(erro) from erro
    return _fonte_para(db, usuario, fonte)


@router.put("/admin/sources/{source_id}", response_model=SourceItem, summary="Editar fonte")
def editar_fonte(
    source_id: int,
    payload: SourceSave,
    db: Session = Depends(get_db),
    usuario=Depends(_exigir_ia(ai_access.FERRAMENTAS, "create")),
):
    try:
        fonte = service.salvar_fonte(db, usuario, source_id=source_id, **payload.model_dump())
    except service.AssistantServiceError as erro:
        raise _erro(erro) from erro
    return _fonte_para(db, usuario, fonte)


@router.delete("/admin/sources/{source_id}", response_model=ActionResult, summary="Excluir fonte")
def excluir_fonte(
    source_id: int,
    db: Session = Depends(get_db),
    usuario=Depends(_exigir_ia(ai_access.FERRAMENTAS, "create")),
):
    try:
        service.excluir_fonte(db, usuario, source_id)
    except service.AssistantServiceError as erro:
        raise _erro(erro) from erro
    return ActionResult(message="Fonte excluída.")


@router.get(
    "/admin/sources/{source_id}/versions",
    response_model=list[SourceVersionItem],
    summary="Versões publicadas de uma fonte",
)
def listar_versoes(
    source_id: int,
    db: Session = Depends(get_db),
    usuario=Depends(_exigir_ia(ai_access.FERRAMENTAS, "view")),
):
    try:
        versoes = service.listar_versoes(db, source_id)
    except service.AssistantServiceError as erro:
        raise _erro(erro) from erro
    return [SourceVersionItem(**service.serializar_versao(v)) for v in versoes]


@router.post(
    "/admin/sources/{source_id}/versions",
    response_model=SourceVersionItem,
    status_code=201,
    summary="Publicar nova versão (ZIP com fonte.py)",
)
async def publicar_versao(
    source_id: int,
    file: UploadFile = File(...),
    notes: str | None = Form(default=None),
    db: Session = Depends(get_db),
    usuario=Depends(_exigir_ia(ai_access.FERRAMENTAS, "create")),
):
    conteudo = await file.read(sources.MAX_ZIP_BYTES + 1)
    try:
        versao = service.publicar_versao(
            db, usuario, source_id=source_id, filename=file.filename, content=conteudo, notes=notes,
        )
    except service.AssistantServiceError as erro:
        raise _erro(erro) from erro
    return SourceVersionItem(**service.serializar_versao(versao))


@router.post(
    "/admin/sources/{source_id}/test",
    response_model=SourceTestResult,
    summary="Testar uma função da fonte",
    description=(
        "Roda uma função da versão atual (ou responder) sem chamar o "
        "provedor de IA."
    ),
)
@_fora_da_fila_comum
def testar_busca(
    source_id: int,
    payload: SourceTestRequest,
    db: Session = Depends(get_db),
    usuario=Depends(_exigir_ia(ai_access.FERRAMENTAS, "create")),
):
    try:
        return SourceTestResult(
            **service.testar_fonte(db, usuario, source_id, payload.question, payload.function)
        )
    except service.AssistantServiceError as erro:
        raise _erro(erro) from erro


@router.get(
    "/admin/vault-credentials",
    response_model=list[VaultCredentialOption],
    summary="Credenciais do Vault que uma fonte ou um provedor pode usar",
    description="Só id, nome e nomes dos campos de credenciais de automação. Nenhum valor é exposto.",
)
def listar_credenciais(
    db: Session = Depends(get_db),
    usuario=Depends(_exigir_escolher_credencial),
):
    return [VaultCredentialOption(**item) for item in service.opcoes_de_credencial(db)]


@router.get(
    "/admin/global-variables",
    response_model=list[GlobalVariableOption],
    summary="Variáveis globais que um provedor de IA pode usar",
    description="Só os nomes, para escrever {{global:NOME}}. Nenhum valor é exposto.",
)
def listar_variaveis_globais(
    db: Session = Depends(get_db),
    usuario=Depends(_exigir_ia(ai_access.CONEXOES, "manage")),
):
    return [GlobalVariableOption(**item) for item in service.opcoes_de_variavel(db)]


# ============================================================
# CONFIGURAÇÕES (LIMITES PADRÃO E TETOS)
# ============================================================

@router.get(
    "/admin/pdf-readers",
    response_model=list[PdfReaderPackageItem],
    summary="Leitores de PDF próprios",
)
def listar_leitores_de_pdf(
    db: Session = Depends(get_db),
    usuario=Depends(_exigir_ia(ai_access.FERRAMENTAS, "view")),
):
    return [PdfReaderPackageItem(**leitor) for leitor in pdf_custom.listar(db, usuario)]


@router.post(
    "/admin/pdf-readers",
    response_model=PdfReaderPackageItem,
    status_code=201,
    summary="Enviar leitor de PDF próprio (ZIP)",
    description=(
        "O código roda na máquina de IA, nunca no Lion. Fica na auditoria quem enviou. "
        "Requer 'AITools:create' ou 'Assistants:manage'."
    ),
)
def enviar_leitor_de_pdf(
    name: str = Form(...),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    usuario=Depends(_exigir_ia(ai_access.FERRAMENTAS, "create")),
):
    try:
        conteudo = _ler_envio(file, sources.MAX_ZIP_BYTES)
        return PdfReaderPackageItem(**pdf_custom.enviar(db, usuario, name=name, content=conteudo))
    except service.AssistantServiceError as erro:
        raise _erro(erro) from erro


@router.delete(
    "/admin/pdf-readers/{reader_id}",
    response_model=ActionResult,
    summary="Excluir leitor de PDF próprio",
)
def excluir_leitor_de_pdf(
    reader_id: int,
    db: Session = Depends(get_db),
    usuario=Depends(_exigir_ia(ai_access.FERRAMENTAS, "create")),
):
    try:
        pdf_custom.excluir(db, usuario, reader_id)
    except service.AssistantServiceError as erro:
        raise _erro(erro) from erro
    return ActionResult(message="Leitor excluído.")


@router.post(
    "/admin/pdf-readers/{reader_id}/test",
    response_model=PdfReaderPackageTest,
    summary="Testar leitor de PDF próprio",
    description="Lê o PDF enviado numa máquina de IA e mostra o começo do texto. O PDF não é guardado.",
)
@_fora_da_fila_comum
def testar_leitor_de_pdf(
    reader_id: int,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    usuario=Depends(_exigir_ia(ai_access.FERRAMENTAS, "create")),
):
    try:
        conteudo = _ler_envio(file, pdf_remote.MAX_PDF_BYTES)
        return PdfReaderPackageTest(**pdf_custom.testar(db, usuario, reader_id, conteudo))
    except service.AssistantServiceError as erro:
        raise _erro(erro) from erro


@router.get(
    "/admin/settings",
    response_model=AssistantSettings,
    summary="Configurações dos Agentes",
    description="Limites padrão das perguntas e os tetos. Requer 'Assistants:manage'.",
)
def obter_configuracoes(
    db: Session = Depends(get_db),
    usuario=Depends(require_permission(RESOURCE, "manage")),
):
    return AssistantSettings(**service.obter_configuracoes(db))


@router.put(
    "/admin/settings",
    response_model=AssistantSettings,
    summary="Salvar configurações dos Agentes",
    description='Mudar um teto exige confirmation = "ALTERAR LIMITES" e fica na auditoria.',
)
def salvar_configuracoes(
    payload: AssistantSettingsSave,
    db: Session = Depends(get_db),
    usuario=Depends(require_permission(RESOURCE, "manage")),
):
    try:
        dados = service.salvar_configuracoes(db, usuario, **payload.model_dump())
    except service.AssistantServiceError as erro:
        raise _erro(erro) from erro
    return AssistantSettings(**dados)


@router.post(
    "/admin/settings/affected-agents",
    response_model=list[AffectedAgent],
    summary="Agentes afetados por uma mudança de limites",
    description="Prévia antes de salvar: nada é gravado. Requer 'Assistants:manage'.",
)
def previa_agentes_afetados(
    payload: AssistantSettingsSave,
    db: Session = Depends(get_db),
    usuario=Depends(require_permission(RESOURCE, "manage")),
):
    return [AffectedAgent(**a) for a in service.agentes_afetados(db, payload.model_dump())]


# ============================================================
# PREÇOS E USO DA IA
# ============================================================

@router.get(
    "/admin/ai-prices",
    response_model=list[AIPriceItem],
    summary="Listar preços dos modelos",
    description="Todas as versões; por provedor e modelo, a vigente primeiro. Requer 'AIConnections:view'.",
)
def listar_precos_da_ia(
    provider_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
    usuario=Depends(_exigir_ia(ai_access.CONEXOES, "view")),
):
    return [AIPriceItem(**p) for p in pricing.listar_precos(db, provider_id)]


@router.post(
    "/admin/ai-prices",
    response_model=AIPriceItem,
    status_code=201,
    summary="Criar nova versão de preço",
    description="O preço vale para as chamadas daqui para frente; o custo já gravado não muda. Requer 'AIConnections:manage'.",
)
def criar_preco_da_ia(
    payload: AIPriceSave,
    db: Session = Depends(get_db),
    usuario=Depends(_exigir_ia(ai_access.CONEXOES, "manage")),
):
    try:
        preco = pricing.criar_preco(db, usuario, **payload.model_dump())
    except service.AssistantServiceError as erro:
        raise _erro(erro) from erro
    [item] = [p for p in pricing.listar_precos(db, preco.provider_id) if p["id"] == preco.id]
    return AIPriceItem(**item)


@router.get(
    "/admin/ai-usage/summary",
    response_model=AIUsageSummary,
    summary="Resumo de uso e custo da IA",
    description="Medido e estimado separados; sem preço fica sem custo, nunca 0. Requer 'AIConnections:view'.",
)
def resumo_de_uso_da_ia(
    days: int = Query(default=30, ge=1, le=usage_report.MAX_DIAS),
    assistant_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
    usuario=Depends(_exigir_ia(ai_access.CONEXOES, "view")),
):
    return AIUsageSummary(**usage_report.resumo(db, dias=days, assistant_id=assistant_id))


@router.get(
    "/admin/ai-budgets",
    response_model=list[AIBudgetItem],
    summary="Listar orçamentos de IA",
    description="Com o que já foi gasto no dia ou no mês de agora. Requer 'AIConnections:view'.",
)
def listar_orcamentos_da_ia(
    db: Session = Depends(get_db),
    usuario=Depends(_exigir_ia(ai_access.CONEXOES, "view")),
):
    itens = budgets.listar(db)
    # Quem só consulta não precisa saber quem recebe nem o texto.
    if not ai_access.pode(db, usuario, ai_access.CONEXOES, "manage"):
        for item in itens:
            item["email"].update(to=[], subject="", body="")
    return [AIBudgetItem(**item) for item in itens]


@router.get(
    "/admin/ai-budgets/targets",
    response_model=AIBudgetTargets,
    summary="Agentes e pastas para escolher no orçamento",
    description="Só número e nome. Requer 'AIConnections:manage'.",
)
def listar_alvos_de_orcamento(
    db: Session = Depends(get_db),
    usuario=Depends(_exigir_ia(ai_access.CONEXOES, "manage")),
):
    return AIBudgetTargets(**budgets.alvos(db))


def _salvar_orcamento(db: Session, usuario, payload: AIBudgetSave, budget_id: int | None) -> AIBudgetItem:
    try:
        orcamento = budgets.salvar(db, usuario, budget_id=budget_id, **payload.model_dump())
    except service.AssistantServiceError as erro:
        raise _erro(erro) from erro
    [item] = [o for o in budgets.listar(db) if o["id"] == orcamento.id]
    return AIBudgetItem(**item)


@router.post(
    "/admin/ai-budgets",
    response_model=AIBudgetItem,
    status_code=201,
    summary="Criar orçamento de IA",
    description="Vale para as próximas perguntas. Requer 'AIConnections:manage'.",
)
def criar_orcamento_da_ia(
    payload: AIBudgetSave,
    db: Session = Depends(get_db),
    usuario=Depends(_exigir_ia(ai_access.CONEXOES, "manage")),
):
    return _salvar_orcamento(db, usuario, payload, None)


@router.put(
    "/admin/ai-budgets/{budget_id}",
    response_model=AIBudgetItem,
    summary="Alterar orçamento de IA",
    description="Requer 'AIConnections:manage'.",
)
def alterar_orcamento_da_ia(
    budget_id: int,
    payload: AIBudgetSave,
    db: Session = Depends(get_db),
    usuario=Depends(_exigir_ia(ai_access.CONEXOES, "manage")),
):
    return _salvar_orcamento(db, usuario, payload, budget_id)


@router.delete(
    "/admin/ai-budgets/{budget_id}",
    response_model=ActionResult,
    summary="Excluir orçamento de IA",
    description="O uso já gravado não muda. Requer 'AIConnections:manage'.",
)
def excluir_orcamento_da_ia(
    budget_id: int,
    db: Session = Depends(get_db),
    usuario=Depends(_exigir_ia(ai_access.CONEXOES, "manage")),
):
    try:
        budgets.excluir(db, usuario, budget_id)
    except service.AssistantServiceError as erro:
        raise _erro(erro) from erro
    return ActionResult(message="Orçamento excluído.")


# ============================================================
# BANCOS DE VETORES (CONHECIMENTO)
# ============================================================

@router.get(
    "/admin/vector-stores",
    response_model=list[VectorStoreItem],
    summary="Listar bancos de vetores",
    description="O banco do Lion vem primeiro e nunca mostra o endereço. Requer 'AIConnections:view' ou 'Assistants:manage'.",
)
def listar_bancos_de_vetores(
    db: Session = Depends(get_db),
    usuario=Depends(_exigir_ia(ai_access.CONEXOES, "view")),
):
    configura = ai_access.pode(db, usuario, ai_access.CONEXOES, "manage")
    return [
        VectorStoreItem(**vector_store_service.serializar_banco(db, b, para_quem_configura=configura))
        for b in vector_store_service.listar_bancos(db)
    ]


@router.get(
    "/admin/vector-store-templates",
    response_model=list[VectorStoreTemplatePreset],
    summary="Moldes prontos de banco de vetores",
    description="Pontos de partida editáveis. Nenhum fica fixo no servidor.",
)
def moldes_prontos_de_banco(
    usuario=Depends(_exigir_ia(ai_access.CONEXOES, "view")),
):
    return [VectorStoreTemplatePreset(**m) for m in vector_store_service.moldes_prontos()]


@router.post(
    "/admin/vector-stores",
    response_model=VectorStoreItem,
    status_code=201,
    summary="Criar banco de vetores",
)
def criar_banco_de_vetores(
    payload: VectorStoreSave,
    db: Session = Depends(get_db),
    usuario=Depends(_exigir_ia(ai_access.CONEXOES, "manage")),
):
    try:
        banco = vector_store_service.salvar_banco(db, usuario, store_id=None, **payload.model_dump())
    except service.AssistantServiceError as erro:
        raise _erro(erro) from erro
    return VectorStoreItem(**vector_store_service.serializar_banco(db, banco))


@router.put(
    "/admin/vector-stores/{store_id}",
    response_model=VectorStoreItem,
    summary="Editar banco de vetores",
    description="Senha ou chave vazia mantém a atual. Sem tipo, o tipo atual continua.",
)
def editar_banco_de_vetores(
    store_id: int,
    payload: VectorStoreSave,
    db: Session = Depends(get_db),
    usuario=Depends(_exigir_ia(ai_access.CONEXOES, "manage")),
):
    try:
        banco = vector_store_service.salvar_banco(db, usuario, store_id=store_id, **payload.model_dump())
    except service.AssistantServiceError as erro:
        raise _erro(erro) from erro
    return VectorStoreItem(**vector_store_service.serializar_banco(db, banco))


@router.delete(
    "/admin/vector-stores/{store_id}",
    response_model=ActionResult,
    summary="Excluir banco de vetores",
)
def excluir_banco_de_vetores(
    store_id: int,
    db: Session = Depends(get_db),
    usuario=Depends(_exigir_ia(ai_access.CONEXOES, "manage")),
):
    try:
        vector_store_service.excluir_banco(db, usuario, store_id)
    except service.AssistantServiceError as erro:
        raise _erro(erro) from erro
    return ActionResult(message="Banco de vetores excluído.")


@router.post(
    "/admin/vector-stores/{store_id}/test",
    response_model=ActionResult,
    summary="Testar conexão com o banco de vetores",
)
@_fora_da_fila_comum
def testar_banco_de_vetores(
    store_id: int,
    db: Session = Depends(get_db),
    usuario=Depends(_exigir_ia(ai_access.CONEXOES, "manage")),
):
    try:
        resposta = vector_store_service.testar_banco(db, usuario, store_id)
    except service.AssistantServiceError as erro:
        raise _erro(erro) from erro
    return ActionResult(message=f"Conexão com o banco de vetores confirmada: {resposta}.")


# ============================================================
# SERVIDORES MCP DE FORA
# ============================================================

@router.get(
    "/admin/mcp-servers",
    response_model=list[McpServerItem],
    summary="Listar servidores MCP",
    description="Nunca traz valores do Vault nem tokens. Requer 'AITools:view' ou 'Assistants:manage'.",
)
def listar_servidores_mcp(
    db: Session = Depends(get_db),
    usuario=Depends(_exigir_ia(ai_access.FERRAMENTAS, "view")),
):
    return [McpServerItem(**s) for s in mcp_service.listar_servidores(db, usuario)]


@router.post(
    "/admin/mcp-servers",
    response_model=McpServerItem,
    status_code=201,
    summary="Cadastrar servidor MCP",
)
def criar_servidor_mcp(
    payload: McpServerSave,
    db: Session = Depends(get_db),
    usuario=Depends(_exigir_ia(ai_access.FERRAMENTAS, "create")),
):
    try:
        servidor = mcp_service.salvar_servidor(db, usuario, server_id=None, **payload.model_dump())
    except service.AssistantServiceError as erro:
        raise _erro(erro) from erro
    return McpServerItem(**mcp_service.serializar_servidor(db, servidor, usuario))


@router.put(
    "/admin/mcp-servers/{server_id}",
    response_model=McpServerItem,
    summary="Editar servidor MCP",
    description="As ferramentas lidas no último teste ficam. Sem tool_policies, as escolhas atuais ficam.",
)
def editar_servidor_mcp(
    server_id: int,
    payload: McpServerSave,
    db: Session = Depends(get_db),
    usuario=Depends(_exigir_ia(ai_access.FERRAMENTAS, "create")),
):
    try:
        servidor = mcp_service.salvar_servidor(db, usuario, server_id=server_id, **payload.model_dump())
    except service.AssistantServiceError as erro:
        raise _erro(erro) from erro
    return McpServerItem(**mcp_service.serializar_servidor(db, servidor, usuario))


@router.delete(
    "/admin/mcp-servers/{server_id}",
    response_model=ActionResult,
    summary="Excluir servidor MCP",
    description="Recusa (409) enquanto algum agente ou versão publicada usa o servidor.",
)
def excluir_servidor_mcp(
    server_id: int,
    db: Session = Depends(get_db),
    usuario=Depends(_exigir_ia(ai_access.FERRAMENTAS, "create")),
):
    try:
        mcp_service.excluir_servidor(db, usuario, server_id)
    except service.AssistantServiceError as erro:
        raise _erro(erro) from erro
    return ActionResult(message="Servidor MCP excluído.")


@router.post(
    "/admin/mcp-servers/{server_id}/test",
    response_model=McpTestResult,
    summary="Testar servidor MCP",
    description="Conecta por uma máquina de IA e lê as ferramentas. Falha volta com ok=false e a explicação.",
)
@_fora_da_fila_comum
def testar_servidor_mcp(
    server_id: int,
    payload: McpTestRequest,
    db: Session = Depends(get_db),
    usuario=Depends(_exigir_ia(ai_access.FERRAMENTAS, "create")),
):
    try:
        resultado = mcp_service.testar_servidor(db, usuario, server_id, payload.agent_id)
    except service.AssistantServiceError as erro:
        raise _erro(erro) from erro
    return McpTestResult(**resultado)


@router.post(
    "/admin/mcp-discover",
    response_model=McpDiscoverResult,
    summary="Descobrir o login de um servidor MCP remoto",
    description="Lê, pela máquina de IA, onde o servidor faz login (RFC 9728 e RFC 8414).",
)
@_fora_da_fila_comum
def descobrir_login_mcp(
    payload: McpDiscoverRequest,
    db: Session = Depends(get_db),
    usuario=Depends(_exigir_ia(ai_access.FERRAMENTAS, "create")),
):
    try:
        resultado = mcp_service.descobrir_login(db, usuario, payload.url, payload.agent_id)
    except service.AssistantServiceError as erro:
        raise _erro(erro) from erro
    return McpDiscoverResult(**resultado)


@router.get(
    "/admin/mcp-server-options",
    response_model=list[McpServerOption],
    summary="Listar servidores MCP para escolher no agente",
)
def opcoes_servidores_mcp(
    db: Session = Depends(get_db),
    usuario=Depends(_exigir_criar_ou_gerenciar),
):
    return [McpServerOption(**s) for s in mcp_service.opcoes_de_servidores(db)]


@router.get(
    "/mcp/connections",
    response_model=list[McpConnection],
    summary="Minhas contas em servidores MCP",
    description="Servidores com login por pessoa e se você já conectou. Nunca traz tokens.",
)
def minhas_contas_mcp(
    db: Session = Depends(get_db),
    usuario=Depends(_exigir_conta_mcp),
):
    return [McpConnection(**c) for c in mcp_service.conexoes(db, usuario)]


@router.post(
    "/mcp/servers/{server_id}/connect",
    response_model=McpConnectStart,
    summary="Começar o login num servidor MCP",
    description="Devolve o endereço de login do servidor (PKCE S256). Vale por 10 minutos.",
)
def conectar_conta_mcp(
    server_id: int,
    payload: McpConnectRequest,
    db: Session = Depends(get_db),
    usuario=Depends(_exigir_conta_mcp),
):
    try:
        resultado = mcp_service.iniciar_login(db, usuario, server_id, payload.redirect_uri)
    except service.AssistantServiceError as erro:
        raise _erro(erro) from erro
    return McpConnectStart(**resultado)


@router.post(
    "/mcp/oauth/complete",
    response_model=McpOauthCompleteResult,
    summary="Concluir o login num servidor MCP",
    description="Troca o código pelo token, pela máquina de IA. O token fica cifrado e nunca volta.",
)
@_fora_da_fila_comum
def concluir_conta_mcp(
    payload: McpOauthComplete,
    db: Session = Depends(get_db),
    usuario=Depends(_exigir_conta_mcp),
):
    try:
        resultado = mcp_service.concluir_login(db, usuario, payload.state, payload.code)
    except service.AssistantServiceError as erro:
        raise _erro(erro) from erro
    return McpOauthCompleteResult(**resultado)


@router.delete(
    "/mcp/servers/{server_id}/connection",
    response_model=ActionResult,
    summary="Desconectar minha conta de um servidor MCP",
)
def desconectar_conta_mcp(
    server_id: int,
    db: Session = Depends(get_db),
    usuario=Depends(_exigir_conta_mcp),
):
    try:
        mcp_service.desconectar(db, usuario, server_id)
    except service.AssistantServiceError as erro:
        raise _erro(erro) from erro
    return ActionResult(message="Conta desconectada.")


# ============================================================
# PROVEDORES DE IA
# ============================================================

@router.get("/admin/providers", response_model=list[ProviderItem], summary="Listar provedores de IA")
def listar_provedores(
    db: Session = Depends(get_db),
    usuario=Depends(_exigir_ia(ai_access.CONEXOES, "view")),
):
    configura = ai_access.pode(db, usuario, ai_access.CONEXOES, "manage")
    return [
        ProviderItem(**service.serializar_provedor(p, para_quem_configura=configura))
        for p in service.listar_provedores(db)
    ]


@router.get(
    "/admin/provider-templates",
    response_model=list[ProviderTemplatePreset],
    summary="Moldes prontos de provedor de IA",
    description="Pontos de partida editáveis (Claude e formato OpenAI). Nenhum fica fixo no servidor.",
)
def moldes_prontos(
    usuario=Depends(_exigir_ia(ai_access.CONEXOES, "view")),
):
    return [ProviderTemplatePreset(**m) for m in service.moldes_prontos()]


@router.post("/admin/providers", response_model=ProviderItem, status_code=201, summary="Criar provedor de IA")
def criar_provedor(
    payload: ProviderSave,
    db: Session = Depends(get_db),
    usuario=Depends(_exigir_ia(ai_access.CONEXOES, "manage")),
):
    try:
        provedor = service.salvar_provedor(db, usuario, provider_id=None, **payload.model_dump())
    except service.AssistantServiceError as erro:
        raise _erro(erro) from erro
    return ProviderItem(**service.serializar_provedor(provedor))


@router.put(
    "/admin/providers/{provider_id}",
    response_model=ProviderItem,
    summary="Editar provedor de IA",
    description="Chave vazia mantém a chave atual.",
)
def editar_provedor(
    provider_id: int,
    payload: ProviderSave,
    db: Session = Depends(get_db),
    usuario=Depends(_exigir_ia(ai_access.CONEXOES, "manage")),
):
    try:
        provedor = service.salvar_provedor(db, usuario, provider_id=provider_id, **payload.model_dump())
    except service.AssistantServiceError as erro:
        raise _erro(erro) from erro
    return ProviderItem(**service.serializar_provedor(provedor))


@router.delete("/admin/providers/{provider_id}", response_model=ActionResult, summary="Excluir provedor de IA")
def excluir_provedor(
    provider_id: int,
    db: Session = Depends(get_db),
    usuario=Depends(_exigir_ia(ai_access.CONEXOES, "manage")),
):
    try:
        service.excluir_provedor(db, usuario, provider_id)
    except service.AssistantServiceError as erro:
        raise _erro(erro) from erro
    return ActionResult(message="Provedor excluído.")


@router.post(
    "/admin/providers/{provider_id}/test",
    response_model=ProviderTestResult,
    summary="Testar conexão com o provedor de IA",
)
@_fora_da_fila_comum
def testar_provedor(
    provider_id: int,
    db: Session = Depends(get_db),
    usuario=Depends(_exigir_ia(ai_access.CONEXOES, "manage")),
):
    try:
        resultado = service.testar_provedor(db, usuario, provider_id)
    except service.AssistantServiceError as erro:
        raise _erro(erro) from erro
    mensagem = "Conexão com o provedor confirmada."
    if resultado.get("dimensions"):
        mensagem = f"Conexão com o provedor confirmada. Cada vetor tem {resultado['dimensions']} dimensões."
    elif resultado.get("pages"):
        mensagem = "Conexão com o provedor confirmada. O PDF de teste foi lido."
    return ProviderTestResult(
        message=mensagem, model_requested=resultado.get("model_requested"),
        model_used=resultado.get("model_used"),
    )


@router.post(
    "/admin/providers/{provider_id}/models/fetch",
    response_model=list[ProviderModelOption],
    summary="Buscar os modelos do provedor de IA",
    description='Usa a seção "modelos" do molde, pela máquina de IA. Não salva nada: a lista volta para a tela.',
)
@_fora_da_fila_comum
def buscar_modelos(
    provider_id: int,
    db: Session = Depends(get_db),
    usuario=Depends(_exigir_ia(ai_access.CONEXOES, "manage")),
):
    try:
        modelos = service.buscar_modelos_do_provedor(db, usuario, provider_id)
    except service.AssistantServiceError as erro:
        raise _erro(erro) from erro
    return [ProviderModelOption(**m) for m in modelos]


# ============================================================
# EXECUÇÕES E OCUPAÇÃO DAS MÁQUINAS
# ============================================================

@router.get(
    "/runs",
    response_model=AssistantRunPage,
    summary="Execuções dos agentes",
    description=(
        "Cada pergunta é uma execução, das mais novas para as mais antigas. "
        "Quem só usa vê as próprias; quem gerencia ou audita vê todas."
    ),
)
def listar_execucoes(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    status: str | None = Query(default=None, max_length=30),
    assistant_id: int | None = Query(default=None, ge=1),
    start: datetime | None = Query(default=None, description="Início do período (incluído), ISO com fuso."),
    end: datetime | None = Query(default=None, description="Fim do período (não incluído), ISO com fuso."),
    db: Session = Depends(get_db),
    usuario=Depends(_exigir_algum_acesso),
):
    try:
        itens, total = service.listar_execucoes(
            db, usuario, limit=limit, offset=offset, status=status, assistant_id=assistant_id, start=start, end=end,
        )
    except service.AssistantServiceError as erro:
        raise _erro(erro) from erro
    gerencia = service.pode_gerenciar(db, usuario)
    return AssistantRunPage(
        items=[
            AssistantRunItem(**service.serializar_execucao(
                linha, pode_cancelar=gerencia or linha.user_id == usuario.id,
            ))
            for linha in itens
        ],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/runs/{run_id}",
    response_model=AssistantRunDetail,
    summary="Detalhe de uma execução",
    description="Etapas em ordem: IA, cada função de Fonte, Conhecimento e aprovação, com a máquina e a tentativa.",
)
def obter_execucao(
    run_id: int,
    db: Session = Depends(get_db),
    usuario=Depends(_exigir_algum_acesso),
):
    try:
        linha, etapas = service.obter_execucao(db, usuario, run_id)
    except service.AssistantServiceError as erro:
        raise _erro(erro) from erro
    dados = service.serializar_execucao(
        linha, etapas, pode_cancelar=service.pode_cancelar_execucao(db, usuario, linha),
    )
    com_custo = ai_access.pode(db, usuario, ai_access.CONEXOES, "view")
    dados["usage"] = AIRunUsage(**usage_report.uso_da_execucao(db, linha.id, com_custo=com_custo))
    return AssistantRunDetail(**dados)


@router.get(
    "/admin/run-steps/{step_id}/error",
    response_model=SourceErrorDetail,
    summary="Ver detalhes do erro de uma Fonte",
    description=(
        "Busca na máquina o que a Fonte escreveu ao falhar. O Control Room "
        "audita quem abriu e não guarda o conteúdo."
    ),
)
@_fora_da_fila_comum
def ver_erro_da_fonte(
    step_id: int,
    response: Response,
    db: Session = Depends(get_db),
    usuario=Depends(_exigir_ia(ai_access.FERRAMENTAS, "create")),
):
    try:
        detalhe = service.ver_erro_da_fonte(db, usuario, step_id)
    except service.AssistantServiceError as erro:
        raise _erro(erro) from erro
    response.headers["Cache-Control"] = "no-store"
    return SourceErrorDetail(**detalhe)


@router.post(
    "/runs/cancel",
    response_model=AssistantRunItem,
    summary="Cancelar uma pergunta em andamento",
    description=(
        "Quem perguntou cancela a sua; quem gerencia cancela qualquer uma. A "
        "chamada que já está no ar termina e a pergunta para na etapa seguinte."
    ),
)
def cancelar_execucao(
    payload: AssistantRunCancel,
    db: Session = Depends(get_db),
    usuario=Depends(_exigir_algum_acesso),
):
    try:
        linha = service.cancelar_execucao(db, usuario, run_key=payload.run_key, run_id=payload.run_id)
    except service.AssistantServiceError as erro:
        raise _erro(erro) from erro
    return AssistantRunItem(**service.serializar_execucao(
        linha, pode_cancelar=service.pode_cancelar_execucao(db, usuario, linha),
    ))


@router.get(
    "/devices/occupancy",
    response_model=list[DeviceOccupancyItem],
    summary="Ocupação das máquinas de IA",
    description=(
        "Perguntas rodando sobre o limite, perguntas esperando vaga e o robô "
        "rodando em cada máquina com Função IA ou RPA e IA."
    ),
)
def ocupacao_das_maquinas(
    db: Session = Depends(get_db),
    usuario=Depends(require_permission("Agents", "view")),
):
    return [DeviceOccupancyItem(**item) for item in service.ocupacao_das_maquinas(db)]


# ============================================================
# AUDITORIA
# ============================================================

@router.get(
    "/audit/assistants",
    response_model=list[AuditAssistantOption],
    summary="Agentes para o filtro da auditoria",
)
def listar_agentes_da_auditoria(
    db: Session = Depends(get_db),
    usuario=Depends(require_permission(RESOURCE, "audit")),
):
    return [AuditAssistantOption(**item) for item in service.agentes_para_filtro_da_auditoria(db)]


@router.get("/audit", response_model=AssistantAuditPage, summary="Auditoria dos Agentes")
def listar_auditoria(
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    event: str | None = Query(default=None, max_length=60),
    assistant_id: int | None = Query(default=None, ge=1),
    start: datetime | None = Query(default=None, description="Início do período (incluído), ISO com fuso."),
    end: datetime | None = Query(default=None, description="Fim do período (não incluído), ISO com fuso."),
    actor: str | None = Query(default=None, max_length=150, description="Parte do login da pessoa."),
    outcome: AuditOutcome | None = Query(default=None),
    db: Session = Depends(get_db),
    usuario=Depends(require_permission(RESOURCE, "audit")),
):
    itens, total = service.listar_auditoria(
        db, limit=limit, offset=offset, event=event, assistant_id=assistant_id,
        start=start, end=end, actor=actor, outcome=outcome,
    )
    nomes_assistentes, nomes_fontes = service.nomes_da_auditoria(db, itens)
    return AssistantAuditPage(
        items=[
            AssistantAuditItem(
                id=i.id,
                created_at=i.created_at,
                event=i.event,
                outcome=i.outcome,
                actor_user_id=i.actor_user_id,
                actor_username=i.actor_username,
                assistant_id=i.assistant_id,
                assistant_name=nomes_assistentes.get(i.assistant_id) if i.assistant_id else None,
                source_id=i.source_id,
                source_name=nomes_fontes.get(i.source_id) if i.source_id else None,
                detail=i.detail,
                client_ip=i.client_ip,
                request_id=i.request_id,
                duration_ms=i.duration_ms,
            )
            for i in itens
        ],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/audit/export.csv",
    summary="Exportar a auditoria dos Agentes em CSV",
    description="Mesmos filtros da lista; até 10000 linhas, as mais novas. A exportação fica na auditoria.",
    response_class=Response,
)
def exportar_auditoria(
    event: str | None = Query(default=None, max_length=60),
    assistant_id: int | None = Query(default=None, ge=1),
    start: datetime | None = Query(default=None, description="Início do período (incluído), ISO com fuso."),
    end: datetime | None = Query(default=None, description="Fim do período (não incluído), ISO com fuso."),
    actor: str | None = Query(default=None, max_length=150, description="Parte do login da pessoa."),
    outcome: AuditOutcome | None = Query(default=None),
    db: Session = Depends(get_db),
    usuario=Depends(require_permission(RESOURCE, "audit")),
):
    texto = service.exportar_auditoria_csv(
        db, usuario, event=event, assistant_id=assistant_id, start=start, end=end, actor=actor, outcome=outcome,
    )
    return Response(
        content=texto.encode("utf-8"),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": 'attachment; filename="auditoria-agentes.csv"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store",
        },
    )
