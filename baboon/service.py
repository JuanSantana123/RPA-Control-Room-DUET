"""Regras do servidor MCP do SAVANNAZ Baboon.

Responsável por:
    - tokens pessoais MCP (criação, listagem, revogação, validação);
    - configuração das ferramentas e interruptor geral;
    - autorização de uma ferramenta para um token;
    - auditoria consultável do MCP.

Princípios:
    - o token real só existe na resposta de criação; o banco
      guarda o SHA-256 e um prefixo de exibição;
    - nenhuma permissão é copiada para o token: a cada validação
      a pessoa precisa estar ativa e ter as permissões atuais;
    - na dúvida, recusar (ferramenta sem configuração = desligada,
      MCP sem configuração = desligado).
"""

from __future__ import annotations

import hashlib
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy.orm import Session

from auth.permissions import usuario_tem_permissao
from baboon.mcp_tools import (
    MCP_TOOL_CATALOG,
    escopo_permite_risco,
    obter_ferramenta,
)
from core.event_logger import log_event
from core.request_context import (
    get_client_ip,
    get_request_id,
    mark_domain_audit_event,
)
from models import (
    McpAuditEvent,
    McpSettings,
    McpToken,
    McpToolRole,
    McpToolSetting,
    Role,
    User,
    UserRole,
)
from models.mcp import MCP_TOKEN_SCOPES


# ============================================================
# CONSTANTES
# ============================================================

MCP_TOKEN_PREFIX = "svz_mcp_"

# Caracteres do token exibidos na tela (inclui "svz_mcp_").
MCP_TOKEN_DISPLAY_LENGTH = 12

MCP_TOKEN_DEFAULT_DAYS = 30
MCP_TOKEN_MAX_DAYS = 90

MCP_DEFAULT_CALLS_PER_MINUTE = 60
MCP_DEFAULT_EXECUTIONS_PER_HOUR = 20

_COMPONENT = "baboon.mcp"


def _utcnow() -> datetime:
    """UTC sem fuso, no mesmo formato das demais datas de autenticação."""
    return datetime.now(UTC).replace(tzinfo=None)


class McpServiceError(Exception):
    """Erro de regra do MCP com mensagem segura para o cliente."""

    def __init__(self, status_code: int, message: str):
        super().__init__(message)
        self.status_code = status_code
        self.message = message


class McpAccessDenied(Exception):
    """Chamada MCP recusada. A mensagem é segura para o cliente."""

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


# ============================================================
# AUDITORIA
# ============================================================

def registrar_auditoria_mcp(
    db: Session,
    *,
    event: str,
    outcome: str,
    message: str,
    actor: User | None = None,
    token_prefix: str | None = None,
    tool_name: str | None = None,
    detail: str | None = None,
    reason: str | None = None,
) -> None:
    """
    Grava o evento na tabela consultável pela tela e no log
    estruturado do sistema. Não faz commit: o chamador decide.
    """

    client_ip = get_client_ip()
    request_id = get_request_id()

    db.add(
        McpAuditEvent(
            created_at=_utcnow(),
            event=event,
            outcome=outcome,
            actor_user_id=actor.id if actor else None,
            actor_username=actor.username if actor else None,
            token_prefix=token_prefix,
            tool_name=tool_name,
            detail=detail[:500] if detail else None,
            reason=reason[:500] if reason else None,
            client_ip=client_ip,
            request_id=request_id,
        )
    )

    log_event(
        message,
        event=event,
        category="AUDIT",
        component=_COMPONENT,
        status=outcome,
        actor_user_id=actor.id if actor else None,
        actor_username=actor.username if actor else None,
        action=event,
        resource_type="mcp",
        resource_name=tool_name or token_prefix,
        client_ip=client_ip,
    )

    # Evita que a auditoria HTTP genérica registre a mesma ação.
    mark_domain_audit_event()


