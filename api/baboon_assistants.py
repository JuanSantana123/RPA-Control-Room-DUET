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
#     - fontes e provedores de IA (Assistants:manage);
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
from baboon import assistants_service as service
from baboon import sources
from models import Role, User, VaultCredential
from schemas.baboon_assistants import (
    ActionResult,
    AdminCapabilities,
    AiDeviceOption,
    AskRequest,
    AskResult,
    AssistantAdminItem,
    AssistantAuditItem,
    AssistantAuditPage,
    AssistantPublicItem,
    AssistantPublish,
    AssistantReleaseItem,
    AssistantSave,
    AssistantSettings,
    AssistantSettingsSave,
    AuditAssistantOption,
    AuditOutcome,
    ConversationDetail,
    ConversationRename,
    ConversationSummary,
    DecisionRequest,
    FolderItem,
    GlobalVariableOption,
    FolderSave,
    ProviderItem,
    ProviderSave,
    ProviderTemplatePreset,
    RoleOption,
    SourceItem,
    SourceSave,
    SourceTestRequest,
    SourceTestResult,
    SourceVersionItem,
    VaultCredentialOption,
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


def _assistente_admin(db: Session, usuario: User, assistente) -> AssistantAdminItem:
    dados = service.serializar_assistente_admin(db, assistente)
    pode = service.pode_gerenciar(db, usuario) or assistente.created_by_user_id == usuario.id
    return AssistantAdminItem(**dados, can_edit=pode)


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
        AssistantPublicItem(**service.serializar_assistente_publico(db, a, mapa))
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
    )


@router.get(
    "/admin/assistants",
    response_model=list[AssistantAdminItem],
    summary="Listar agentes para configurar",
)
def listar_assistentes(
    db: Session = Depends(get_db),
    usuario=Depends(_exigir_criar_ou_gerenciar),
):
    return [_assistente_admin(db, usuario, a) for a in service.listar_assistentes_admin(db)]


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
        assistente = service.salvar_assistente(db, usuario, assistant_id=None, **payload.model_dump())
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
        assistente = service.salvar_assistente(db, usuario, assistant_id=assistant_id, **payload.model_dump())
    except service.AssistantServiceError as erro:
        raise _erro(erro) from erro
    return _assistente_admin(db, usuario, assistente)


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
        assistente = service.publicar_assistente(db, usuario, assistant_id, payload.published)
    except service.AssistantServiceError as erro:
        raise _erro(erro) from erro
    return _assistente_admin(db, usuario, assistente)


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
    "/admin/ai-device-options",
    response_model=list[AiDeviceOption],
    summary="Listar máquinas de IA para escolher no agente",
)
def opcoes_maquinas_ia(
    db: Session = Depends(get_db),
    usuario=Depends(_exigir_criar_ou_gerenciar),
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
        for p in service.listar_provedores(db)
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
    usuario=Depends(require_permission(RESOURCE, "manage")),
):
    return [SourceItem(**service.serializar_fonte(db, f)) for f in service.listar_fontes(db)]


@router.post("/admin/sources", response_model=SourceItem, status_code=201, summary="Criar fonte")
def criar_fonte(
    payload: SourceSave,
    db: Session = Depends(get_db),
    usuario=Depends(require_permission(RESOURCE, "manage")),
):
    try:
        fonte = service.salvar_fonte(db, usuario, source_id=None, **payload.model_dump())
    except service.AssistantServiceError as erro:
        raise _erro(erro) from erro
    return SourceItem(**service.serializar_fonte(db, fonte))


@router.put("/admin/sources/{source_id}", response_model=SourceItem, summary="Editar fonte")
def editar_fonte(
    source_id: int,
    payload: SourceSave,
    db: Session = Depends(get_db),
    usuario=Depends(require_permission(RESOURCE, "manage")),
):
    try:
        fonte = service.salvar_fonte(db, usuario, source_id=source_id, **payload.model_dump())
    except service.AssistantServiceError as erro:
        raise _erro(erro) from erro
    return SourceItem(**service.serializar_fonte(db, fonte))


@router.delete("/admin/sources/{source_id}", response_model=ActionResult, summary="Excluir fonte")
def excluir_fonte(
    source_id: int,
    db: Session = Depends(get_db),
    usuario=Depends(require_permission(RESOURCE, "manage")),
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
    usuario=Depends(require_permission(RESOURCE, "manage")),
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
    usuario=Depends(require_permission(RESOURCE, "manage")),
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
    usuario=Depends(require_permission(RESOURCE, "manage")),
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
    usuario=Depends(require_permission(RESOURCE, "manage")),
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
    usuario=Depends(require_permission(RESOURCE, "manage")),
):
    return [GlobalVariableOption(**item) for item in service.opcoes_de_variavel(db)]


# ============================================================
# CONFIGURAÇÕES (LIMITES PADRÃO E TETOS)
# ============================================================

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


# ============================================================
# PROVEDORES DE IA
# ============================================================

@router.get("/admin/providers", response_model=list[ProviderItem], summary="Listar provedores de IA")
def listar_provedores(
    db: Session = Depends(get_db),
    usuario=Depends(require_permission(RESOURCE, "manage")),
):
    return [ProviderItem(**service.serializar_provedor(p)) for p in service.listar_provedores(db)]


@router.get(
    "/admin/provider-templates",
    response_model=list[ProviderTemplatePreset],
    summary="Moldes prontos de provedor de IA",
    description="Pontos de partida editáveis (Claude e formato OpenAI). Nenhum fica fixo no servidor.",
)
def moldes_prontos(
    usuario=Depends(require_permission(RESOURCE, "manage")),
):
    return [ProviderTemplatePreset(**m) for m in service.moldes_prontos()]


@router.post("/admin/providers", response_model=ProviderItem, status_code=201, summary="Criar provedor de IA")
def criar_provedor(
    payload: ProviderSave,
    db: Session = Depends(get_db),
    usuario=Depends(require_permission(RESOURCE, "manage")),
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
    usuario=Depends(require_permission(RESOURCE, "manage")),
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
    usuario=Depends(require_permission(RESOURCE, "manage")),
):
    try:
        service.excluir_provedor(db, usuario, provider_id)
    except service.AssistantServiceError as erro:
        raise _erro(erro) from erro
    return ActionResult(message="Provedor excluído.")


@router.post(
    "/admin/providers/{provider_id}/test",
    response_model=ActionResult,
    summary="Testar conexão com o provedor de IA",
)
@_fora_da_fila_comum
def testar_provedor(
    provider_id: int,
    db: Session = Depends(get_db),
    usuario=Depends(require_permission(RESOURCE, "manage")),
):
    try:
        service.testar_provedor(db, usuario, provider_id)
    except service.AssistantServiceError as erro:
        raise _erro(erro) from erro
    return ActionResult(message="Conexão com o provedor confirmada.")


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
