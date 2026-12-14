"""baboon mcp tokens, tool settings and audit

Revision ID: c4e8a1f6d2b9
Revises: a3c5e7f9b2d4
Create Date: 2026-12-13
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = "c4e8a1f6d2b9"
down_revision: str | None = "a3c5e7f9b2d4"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """
    Cria somente a estrutura do servidor MCP do SAVANNAZ Baboon.

    Não altera usuários, Roles, execuções ou qualquer tabela
    existente. Tudo começa desligado: sem linhas em
    mcp_settings e mcp_tool_settings o MCP recusa chamadas.
    """

    # ========================================================
    # TOKENS PESSOAIS
    # ========================================================

    op.create_table(
        "mcp_tokens",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.Column("token_prefix", sa.String(length=16), nullable=False),
        # SHA-256 do token; o token real não é armazenado.
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("scope", sa.String(length=20), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.Column("last_used_at", sa.DateTime(), nullable=True),
        sa.Column("revoked", sa.Boolean(), nullable=False),
        sa.Column("revoked_at", sa.DateTime(), nullable=True),
        sa.Column("revoked_by_user_id", sa.Integer(), nullable=True),
        sa.CheckConstraint(
            "scope IN ('read', 'read_execute')",
            name="ck_mcp_tokens_scope",
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["revoked_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_mcp_tokens_id"), "mcp_tokens", ["id"], unique=False)
    op.create_index(op.f("ix_mcp_tokens_user_id"), "mcp_tokens", ["user_id"], unique=False)
    op.create_index(op.f("ix_mcp_tokens_token_hash"), "mcp_tokens", ["token_hash"], unique=True)
    op.create_index(op.f("ix_mcp_tokens_expires_at"), "mcp_tokens", ["expires_at"], unique=False)
    op.create_index(op.f("ix_mcp_tokens_revoked"), "mcp_tokens", ["revoked"], unique=False)

    # ========================================================
    # CONFIGURAÇÃO DAS FERRAMENTAS
    # ========================================================

    op.create_table(
        "mcp_tool_settings",
        sa.Column("tool_name", sa.String(length=64), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("updated_by_user_id", sa.Integer(), nullable=True),
        sa.Column("update_reason", sa.String(length=500), nullable=False),
        sa.ForeignKeyConstraint(["updated_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("tool_name"),
    )

    op.create_table(
        "mcp_tool_roles",
        sa.Column("tool_name", sa.String(length=64), nullable=False),
        sa.Column("role_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["tool_name"],
            ["mcp_tool_settings.tool_name"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(["role_id"], ["roles.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("tool_name", "role_id"),
    )

    # ========================================================
    # CONFIGURAÇÃO GERAL (LINHA ÚNICA)
    # ========================================================

    op.create_table(
        "mcp_settings",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("calls_per_minute", sa.Integer(), nullable=False),
        sa.Column("executions_per_hour", sa.Integer(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("updated_by_user_id", sa.Integer(), nullable=True),
        sa.Column("update_reason", sa.String(length=500), nullable=False),
        sa.CheckConstraint("id = 1", name="ck_mcp_settings_single_row"),
        sa.ForeignKeyConstraint(["updated_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )

    # ========================================================
    # AUDITORIA
    # ========================================================

    op.create_table(
        "mcp_audit_events",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("event", sa.String(length=64), nullable=False),
        sa.Column("outcome", sa.String(length=16), nullable=False),
        sa.Column("actor_user_id", sa.Integer(), nullable=True),
        sa.Column("actor_username", sa.String(length=150), nullable=True),
        sa.Column("token_prefix", sa.String(length=16), nullable=True),
        sa.Column("tool_name", sa.String(length=64), nullable=True),
        sa.Column("detail", sa.String(length=500), nullable=True),
        sa.Column("reason", sa.String(length=500), nullable=True),
        sa.Column("client_ip", sa.String(length=64), nullable=True),
        sa.Column("request_id", sa.String(length=128), nullable=True),
        sa.ForeignKeyConstraint(["actor_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_mcp_audit_events_id"), "mcp_audit_events", ["id"], unique=False)
    op.create_index(op.f("ix_mcp_audit_events_created_at"), "mcp_audit_events", ["created_at"], unique=False)
    op.create_index(op.f("ix_mcp_audit_events_event"), "mcp_audit_events", ["event"], unique=False)
    op.create_index(op.f("ix_mcp_audit_events_actor_user_id"), "mcp_audit_events", ["actor_user_id"], unique=False)
    op.create_index(op.f("ix_mcp_audit_events_tool_name"), "mcp_audit_events", ["tool_name"], unique=False)


def downgrade() -> None:
    """Remove somente a estrutura introduzida por esta migration."""

    op.drop_index(op.f("ix_mcp_audit_events_tool_name"), table_name="mcp_audit_events")
    op.drop_index(op.f("ix_mcp_audit_events_actor_user_id"), table_name="mcp_audit_events")
    op.drop_index(op.f("ix_mcp_audit_events_event"), table_name="mcp_audit_events")
    op.drop_index(op.f("ix_mcp_audit_events_created_at"), table_name="mcp_audit_events")
    op.drop_index(op.f("ix_mcp_audit_events_id"), table_name="mcp_audit_events")
    op.drop_table("mcp_audit_events")

    op.drop_table("mcp_settings")
    op.drop_table("mcp_tool_roles")
    op.drop_table("mcp_tool_settings")

    op.drop_index(op.f("ix_mcp_tokens_revoked"), table_name="mcp_tokens")
    op.drop_index(op.f("ix_mcp_tokens_expires_at"), table_name="mcp_tokens")
    op.drop_index(op.f("ix_mcp_tokens_token_hash"), table_name="mcp_tokens")
    op.drop_index(op.f("ix_mcp_tokens_user_id"), table_name="mcp_tokens")
    op.drop_index(op.f("ix_mcp_tokens_id"), table_name="mcp_tokens")
    op.drop_table("mcp_tokens")
