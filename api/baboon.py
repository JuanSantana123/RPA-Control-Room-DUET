# ============================================================
# SAVANNAZ BABOON - ADMINISTRAÇÃO DO MCP
# ============================================================
#
# Responsabilidade:
#
#     Expor a camada HTTP usada pela tela do Baboon para:
#         - tokens pessoais MCP;
#         - ferramentas MCP (ligar, desligar, Roles);
#         - interruptor geral e limites;
#         - auditoria do MCP.
#
# As regras ficam em baboon/service.py.
#
# O protocolo MCP em si (endereço /mcp) não está neste router.
# ============================================================

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
    Request,
)
from sqlalchemy.orm import Session

from auth.permissions import get_db, require_permission
from baboon import service
from schemas.baboon import (
    McpAuditEventItem,
    McpAuditPage,
    McpGeneralSettings,
    McpGeneralSettingsUpdate,
    McpRoleOption,
    McpTokenAdminSummary,
    McpTokenCreate,
    McpTokenCreated,
    McpTokenSummary,
    McpToolState,
    McpToolUpdate,
)


router = APIRouter(
    prefix="/baboon/mcp",
    tags=["Baboon MCP"],
)


def _erro(error: service.McpServiceError) -> HTTPException:
    return HTTPException(status_code=error.status_code, detail=error.message)


def _token_summary(registro) -> McpTokenSummary:
    return McpTokenSummary(
        id=registro.id,
        name=registro.name,
        token_prefix=registro.token_prefix,
        scope=registro.scope,
        created_at=registro.created_at,
        expires_at=registro.expires_at,
        last_used_at=registro.last_used_at,
        revoked=bool(registro.revoked),
        revoked_at=registro.revoked_at,
    )


def _tool_state(state: service.McpToolState) -> McpToolState:
    return McpToolState(
        name=state.name,
        title=state.title,
        description=state.description,
        risk=state.risk,
        required_permissions=list(state.required_permissions),
        enabled=state.enabled,
        role_ids=list(state.role_ids),
        updated_at=state.updated_at,
        updated_by_user_id=state.updated_by_user_id,
        update_reason=state.update_reason,
    )


def _general_settings(state: service.McpGeneralSettings) -> McpGeneralSettings:
    return McpGeneralSettings(
        enabled=state.enabled,
        calls_per_minute=state.calls_per_minute,
        executions_per_hour=state.executions_per_hour,
        updated_at=state.updated_at,
        updated_by_user_id=state.updated_by_user_id,
        update_reason=state.update_reason,
    )


# ============================================================
# MEUS TOKENS
# ============================================================

@router.get(
    "/tokens",
    response_model=list[McpTokenSummary],
    summary="Listar meus tokens MCP",
    description="Lista os tokens MCP da pessoa autenticada. Requer 'MCP:access'.",
)
def listar_meus_tokens(
    db: Session = Depends(get_db),
    usuario=Depends(require_permission("MCP", "access")),
):
    return [_token_summary(item) for item in service.listar_tokens_usuario(db, usuario.id)]


@router.post(
    "/tokens",
    response_model=McpTokenCreated,
    status_code=201,
    summary="Criar token MCP",
    description=(
        "Cria um token MCP para a pessoa autenticada. O token completo "
        "aparece somente nesta resposta. Aceita apenas a sessão do "
        "navegador: um token de API não pode gerar token MCP. "
        "Requer 'MCP:access'."
    ),
)
def criar_token(
    payload: McpTokenCreate,
    request: Request,
    db: Session = Depends(get_db),
    usuario=Depends(require_permission("MCP", "access")),
):
    # Um token de API (1 hora) vazado não pode virar um token MCP
    # de longa duração. Bearer tem prioridade na autenticação, então
    # a presença do cabeçalho indica que a sessão do navegador não
    # foi usada.
    if request.headers.get("authorization"):
        raise HTTPException(
            status_code=403,
            detail="Tokens MCP só podem ser criados pela tela do Lion.",
        )

    try:
        registro, token = service.criar_token_mcp(
            db,
            usuario=usuario,
            name=payload.name,
            scope=payload.scope,
            expires_in_days=payload.expires_in_days,
        )
    except service.McpServiceError as error:
        raise _erro(error) from None

    return McpTokenCreated(**_token_summary(registro).model_dump(), token=token)


@router.post(
    "/tokens/{token_id}/revoke",
    response_model=McpTokenSummary,
    summary="Revogar meu token MCP",
    description="Revoga um token MCP da própria pessoa. Requer 'MCP:access'.",
)
def revogar_meu_token(
    token_id: int,
    db: Session = Depends(get_db),
    usuario=Depends(require_permission("MCP", "access")),
):
    try:
        registro = service.revogar_token_mcp(
            db,
            token_id=token_id,
            executor=usuario,
            pode_gerenciar_outros=False,
        )
    except service.McpServiceError as error:
        raise _erro(error) from None
    return _token_summary(registro)


# ============================================================
# ADMINISTRAÇÃO DE TOKENS
# ============================================================

@router.get(
    "/admin/tokens",
    response_model=list[McpTokenAdminSummary],
    summary="Listar todos os tokens MCP",
    description="Lista os tokens MCP de todas as pessoas. Requer 'MCP:manage'.",
)
def listar_todos_tokens(
    db: Session = Depends(get_db),
    usuario=Depends(require_permission("MCP", "manage")),
):
    return [
        McpTokenAdminSummary(
            **_token_summary(registro).model_dump(),
            user_id=registro.user_id,
            username=username,
        )
        for registro, username in service.listar_todos_tokens(db)
    ]


