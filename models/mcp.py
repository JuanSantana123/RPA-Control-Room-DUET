"""Modelos SQLAlchemy do servidor MCP do SAVANNAZ Baboon.

O MCP permite que um cliente de IA da rede interna (Claude Desktop,
Codex CLI ou um app de IA local) use ferramentas do Lion.

Regras de segurança refletidas nestes modelos:

    - o token MCP real NUNCA é armazenado; guardamos apenas o
      SHA-256 e um prefixo curto para exibição;
    - uma ferramenta sem linha em mcp_tool_settings está desligada;
    - sem linha em mcp_settings o MCP inteiro está desligado;
    - toda chamada e toda mudança de configuração ficam em
      mcp_audit_events.
"""

from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    String,
)

from database import Base


# ============================================================
# ESCOPOS DO TOKEN
# ============================================================
#
# read:
#     somente ferramentas de leitura.
#
# read_execute:
#     leitura e ferramentas de execução (executar/cancelar).
# ============================================================

MCP_TOKEN_SCOPES = ("read", "read_execute")


# ============================================================
# TOKENS PESSOAIS DO MCP
# ============================================================

class McpToken(Base):
    """
    Token pessoal usado por um cliente de IA para chamar o MCP.

    O token nunca dá mais acesso que a pessoa dona dele:
    a cada chamada o Lion confere de novo se a pessoa está ativa
    e se ainda possui as permissões RBAC da ferramenta.
    """

    __tablename__ = "mcp_tokens"

    __table_args__ = (
        CheckConstraint(
            "scope IN ('read', 'read_execute')",
            name="ck_mcp_tokens_scope",
        ),
    )

    id = Column(
        Integer,
        primary_key=True,
        index=True,
    )

    # Pessoa dona do token.
    user_id = Column(
        Integer,
        ForeignKey(
            "users.id",
            ondelete="CASCADE",
        ),
        nullable=False,
        index=True,
    )

    # Nome dado pela pessoa (ex.: "Claude Desktop do notebook").
    name = Column(
        String(80),
        nullable=False,
    )

    # Início do token, exibido na tela para identificação.
    # Não permite usar o token.
    token_prefix = Column(
        String(16),
        nullable=False,
    )

    # SHA-256 do token completo. O token real não é guardado.
    token_hash = Column(
        String(64),
        nullable=False,
        unique=True,
        index=True,
    )

    scope = Column(
        String(20),
        nullable=False,
    )

    created_at = Column(
        DateTime,
        nullable=False,
        default=datetime.utcnow,
    )

    expires_at = Column(
        DateTime,
        nullable=False,
        index=True,
    )

    last_used_at = Column(
        DateTime,
        nullable=True,
    )

    revoked = Column(
        Boolean,
        nullable=False,
        default=False,
        index=True,
    )

    revoked_at = Column(
        DateTime,
        nullable=True,
    )

    # Quem revogou: a própria pessoa ou um admin com MCP:manage.
    revoked_by_user_id = Column(
        Integer,
        ForeignKey(
            "users.id",
            ondelete="SET NULL",
        ),
        nullable=True,
    )


# ============================================================
# CONFIGURAÇÃO DE CADA FERRAMENTA
# ============================================================

class McpToolSetting(Base):
    """
    Estado de uma ferramenta do catálogo MCP.

    O catálogo de ferramentas vive no código
    (baboon/mcp_tools.py). Esta tabela guarda apenas a decisão
    do admin. Linhas de ferramentas que não existem mais no
    catálogo são ignoradas, o que permite retirar uma
    ferramenta em uma versão futura sem migração destrutiva.
    """

    __tablename__ = "mcp_tool_settings"

    tool_name = Column(
        String(64),
        primary_key=True,
    )

    enabled = Column(
        Boolean,
        nullable=False,
        default=False,
    )

    updated_at = Column(
        DateTime,
        nullable=False,
        default=datetime.utcnow,
    )

    updated_by_user_id = Column(
        Integer,
        ForeignKey(
            "users.id",
            ondelete="SET NULL",
        ),
        nullable=True,
    )

    # Motivo obrigatório informado na última mudança.
    update_reason = Column(
        String(500),
        nullable=False,
    )


# ============================================================
# PAPÉIS QUE PODEM USAR CADA FERRAMENTA
# ============================================================

class McpToolRole(Base):
    """
    Associação ferramenta -> Role.

    Uma ferramenta ligada sem nenhuma Role associada não pode
    ser usada por ninguém. Remover uma Role remove a associação.
    """

    __tablename__ = "mcp_tool_roles"

    tool_name = Column(
        String(64),
        ForeignKey(
            "mcp_tool_settings.tool_name",
            ondelete="CASCADE",
        ),
        primary_key=True,
    )

    role_id = Column(
        Integer,
        ForeignKey(
            "roles.id",
            ondelete="CASCADE",
        ),
        primary_key=True,
    )


# ============================================================
# CONFIGURAÇÃO GERAL DO MCP
# ============================================================

class McpSettings(Base):
    """
    Linha única com o interruptor geral e os limites do MCP.

    Sem esta linha o MCP é tratado como desligado.
    """

    __tablename__ = "mcp_settings"

    __table_args__ = (
        CheckConstraint(
            "id = 1",
            name="ck_mcp_settings_single_row",
        ),
    )

    id = Column(
        Integer,
        primary_key=True,
    )

    # Interruptor geral: desligado recusa toda chamada MCP.
    enabled = Column(
        Boolean,
        nullable=False,
        default=False,
    )

    # Limite de chamadas por token a cada minuto.
    calls_per_minute = Column(
        Integer,
        nullable=False,
        default=60,
    )

    # Limite de execuções de robô por token a cada hora.
    executions_per_hour = Column(
        Integer,
        nullable=False,
        default=20,
    )

    updated_at = Column(
        DateTime,
        nullable=False,
        default=datetime.utcnow,
    )

    updated_by_user_id = Column(
        Integer,
        ForeignKey(
            "users.id",
            ondelete="SET NULL",
        ),
        nullable=True,
    )

    update_reason = Column(
        String(500),
        nullable=False,
    )


# ============================================================
# AUDITORIA DO MCP
# ============================================================

class McpAuditEvent(Base):
    """
    Registro consultável de cada chamada MCP e de cada mudança
    de configuração do MCP.

    Nunca guarda o token: apenas o prefixo de exibição.
    """

    __tablename__ = "mcp_audit_events"

    id = Column(
        Integer,
        primary_key=True,
        index=True,
    )

    created_at = Column(
        DateTime,
        nullable=False,
        default=datetime.utcnow,
        index=True,
    )

    # Identificador técnico estável (ex.: mcp.token.created).
    event = Column(
        String(64),
        nullable=False,
        index=True,
    )

    # allowed, denied ou error.
    outcome = Column(
        String(16),
        nullable=False,
    )

    actor_user_id = Column(
        Integer,
        ForeignKey(
            "users.id",
            ondelete="SET NULL",
        ),
        nullable=True,
        index=True,
    )

    # Mantido mesmo se o usuário for removido depois.
    actor_username = Column(
        String(150),
        nullable=True,
    )

    token_prefix = Column(
        String(16),
        nullable=True,
    )

    tool_name = Column(
        String(64),
        nullable=True,
        index=True,
    )

    # Texto curto e controlado; nunca exceção bruta.
    detail = Column(
        String(500),
        nullable=True,
    )

    reason = Column(
        String(500),
        nullable=True,
    )

    client_ip = Column(
        String(64),
        nullable=True,
    )

    request_id = Column(
        String(128),
        nullable=True,
    )
