"""baboon assistants, sources, providers, conversations and audit

Revision ID: b7d2f9a4c1e8
Revises: d5a9e3c7f1b2
Create Date: 2026-12-14
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = "b7d2f9a4c1e8"
down_revision: str | None = "d5a9e3c7f1b2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """
    Cria somente a estrutura dos Assistentes do SAVANNAZ Baboon.

    Não altera usuários, Roles, robôs, execuções ou qualquer tabela
    existente. Tudo começa vazio: sem assistente publicado ninguém
    vê a conversa.
    """

    # ========================================================
    # PROVEDORES DE IA
    # ========================================================

    op.create_table(
        "baboon_ai_providers",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("model", sa.String(length=80), nullable=False),
        # Chave criptografada com a chave mestra do Vault.
        sa.Column("api_key_encrypted", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("updated_by_user_id", sa.Integer(), nullable=True),
        sa.CheckConstraint("kind IN ('anthropic')", name="ck_baboon_ai_providers_kind"),
        sa.ForeignKeyConstraint(["updated_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name"),
    )
    op.create_index(op.f("ix_baboon_ai_providers_id"), "baboon_ai_providers", ["id"], unique=False)

    # ========================================================
    # FONTES E VERSÕES
    # ========================================================

    op.create_table(
        "baboon_sources",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.Column("description", sa.String(length=500), nullable=True),
        sa.Column("config_json", sa.Text(), nullable=False),
        sa.Column("vault_credential_id", sa.Integer(), nullable=True),
        sa.Column("created_by_user_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["vault_credential_id"], ["vault_credentials.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name"),
    )
    op.create_index(op.f("ix_baboon_sources_id"), "baboon_sources", ["id"], unique=False)

    op.create_table(
        "baboon_source_versions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("source_id", sa.Integer(), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("original_filename", sa.String(length=255), nullable=False),
        sa.Column("notes", sa.String(length=500), nullable=True),
        sa.Column("published_by_user_id", sa.Integer(), nullable=True),
        sa.Column("published_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["source_id"], ["baboon_sources.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["published_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("source_id", "version_number", name="uq_baboon_source_versions_number"),
    )
    op.create_index(op.f("ix_baboon_source_versions_id"), "baboon_source_versions", ["id"], unique=False)
    op.create_index(
        op.f("ix_baboon_source_versions_source_id"), "baboon_source_versions", ["source_id"], unique=False
    )

    # ========================================================
    # ASSISTENTES, PAPÉIS E FONTES LIGADAS
    # ========================================================

    op.create_table(
        "baboon_assistants",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.Column("description", sa.String(length=500), nullable=True),
        sa.Column("instructions", sa.Text(), nullable=False),
        sa.Column("provider_id", sa.Integer(), nullable=True),
        sa.Column("published", sa.Boolean(), nullable=False),
        sa.Column("created_by_user_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["provider_id"], ["baboon_ai_providers.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name"),
    )
    op.create_index(op.f("ix_baboon_assistants_id"), "baboon_assistants", ["id"], unique=False)

    op.create_table(
        "baboon_assistant_roles",
        sa.Column("assistant_id", sa.Integer(), nullable=False),
        sa.Column("role_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["assistant_id"], ["baboon_assistants.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["role_id"], ["roles.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("assistant_id", "role_id"),
    )
    op.create_index(
        op.f("ix_baboon_assistant_roles_role_id"), "baboon_assistant_roles", ["role_id"], unique=False
    )

    op.create_table(
        "baboon_assistant_sources",
        sa.Column("assistant_id", sa.Integer(), nullable=False),
        sa.Column("source_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["assistant_id"], ["baboon_assistants.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["source_id"], ["baboon_sources.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("assistant_id", "source_id"),
    )
    op.create_index(
        op.f("ix_baboon_assistant_sources_source_id"), "baboon_assistant_sources", ["source_id"], unique=False
    )

    # ========================================================
    # CONVERSAS, MENSAGENS E REFERÊNCIAS
    # ========================================================

    op.create_table(
        "baboon_conversations",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("assistant_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(length=120), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["assistant_id"], ["baboon_assistants.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_baboon_conversations_id"), "baboon_conversations", ["id"], unique=False)
    op.create_index(
        op.f("ix_baboon_conversations_assistant_id"), "baboon_conversations", ["assistant_id"], unique=False
    )
    op.create_index(op.f("ix_baboon_conversations_user_id"), "baboon_conversations", ["user_id"], unique=False)
    op.create_index(
        op.f("ix_baboon_conversations_updated_at"), "baboon_conversations", ["updated_at"], unique=False
    )

    op.create_table(
        "baboon_messages",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("conversation_id", sa.Integer(), nullable=False),
        sa.Column("role", sa.String(length=20), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("notices_json", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint("role IN ('user', 'assistant')", name="ck_baboon_messages_role"),
        sa.ForeignKeyConstraint(["conversation_id"], ["baboon_conversations.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_baboon_messages_id"), "baboon_messages", ["id"], unique=False)
    op.create_index(
        op.f("ix_baboon_messages_conversation_id"), "baboon_messages", ["conversation_id"], unique=False
    )

    op.create_table(
        "baboon_message_references",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("conversation_id", sa.Integer(), nullable=False),
        sa.Column("message_id", sa.Integer(), nullable=False),
        sa.Column("source_id", sa.Integer(), nullable=False),
        sa.Column("display_name", sa.String(length=255), nullable=False),
        # Referência entregue só ao código da Fonte. Nunca exibida.
        sa.Column("reference", sa.Text(), nullable=False),
        sa.Column("cited", sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(["conversation_id"], ["baboon_conversations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["message_id"], ["baboon_messages.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["source_id"], ["baboon_sources.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_baboon_message_references_id"), "baboon_message_references", ["id"], unique=False
    )
    op.create_index(
        op.f("ix_baboon_message_references_conversation_id"),
        "baboon_message_references",
        ["conversation_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_baboon_message_references_message_id"),
        "baboon_message_references",
        ["message_id"],
        unique=False,
    )

    # ========================================================
    # AUDITORIA
    # ========================================================

    op.create_table(
        "baboon_assistant_audit_events",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("event", sa.String(length=60), nullable=False),
        sa.Column("outcome", sa.String(length=20), nullable=False),
        sa.Column("actor_user_id", sa.Integer(), nullable=True),
        sa.Column("actor_username", sa.String(length=150), nullable=True),
        sa.Column("assistant_id", sa.Integer(), nullable=True),
        sa.Column("source_id", sa.Integer(), nullable=True),
        sa.Column("detail", sa.String(length=500), nullable=True),
        sa.Column("client_ip", sa.String(length=64), nullable=True),
        sa.Column("request_id", sa.String(length=128), nullable=True),
        sa.ForeignKeyConstraint(["actor_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_baboon_assistant_audit_events_id"), "baboon_assistant_audit_events", ["id"], unique=False
    )
    op.create_index(
        op.f("ix_baboon_assistant_audit_events_created_at"),
        "baboon_assistant_audit_events",
        ["created_at"],
        unique=False,
    )
    op.create_index(
        op.f("ix_baboon_assistant_audit_events_event"),
        "baboon_assistant_audit_events",
        ["event"],
        unique=False,
    )
    op.create_index(
        op.f("ix_baboon_assistant_audit_events_actor_user_id"),
        "baboon_assistant_audit_events",
        ["actor_user_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_baboon_assistant_audit_events_assistant_id"),
        "baboon_assistant_audit_events",
        ["assistant_id"],
        unique=False,
    )


def downgrade() -> None:
    """Remove só as tabelas dos Assistentes, na ordem inversa."""

    op.drop_table("baboon_assistant_audit_events")
    op.drop_table("baboon_message_references")
    op.drop_table("baboon_messages")
    op.drop_table("baboon_conversations")
    op.drop_table("baboon_assistant_sources")
    op.drop_table("baboon_assistant_roles")
    op.drop_table("baboon_assistants")
    op.drop_table("baboon_source_versions")
    op.drop_table("baboon_sources")
    op.drop_table("baboon_ai_providers")