@router.post(
    "/admin/tokens/{token_id}/revoke",
    response_model=McpTokenSummary,
    summary="Revogar token MCP de qualquer pessoa",
    description="Revoga qualquer token MCP. Requer 'MCP:manage'.",
)
def revogar_token_admin(
    token_id: int,
    db: Session = Depends(get_db),
    usuario=Depends(require_permission("MCP", "manage")),
):
    try:
        registro = service.revogar_token_mcp(
            db,
            token_id=token_id,
            executor=usuario,
            pode_gerenciar_outros=True,
        )
    except service.McpServiceError as error:
        raise _erro(error) from None
    return _token_summary(registro)


# ============================================================
# FERRAMENTAS
# ============================================================

@router.get(
    "/roles",
    response_model=list[McpRoleOption],
    summary="Listar Roles para as ferramentas MCP",
    description=(
        "Lista somente id e nome das Roles, para escolher quem pode usar "
        "cada ferramenta. Assim quem administra o MCP não precisa de "
        "'Roles:view'. Requer 'MCP:manage'."
    ),
)
def listar_roles_ferramentas(
    db: Session = Depends(get_db),
    usuario=Depends(require_permission("MCP", "manage")),
):
    return [McpRoleOption(id=role.id, name=role.name) for role in service.listar_roles_disponiveis(db)]


@router.get(
    "/tools",
    response_model=list[McpToolState],
    summary="Listar ferramentas MCP",
    description="Catálogo de ferramentas MCP e o estado de cada uma. Requer 'MCP:manage'.",
)
def listar_ferramentas(
    db: Session = Depends(get_db),
    usuario=Depends(require_permission("MCP", "manage")),
):
    return [_tool_state(item) for item in service.listar_ferramentas(db)]


@router.put(
    "/tools/{tool_name}",
    response_model=McpToolState,
    summary="Alterar ferramenta MCP",
    description=(
        "Liga ou desliga uma ferramenta e define as Roles que podem usá-la. "
        "O motivo é obrigatório e fica na auditoria. Requer 'MCP:manage'."
    ),
)
def atualizar_ferramenta(
    tool_name: str,
    payload: McpToolUpdate,
    db: Session = Depends(get_db),
    usuario=Depends(require_permission("MCP", "manage")),
):
    try:
        state = service.atualizar_ferramenta(
            db,
            executor=usuario,
            tool_name=tool_name,
            enabled=payload.enabled,
            role_ids=payload.role_ids,
            reason=payload.reason,
        )
    except service.McpServiceError as error:
        raise _erro(error) from None
    return _tool_state(state)


# ============================================================
# CONFIGURAÇÃO GERAL
# ============================================================

@router.get(
    "/settings",
    response_model=McpGeneralSettings,
    summary="Consultar configuração geral do MCP",
    description="Interruptor geral e limites do MCP. Requer 'MCP:manage'.",
)
def obter_configuracao(
    db: Session = Depends(get_db),
    usuario=Depends(require_permission("MCP", "manage")),
):
    return _general_settings(service.obter_configuracao_geral(db))


@router.put(
    "/settings",
    response_model=McpGeneralSettings,
    summary="Alterar configuração geral do MCP",
    description=(
        "Liga ou desliga o MCP inteiro e ajusta os limites. "
        "O motivo é obrigatório e fica na auditoria. Requer 'MCP:manage'."
    ),
)
def atualizar_configuracao(
    payload: McpGeneralSettingsUpdate,
    db: Session = Depends(get_db),
    usuario=Depends(require_permission("MCP", "manage")),
):
    try:
        state = service.atualizar_configuracao_geral(
            db,
            executor=usuario,
            enabled=payload.enabled,
            calls_per_minute=payload.calls_per_minute,
            executions_per_hour=payload.executions_per_hour,
            reason=payload.reason,
        )
    except service.McpServiceError as error:
        raise _erro(error) from None
    return _general_settings(state)


# ============================================================
# AUDITORIA
# ============================================================

@router.get(
    "/audit",
    response_model=McpAuditPage,
    summary="Consultar auditoria do MCP",
    description="Chamadas MCP e mudanças de configuração, mais recentes primeiro. Requer 'MCP:audit'.",
)
def listar_auditoria(
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    event: str | None = Query(default=None, max_length=64),
    tool_name: str | None = Query(default=None, max_length=64),
    db: Session = Depends(get_db),
    usuario=Depends(require_permission("MCP", "audit")),
):
    total, items = service.listar_auditoria_mcp(
        db,
        limit=limit,
        offset=offset,
        event=event,
        tool_name=tool_name,
    )
    return McpAuditPage(
        total=total,
        items=[
            McpAuditEventItem(
                id=item.id,
                created_at=item.created_at,
                event=item.event,
                outcome=item.outcome,
                actor_user_id=item.actor_user_id,
                actor_username=item.actor_username,
                token_prefix=item.token_prefix,
                tool_name=item.tool_name,
                detail=item.detail,
                reason=item.reason,
                client_ip=item.client_ip,
                request_id=item.request_id,
            )
            for item in items
        ],
    )