def listar_auditoria_mcp(
    db: Session,
    *,
    limit: int = 100,
    offset: int = 0,
    event: str | None = None,
    tool_name: str | None = None,
) -> tuple[int, list[McpAuditEvent]]:
    query = db.query(McpAuditEvent)
    if event:
        query = query.filter(McpAuditEvent.event == event)
    if tool_name:
        query = query.filter(McpAuditEvent.tool_name == tool_name)

    total = query.count()
    items = (
        query.order_by(McpAuditEvent.created_at.desc(), McpAuditEvent.id.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    return total, items


# ============================================================
# TOKENS
# ============================================================

def calcular_hash_token_mcp(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def gerar_token_mcp() -> tuple[str, str, str]:
    """Retorna (token, prefixo de exibição, hash)."""
    token = MCP_TOKEN_PREFIX + secrets.token_urlsafe(32)
    return token, token[:MCP_TOKEN_DISPLAY_LENGTH], calcular_hash_token_mcp(token)


def criar_token_mcp(
    db: Session,
    *,
    usuario: User,
    name: str,
    scope: str,
    expires_in_days: int = MCP_TOKEN_DEFAULT_DAYS,
) -> tuple[McpToken, str]:
    """
    Cria um token MCP para a própria pessoa.

    Retorna o registro e o token real. O token real deve ser
    exibido uma única vez e nunca registrado.
    """

    name = (name or "").strip()
    if not name:
        raise McpServiceError(422, "Informe um nome para o token.")
    if scope not in MCP_TOKEN_SCOPES:
        raise McpServiceError(422, "Escopo de token inválido.")
    if not 1 <= expires_in_days <= MCP_TOKEN_MAX_DAYS:
        raise McpServiceError(
            422,
            f"A validade do token deve ficar entre 1 e {MCP_TOKEN_MAX_DAYS} dias.",
        )

    token, prefix, token_hash = gerar_token_mcp()
    now = _utcnow()

    registro = McpToken(
        user_id=usuario.id,
        name=name[:80],
        token_prefix=prefix,
        token_hash=token_hash,
        scope=scope,
        created_at=now,
        expires_at=now + timedelta(days=expires_in_days),
        revoked=False,
    )
    db.add(registro)

    registrar_auditoria_mcp(
        db,
        event="mcp.token.created",
        outcome="allowed",
        message=f"Token MCP '{registro.name}' criado.",
        actor=usuario,
        token_prefix=prefix,
        detail=f"Escopo {scope}, validade de {expires_in_days} dias.",
    )

    db.commit()
    db.refresh(registro)
    return registro, token


def listar_tokens_usuario(db: Session, user_id: int) -> list[McpToken]:
    return (
        db.query(McpToken)
        .filter(McpToken.user_id == user_id)
        .order_by(McpToken.created_at.desc(), McpToken.id.desc())
        .all()
    )


def listar_todos_tokens(db: Session) -> list[tuple[McpToken, str | None]]:
    """Todos os tokens com o username do dono (tela de admin)."""
    return (
        db.query(McpToken, User.username)
        .outerjoin(User, User.id == McpToken.user_id)
        .order_by(McpToken.created_at.desc(), McpToken.id.desc())
        .all()
    )


def revogar_token_mcp(
    db: Session,
    *,
    token_id: int,
    executor: User,
    pode_gerenciar_outros: bool,
) -> McpToken:
    registro = db.query(McpToken).filter(McpToken.id == token_id).first()

    # Token de outra pessoa sem MCP:manage responde como inexistente,
    # para não revelar quais IDs existem.
    if not registro or (
        registro.user_id != executor.id and not pode_gerenciar_outros
    ):
        raise McpServiceError(404, "Token MCP não encontrado.")

    if registro.revoked:
        return registro

    registro.revoked = True
    registro.revoked_at = _utcnow()
    registro.revoked_by_user_id = executor.id

    registrar_auditoria_mcp(
        db,
        event="mcp.token.revoked",
        outcome="allowed",
        message=f"Token MCP '{registro.name}' revogado.",
        actor=executor,
        token_prefix=registro.token_prefix,
        detail=(
            "Revogado pela própria pessoa."
            if registro.user_id == executor.id
            else f"Revogado por administrador (dono: usuário {registro.user_id})."
        ),
    )

    db.commit()
    db.refresh(registro)
    return registro


def validar_token_mcp(db: Session, token: str | None) -> tuple[McpToken, User]:
    """
    Valida um token MCP recebido de um cliente de IA.

    Exige: token conhecido, não revogado, não expirado, pessoa
    ativa e com MCP:access no momento da chamada.
    """

    if not token or not token.startswith(MCP_TOKEN_PREFIX):
        raise McpAccessDenied("Token MCP inválido.")

    registro = (
        db.query(McpToken)
        .filter(McpToken.token_hash == calcular_hash_token_mcp(token))
        .first()
    )
    if not registro or registro.revoked:
        raise McpAccessDenied("Token MCP inválido.")
    if registro.expires_at <= _utcnow():
        raise McpAccessDenied("Token MCP expirado.")

    usuario = (
        db.query(User)
        .filter(User.id == registro.user_id, User.is_active == 1)
        .first()
    )
    if not usuario:
        raise McpAccessDenied("Token MCP inválido.")

    if not usuario_tem_permissao(usuario, db, "MCP", "access"):
        raise McpAccessDenied("A pessoa não possui mais acesso ao MCP.")

    return registro, usuario


# ============================================================
# CONFIGURAÇÃO GERAL
# ============================================================

@dataclass(frozen=True)
class McpGeneralSettings:
    enabled: bool
    calls_per_minute: int
    executions_per_hour: int
    updated_at: datetime | None
    updated_by_user_id: int | None
    update_reason: str | None


def obter_configuracao_geral(db: Session) -> McpGeneralSettings:
    registro = db.query(McpSettings).filter(McpSettings.id == 1).first()
    if not registro:
        return McpGeneralSettings(
            enabled=False,
            calls_per_minute=MCP_DEFAULT_CALLS_PER_MINUTE,
            executions_per_hour=MCP_DEFAULT_EXECUTIONS_PER_HOUR,
            updated_at=None,
            updated_by_user_id=None,
            update_reason=None,
        )
    return McpGeneralSettings(
        enabled=bool(registro.enabled),
        calls_per_minute=registro.calls_per_minute,
        executions_per_hour=registro.executions_per_hour,
        updated_at=registro.updated_at,
        updated_by_user_id=registro.updated_by_user_id,
        update_reason=registro.update_reason,
    )


def _exigir_motivo(reason: str | None) -> str:
    reason = (reason or "").strip()
    if len(reason) < 3:
        raise McpServiceError(422, "Informe o motivo da mudança.")
    return reason[:500]


def atualizar_configuracao_geral(
    db: Session,
    *,
    executor: User,
    enabled: bool,
    calls_per_minute: int,
    executions_per_hour: int,
    reason: str | None,
) -> McpGeneralSettings:
    reason = _exigir_motivo(reason)
    executor_id = executor.id
    if not 1 <= calls_per_minute <= 600:
        raise McpServiceError(422, "O limite de chamadas deve ficar entre 1 e 600 por minuto.")
    if not 1 <= executions_per_hour <= 500:
        raise McpServiceError(422, "O limite de execuções deve ficar entre 1 e 500 por hora.")

    registro = db.query(McpSettings).filter(McpSettings.id == 1).first()
    antes = "ligado" if registro and registro.enabled else "desligado"
    if not registro:
        registro = McpSettings(id=1)
        db.add(registro)

    registro.enabled = enabled
    registro.calls_per_minute = calls_per_minute
    registro.executions_per_hour = executions_per_hour
    registro.updated_at = _utcnow()
    registro.updated_by_user_id = executor_id
    registro.update_reason = reason

    depois = "ligado" if enabled else "desligado"
    registrar_auditoria_mcp(
        db,
        event="mcp.settings.updated",
        outcome="allowed",
        message=f"Configuração geral do MCP alterada ({antes} -> {depois}).",
        actor=executor,
        detail=(
            f"MCP {depois}; {calls_per_minute} chamadas/min; "
            f"{executions_per_hour} execuções/hora."
        ),
        reason=reason,
    )

    db.commit()
    return obter_configuracao_geral(db)


# ============================================================
# FERRAMENTAS
# ============================================================

@dataclass(frozen=True)
class McpToolState:
    name: str
    title: str
    description: str
    risk: str
    required_permissions: tuple[str, ...]
    enabled: bool
    role_ids: tuple[int, ...]
    updated_at: datetime | None
    updated_by_user_id: int | None
    update_reason: str | None


def _roles_da_ferramenta(db: Session, tool_name: str) -> tuple[int, ...]:
    return tuple(
        sorted(
            role_id
            for (role_id,) in db.query(McpToolRole.role_id)
            .filter(McpToolRole.tool_name == tool_name)
            .all()
        )
    )


def listar_roles_disponiveis(db: Session) -> list[Role]:
    """Roles existentes, em ordem de nome, para a escolha por ferramenta."""
    return db.query(Role).order_by(Role.name.asc(), Role.id.asc()).all()


def listar_ferramentas(db: Session) -> list[McpToolState]:
    """
    Catálogo do código combinado com a decisão do admin.
    Linhas de ferramentas fora do catálogo são ignoradas.
    """

    settings = {row.tool_name: row for row in db.query(McpToolSetting).all()}
    resultado = []
    for tool in MCP_TOOL_CATALOG:
        row = settings.get(tool.name)
        resultado.append(
            McpToolState(
                name=tool.name,
                title=tool.title,
                description=tool.description,
                risk=tool.risk,
                required_permissions=tuple(
                    f"{resource}:{action}"
                    for resource, action in tool.required_permissions
                ),
                enabled=bool(row.enabled) if row else False,
                role_ids=_roles_da_ferramenta(db, tool.name) if row else (),
                updated_at=row.updated_at if row else None,
                updated_by_user_id=row.updated_by_user_id if row else None,
                update_reason=row.update_reason if row else None,
            )
        )
    return resultado


def atualizar_ferramenta(
    db: Session,
    *,
    executor: User,
    tool_name: str,
    enabled: bool,
    role_ids: list[int],
    reason: str | None,
) -> McpToolState:
    tool = obter_ferramenta(tool_name)
    if not tool:
        raise McpServiceError(404, "Ferramenta MCP não encontrada.")

    reason = _exigir_motivo(reason)
    executor_id = executor.id

    role_ids_unicos = sorted(set(role_ids))
    if role_ids_unicos:
        existentes = {
            role_id
            for (role_id,) in db.query(Role.id).filter(Role.id.in_(role_ids_unicos)).all()
        }
        if existentes != set(role_ids_unicos):
            raise McpServiceError(422, "Uma ou mais Roles informadas não existem.")

    row = db.query(McpToolSetting).filter(McpToolSetting.tool_name == tool.name).first()
    antes = "ligada" if row and row.enabled else "desligada"
    if not row:
        row = McpToolSetting(tool_name=tool.name)
        db.add(row)

    row.enabled = enabled
    row.updated_at = _utcnow()
    row.updated_by_user_id = executor_id
    row.update_reason = reason
    db.flush()

    db.query(McpToolRole).filter(McpToolRole.tool_name == tool.name).delete(
        synchronize_session=False
    )
    for role_id in role_ids_unicos:
        db.add(McpToolRole(tool_name=tool.name, role_id=role_id))

    depois = "ligada" if enabled else "desligada"
    registrar_auditoria_mcp(
        db,
        event="mcp.tool.updated",
        outcome="allowed",
        message=f"Ferramenta MCP '{tool.name}' alterada ({antes} -> {depois}).",
        actor=executor,
        tool_name=tool.name,
        detail=f"Ferramenta {depois}; Roles: {role_ids_unicos or 'nenhuma'}.",
        reason=reason,
    )

    db.commit()
    return next(item for item in listar_ferramentas(db) if item.name == tool.name)


# ============================================================
# AUTORIZAÇÃO DE UMA FERRAMENTA
# ============================================================

def autorizar_ferramenta(
    db: Session,
    *,
    token: McpToken,
    usuario: User,
    tool_name: str,
) -> None:
    """
    Confere, nesta ordem, se a chamada pode prosseguir:
        1. MCP ligado no interruptor geral;
        2. ferramenta existe no catálogo e está ligada;
        3. escopo do token permite o risco da ferramenta;
        4. a pessoa tem uma Role liberada para a ferramenta;
        5. a pessoa tem as permissões RBAC da ferramenta.

    Recusa com McpAccessDenied. Não registra auditoria: quem chama
    registra o resultado junto com o restante da chamada.
    """

    if not obter_configuracao_geral(db).enabled:
        raise McpAccessDenied("O MCP está desligado neste Lion.")

    tool = obter_ferramenta(tool_name)
    row = (
        db.query(McpToolSetting).filter(McpToolSetting.tool_name == tool_name).first()
        if tool
        else None
    )
    if not tool or not row or not row.enabled:
        raise McpAccessDenied("Ferramenta indisponível.")

    if not escopo_permite_risco(token.scope, tool.risk):
        raise McpAccessDenied("O escopo deste token não permite esta ferramenta.")

    roles_liberadas = set(_roles_da_ferramenta(db, tool.name))
    roles_usuario = {
        role_id
        for (role_id,) in db.query(UserRole.role_id)
        .filter(UserRole.user_id == usuario.id)
        .all()
    }
    if not roles_liberadas & roles_usuario:
        raise McpAccessDenied("Ferramenta indisponível.")

    for resource, action in tool.required_permissions:
        if not usuario_tem_permissao(usuario, db, resource, action):
            raise McpAccessDenied("Ferramenta indisponível.")


def listar_ferramentas_disponiveis(
    db: Session,
    *,
    token: McpToken,
    usuario: User,
) -> list[str]:
    """Nomes das ferramentas que esta pessoa e este token podem usar agora."""
    disponiveis = []
    for tool in MCP_TOOL_CATALOG:
        try:
            autorizar_ferramenta(db, token=token, usuario=usuario, tool_name=tool.name)
        except McpAccessDenied:
            continue
        disponiveis.append(tool.name)
    return disponiveis


# ============================================================
# USO PELO ENDPOINT /mcp
# ============================================================

# Cada chamada de ferramenta feita por um cliente de IA.
MCP_EVENT_TOOL_CALL = "mcp.tool.called"

# Pedido recusado antes de chegar a uma ferramenta
# (token inválido, MCP desligado, Origin não confiável).
MCP_EVENT_ACCESS_DENIED = "mcp.access.denied"


def registrar_uso_token(token: McpToken) -> None:
    """Atualiza o último uso exibido na tela. Não faz commit."""
    token.last_used_at = _utcnow()


def verificar_limite_chamadas(db: Session, *, usuario: User) -> None:
    """
    Recusa a chamada quando a pessoa já fez, no último minuto,
    o número de chamadas configurado no interruptor geral.

    A contagem usa a própria auditoria. Assim o limite vale para
    todos os tokens da pessoa e não depende de memória do processo.
    Chamadas já recusadas não entram na conta: senão a pessoa
    ficaria presa no limite enquanto tenta de novo.
    """

    limite = obter_configuracao_geral(db).calls_per_minute
    desde = _utcnow() - timedelta(minutes=1)
    usadas = (
        db.query(McpAuditEvent)
        .filter(
            McpAuditEvent.event == MCP_EVENT_TOOL_CALL,
            McpAuditEvent.actor_user_id == usuario.id,
            McpAuditEvent.created_at >= desde,
            McpAuditEvent.outcome.in_(("allowed", "error")),
        )
        .count()
    )
    if usadas >= limite:
        raise McpAccessDenied(
            "Limite de chamadas por minuto atingido. Tente de novo em instantes."
        )


# Ferramentas que disparam um robô. Só elas contam para o limite
# de execuções por hora.
MCP_EXECUTION_TOOLS = frozenset({"executar_robo"})


def verificar_limite_execucoes(db: Session, *, usuario: User, tool_name: str) -> None:
    """
    Recusa um novo disparo de robô quando a pessoa já pediu, na
    última hora, o número de execuções configurado no interruptor geral.

    Como o limite por minuto, conta pela auditoria e vale para todos
    os tokens da pessoa. Toda chamada autorizada de executar_robo
    entra na conta, inclusive entrada inválida, robô ou Device
    inexistente e falha no Device: assim uma IA que tenta IDs a esmo
    também é contida. Recusas de autorização e de limite, não.

    A linha da auditoria só é gravada quando o despacho termina, o
    que pode levar alguns segundos. Pedidos feitos em paralelo nesse
    intervalo podem passar juntos do limite. É aceitável: o limite
    serve para conter uma IA em loop, não para contar execuções com
    precisão.
    """

    if tool_name not in MCP_EXECUTION_TOOLS:
        return

    limite = obter_configuracao_geral(db).executions_per_hour
    desde = _utcnow() - timedelta(hours=1)
    usadas = (
        db.query(McpAuditEvent)
        .filter(
            McpAuditEvent.event == MCP_EVENT_TOOL_CALL,
            McpAuditEvent.actor_user_id == usuario.id,
            McpAuditEvent.tool_name.in_(tuple(MCP_EXECUTION_TOOLS)),
            McpAuditEvent.created_at >= desde,
            McpAuditEvent.outcome.in_(("allowed", "error")),
        )
        .count()
    )
    if usadas >= limite:
        raise McpAccessDenied(
            "Limite de execuções por hora atingido. Tente de novo mais tarde."
        )


# Quantas recusas na porta de entrada, por IP e por minuto, viram
# linha na auditoria. Acima disso a recusa continua acontecendo,
# mas não é gravada: senão qualquer máquina da rede poderia encher
# a tabela tentando tokens.
MCP_MAX_DENIED_AUDITS_PER_MINUTE = 30


def pode_auditar_recusa_entrada(db: Session, *, client_ip: str | None) -> bool:
    """True enquanto o IP não passou do teto de recusas gravadas no último minuto."""

    desde = _utcnow() - timedelta(minutes=1)
    filtro_ip = (
        McpAuditEvent.client_ip == client_ip
        if client_ip
        else McpAuditEvent.client_ip.is_(None)
    )
    gravadas = (
        db.query(McpAuditEvent)
        .filter(
            McpAuditEvent.event == MCP_EVENT_ACCESS_DENIED,
            filtro_ip,
            McpAuditEvent.created_at >= desde,
        )
        .count()
    )
    return gravadas < MCP_MAX_DENIED_AUDITS_PER_MINUTE
