"""knowledge bases, chat attachments and agent extras

Revision ID: d5e1f8b2a614
Revises: c4d2e9a7f310
Create Date: 2026-12-17

- baboon_knowledge_bases / _base_roles / _documents / _chunks: documents
  (uploaded file or site page) that Lion reads, splits and searches by
  word. Each role gets a level: ler, contribuir or promover.
- baboon_knowledge_chunks.search_vector: Portuguese full-text vector with
  a GIN index. Lion fills it from search_text (accents already removed).
- baboon_assistant_knowledge: bases an agent uses (draft; the release
  snapshot keeps its own copy).
- baboon_chat_attachments: private file attached to one chat request,
  with an expiry date.
- baboon_message_references: source_id becomes optional and
  knowledge_document_id is added; one of the two must be set.
- baboon_assistant_settings: limits for knowledge files, sites and chat
  attachments.
- baboon_assistants: icon, owner, conversation memory, starter prompts,
  fallback model and what happens to files received in the chat.

Downgrade drops the new tables and columns. Citations of knowledge
documents are deleted first, because source_id goes back to NOT NULL.
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "d5e1f8b2a614"
down_revision: str | None = "c4d2e9a7f310"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "baboon_knowledge_bases",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.Column("description", sa.String(length=500), nullable=True),
        sa.Column("chunk_size", sa.Integer(), nullable=False),
        sa.Column("chunk_overlap", sa.Integer(), nullable=False),
        sa.Column("top_k", sa.Integer(), nullable=False),
        sa.Column("created_by_user_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name"),
    )
    op.create_index(op.f("ix_baboon_knowledge_bases_id"), "baboon_knowledge_bases", ["id"], unique=False)

    op.create_table(
        "baboon_knowledge_base_roles",
        sa.Column("base_id", sa.Integer(), nullable=False),
        sa.Column("role_id", sa.Integer(), nullable=False),
        sa.Column("level", sa.String(length=12), nullable=False),
        sa.CheckConstraint(
            "level IN ('ler', 'contribuir', 'promover')",
            name="ck_baboon_knowledge_base_roles_level",
        ),
        sa.ForeignKeyConstraint(["base_id"], ["baboon_knowledge_bases.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["role_id"], ["roles.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("base_id", "role_id"),
    )
    op.create_index(
        op.f("ix_baboon_knowledge_base_roles_role_id"), "baboon_knowledge_base_roles", ["role_id"], unique=False
    )

    op.create_table(
        "baboon_knowledge_documents",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("base_id", sa.Integer(), nullable=False),
        sa.Column("kind", sa.String(length=10), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("url", sa.Text(), nullable=True),
        sa.Column("content_type", sa.String(length=10), nullable=True),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=True),
        sa.Column("storage_key", sa.String(length=80), nullable=True),
        sa.Column("status", sa.String(length=12), nullable=False),
        sa.Column("status_detail", sa.String(length=500), nullable=True),
        sa.Column("chunk_count", sa.Integer(), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("processing_started_at", sa.DateTime(), nullable=True),
        sa.Column("processed_at", sa.DateTime(), nullable=True),
        sa.Column("created_by_user_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint("kind IN ('arquivo', 'site')", name="ck_baboon_knowledge_documents_kind"),
        sa.CheckConstraint(
            "status IN ('pendente', 'processando', 'pronta', 'falha', 'revogada')",
            name="ck_baboon_knowledge_documents_status",
        ),
        sa.ForeignKeyConstraint(["base_id"], ["baboon_knowledge_bases.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_baboon_knowledge_documents_id"), "baboon_knowledge_documents", ["id"], unique=False)
    op.create_index(
        op.f("ix_baboon_knowledge_documents_base_id"), "baboon_knowledge_documents", ["base_id"], unique=False
    )
    op.create_index(
        op.f("ix_baboon_knowledge_documents_status"), "baboon_knowledge_documents", ["status"], unique=False
    )

    op.create_table(
        "baboon_knowledge_chunks",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("document_id", sa.Integer(), nullable=False),
        sa.Column("base_id", sa.Integer(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("location", sa.String(length=120), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("search_text", sa.Text(), nullable=False),
        sa.Column("search_vector", postgresql.TSVECTOR(), nullable=True),
        sa.ForeignKeyConstraint(["document_id"], ["baboon_knowledge_documents.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["base_id"], ["baboon_knowledge_bases.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_baboon_knowledge_chunks_id"), "baboon_knowledge_chunks", ["id"], unique=False)
    op.create_index(
        op.f("ix_baboon_knowledge_chunks_document_id"), "baboon_knowledge_chunks", ["document_id"], unique=False
    )
    op.create_index(op.f("ix_baboon_knowledge_chunks_base_id"), "baboon_knowledge_chunks", ["base_id"], unique=False)
    op.create_index(
        "ix_baboon_knowledge_chunks_search_vector",
        "baboon_knowledge_chunks",
        ["search_vector"],
        unique=False,
        postgresql_using="gin",
    )

    op.add_column("baboon_assistants", sa.Column("icon", sa.String(length=40), nullable=True))
    op.add_column("baboon_assistants", sa.Column("owner_user_id", sa.Integer(), nullable=True))
    op.create_foreign_key(
        "baboon_assistants_owner_user_id_fkey", "baboon_assistants", "users",
        ["owner_user_id"], ["id"], ondelete="SET NULL",
    )
    op.add_column(
        "baboon_assistants",
        sa.Column("memory_mode", sa.String(length=10), server_default="turns", nullable=False),
    )
    op.add_column("baboon_assistants", sa.Column("memory_turns", sa.Integer(), nullable=True))
    op.add_column(
        "baboon_assistants",
        sa.Column("starter_prompts", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.add_column("baboon_assistants", sa.Column("fallback_model", sa.String(length=80), nullable=True))
    op.add_column(
        "baboon_assistants",
        sa.Column("chat_files_mode", sa.String(length=10), server_default="request", nullable=False),
    )
    op.add_column("baboon_assistants", sa.Column("chat_files_base_id", sa.Integer(), nullable=True))
    op.create_foreign_key(
        "baboon_assistants_chat_files_base_id_fkey", "baboon_assistants", "baboon_knowledge_bases",
        ["chat_files_base_id"], ["id"], ondelete="SET NULL",
    )
    op.add_column("baboon_conversations", sa.Column("memory_summary", sa.Text(), nullable=True))
    op.add_column("baboon_conversations", sa.Column("memory_summary_until", sa.Integer(), nullable=True))

    op.create_table(
        "baboon_assistant_knowledge",
        sa.Column("assistant_id", sa.Integer(), nullable=False),
        sa.Column("base_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["assistant_id"], ["baboon_assistants.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["base_id"], ["baboon_knowledge_bases.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("assistant_id", "base_id"),
    )
    op.create_index(
        op.f("ix_baboon_assistant_knowledge_base_id"), "baboon_assistant_knowledge", ["base_id"], unique=False
    )

    op.create_table(
        "baboon_chat_attachments",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("owner_user_id", sa.Integer(), nullable=False),
        sa.Column("assistant_id", sa.Integer(), nullable=False),
        sa.Column("conversation_id", sa.Integer(), nullable=True),
        sa.Column("message_id", sa.Integer(), nullable=True),
        sa.Column("filename", sa.String(length=255), nullable=False),
        sa.Column("content_type", sa.String(length=10), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("storage_key", sa.String(length=80), nullable=True),
        sa.Column("extracted_text", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=12), nullable=False),
        sa.Column("knowledge_document_id", sa.Integer(), nullable=True),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["owner_user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["assistant_id"], ["baboon_assistants.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["conversation_id"], ["baboon_conversations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["message_id"], ["baboon_messages.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["knowledge_document_id"], ["baboon_knowledge_documents.id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    for coluna in ("id", "owner_user_id", "assistant_id", "conversation_id", "message_id", "expires_at"):
        op.create_index(
            op.f(f"ix_baboon_chat_attachments_{coluna}"), "baboon_chat_attachments", [coluna], unique=False
        )

    op.alter_column("baboon_message_references", "source_id", existing_type=sa.Integer(), nullable=True)
    op.add_column("baboon_message_references", sa.Column("knowledge_document_id", sa.Integer(), nullable=True))
    op.create_foreign_key(
        "baboon_message_references_knowledge_document_id_fkey", "baboon_message_references",
        "baboon_knowledge_documents", ["knowledge_document_id"], ["id"], ondelete="CASCADE",
    )
    op.create_index(
        op.f("ix_baboon_message_references_knowledge_document_id"),
        "baboon_message_references",
        ["knowledge_document_id"],
        unique=False,
    )
    op.create_check_constraint(
        "ck_baboon_message_references_origin",
        "baboon_message_references",
        "source_id IS NOT NULL OR knowledge_document_id IS NOT NULL",
    )

    for nome, padrao in (
        ("knowledge_max_file_mb", "50"),
        ("site_max_mb", "10"),
        ("site_timeout_seconds", "30"),
        ("site_max_redirects", "5"),
        ("attachment_max_mb", "20"),
        ("attachment_max_files", "5"),
        ("attachment_expiry_days", "7"),
        ("attachment_text_max_chars", "100000"),
    ):
        op.add_column(
            "baboon_assistant_settings",
            sa.Column(nome, sa.Integer(), server_default=padrao, nullable=False),
        )
    op.add_column(
        "baboon_assistant_settings",
        sa.Column("attachment_types", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )


def downgrade() -> None:
    for nome in (
        "attachment_types",
        "attachment_text_max_chars",
        "attachment_expiry_days",
        "attachment_max_files",
        "attachment_max_mb",
        "site_max_redirects",
        "site_timeout_seconds",
        "site_max_mb",
        "knowledge_max_file_mb",
    ):
        op.drop_column("baboon_assistant_settings", nome)

    op.drop_constraint("ck_baboon_message_references_origin", "baboon_message_references", type_="check")
    op.drop_index(
        op.f("ix_baboon_message_references_knowledge_document_id"), table_name="baboon_message_references"
    )
    op.drop_constraint(
        "baboon_message_references_knowledge_document_id_fkey", "baboon_message_references", type_="foreignkey"
    )
    op.execute("DELETE FROM baboon_message_references WHERE source_id IS NULL")
    op.drop_column("baboon_message_references", "knowledge_document_id")
    op.alter_column("baboon_message_references", "source_id", existing_type=sa.Integer(), nullable=False)

    for coluna in ("expires_at", "message_id", "conversation_id", "assistant_id", "owner_user_id", "id"):
        op.drop_index(op.f(f"ix_baboon_chat_attachments_{coluna}"), table_name="baboon_chat_attachments")
    op.drop_table("baboon_chat_attachments")

    op.drop_index(op.f("ix_baboon_assistant_knowledge_base_id"), table_name="baboon_assistant_knowledge")
    op.drop_table("baboon_assistant_knowledge")

    op.drop_column("baboon_conversations", "memory_summary_until")
    op.drop_column("baboon_conversations", "memory_summary")
    op.drop_constraint("baboon_assistants_chat_files_base_id_fkey", "baboon_assistants", type_="foreignkey")
    op.drop_constraint("baboon_assistants_owner_user_id_fkey", "baboon_assistants", type_="foreignkey")
    for nome in (
        "chat_files_base_id",
        "chat_files_mode",
        "fallback_model",
        "starter_prompts",
        "memory_turns",
        "memory_mode",
        "owner_user_id",
        "icon",
    ):
        op.drop_column("baboon_assistants", nome)

    op.drop_index("ix_baboon_knowledge_chunks_search_vector", table_name="baboon_knowledge_chunks")
    op.drop_index(op.f("ix_baboon_knowledge_chunks_base_id"), table_name="baboon_knowledge_chunks")
    op.drop_index(op.f("ix_baboon_knowledge_chunks_document_id"), table_name="baboon_knowledge_chunks")
    op.drop_index(op.f("ix_baboon_knowledge_chunks_id"), table_name="baboon_knowledge_chunks")
    op.drop_table("baboon_knowledge_chunks")

    op.drop_index(op.f("ix_baboon_knowledge_documents_status"), table_name="baboon_knowledge_documents")
    op.drop_index(op.f("ix_baboon_knowledge_documents_base_id"), table_name="baboon_knowledge_documents")
    op.drop_index(op.f("ix_baboon_knowledge_documents_id"), table_name="baboon_knowledge_documents")
    op.drop_table("baboon_knowledge_documents")

    op.drop_index(op.f("ix_baboon_knowledge_base_roles_role_id"), table_name="baboon_knowledge_base_roles")
    op.drop_table("baboon_knowledge_base_roles")

    op.drop_index(op.f("ix_baboon_knowledge_bases_id"), table_name="baboon_knowledge_bases")
    op.drop_table("baboon_knowledge_bases")
