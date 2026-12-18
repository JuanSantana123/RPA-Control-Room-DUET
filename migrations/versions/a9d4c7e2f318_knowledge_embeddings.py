"""knowledge embeddings and vector stores

Revision ID: a9d4c7e2f318
Revises: e7f3a9c1b825
Create Date: 2026-12-17

- baboon_ai_providers.purpose: 'conversa' (answers in agents, the only
  use until now, so every existing row gets it) or 'embeddings' (turns
  knowledge chunks into vectors).
- baboon_vector_stores: where the vectors of a base live. 'lion' is the
  Lion's own separate database with pgvector (address from the server
  configuration, never from the screen), 'postgres' is another PostgreSQL
  with pgvector, 'http' is any service through an editable JSON template.
  One 'lion' row is created here so a base can pick it.
- baboon_knowledge_bases: optional semantic search per base (provider,
  model, vector store, dimensions and a generation counter that goes up
  on every change so the old vectors are cleaned up).
- baboon_knowledge_documents: vector state, kept apart from the reading
  state.
- baboon_vector_cleanup: vectors waiting to be deleted in a vector store.

This revision never needs pgvector: the vectors themselves are stored in
the vector store, not in the main database.

Downgrade drops the new tables and columns. Vector settings and the
cleanup queue are lost; the vectors in the vector stores are not touched.
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "a9d4c7e2f318"
down_revision: str | None = "e7f3a9c1b825"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "baboon_ai_providers",
        sa.Column("purpose", sa.String(length=12), server_default="conversa", nullable=False),
    )
    op.create_check_constraint(
        "ck_baboon_ai_providers_purpose", "baboon_ai_providers", "purpose IN ('conversa', 'embeddings')"
    )

    op.create_table(
        "baboon_vector_stores",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.Column("kind", sa.String(length=10), nullable=False),
        sa.Column("base_url", sa.String(length=300), nullable=True),
        sa.Column("template", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("api_key_encrypted", sa.Text(), nullable=True),
        sa.Column("vault_credential_id", sa.Integer(), nullable=True),
        sa.Column("vault_field_name", sa.Text(), nullable=True),
        sa.Column("key_in_url", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("call_via", sa.String(length=12), server_default="lion", nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("updated_by_user_id", sa.Integer(), nullable=True),
        sa.CheckConstraint("kind IN ('lion', 'postgres', 'http')", name="ck_baboon_vector_stores_kind"),
        sa.CheckConstraint("call_via IN ('lion', 'maquinas_ia')", name="ck_baboon_vector_stores_call_via"),
        sa.ForeignKeyConstraint(["updated_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["vault_credential_id"], ["vault_credentials.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name"),
    )
    op.create_index(op.f("ix_baboon_vector_stores_id"), "baboon_vector_stores", ["id"], unique=False)
    op.execute(
        "INSERT INTO baboon_vector_stores (name, kind, call_via, key_in_url, created_at, updated_at) "
        "VALUES ('Lion (pgvector)', 'lion', 'lion', false, now() at time zone 'utc', now() at time zone 'utc')"
    )

    op.create_table(
        "baboon_vector_cleanup",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("vector_store_id", sa.Integer(), nullable=False),
        sa.Column("collection", sa.String(length=120), nullable=False),
        sa.Column("document_id", sa.Integer(), nullable=True),
        sa.Column("attempts", sa.Integer(), server_default="0", nullable=False),
        sa.Column("last_error", sa.String(length=300), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["vector_store_id"], ["baboon_vector_stores.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_baboon_vector_cleanup_id"), "baboon_vector_cleanup", ["id"], unique=False)
    op.create_index(
        op.f("ix_baboon_vector_cleanup_vector_store_id"), "baboon_vector_cleanup", ["vector_store_id"], unique=False
    )

    op.add_column(
        "baboon_knowledge_bases",
        sa.Column("semantic_enabled", sa.Boolean(), server_default="false", nullable=False),
    )
    op.add_column("baboon_knowledge_bases", sa.Column("embedding_provider_id", sa.Integer(), nullable=True))
    op.add_column("baboon_knowledge_bases", sa.Column("embedding_model", sa.String(length=80), nullable=True))
    op.add_column("baboon_knowledge_bases", sa.Column("vector_store_id", sa.Integer(), nullable=True))
    op.add_column("baboon_knowledge_bases", sa.Column("embedding_dimensions", sa.Integer(), nullable=True))
    op.add_column(
        "baboon_knowledge_bases",
        sa.Column("vector_generation", sa.Integer(), server_default="0", nullable=False),
    )
    op.create_index(
        op.f("ix_baboon_knowledge_bases_embedding_provider_id"),
        "baboon_knowledge_bases", ["embedding_provider_id"], unique=False,
    )
    op.create_index(
        op.f("ix_baboon_knowledge_bases_vector_store_id"), "baboon_knowledge_bases", ["vector_store_id"], unique=False
    )
    op.create_foreign_key(
        "fk_baboon_knowledge_bases_embedding_provider_id", "baboon_knowledge_bases", "baboon_ai_providers",
        ["embedding_provider_id"], ["id"], ondelete="RESTRICT",
    )
    op.create_foreign_key(
        "fk_baboon_knowledge_bases_vector_store_id", "baboon_knowledge_bases", "baboon_vector_stores",
        ["vector_store_id"], ["id"], ondelete="RESTRICT",
    )

    op.add_column(
        "baboon_knowledge_documents",
        sa.Column("vector_status", sa.String(length=12), server_default="desligada", nullable=False),
    )
    op.add_column("baboon_knowledge_documents", sa.Column("vector_detail", sa.String(length=500), nullable=True))
    op.add_column(
        "baboon_knowledge_documents",
        sa.Column("vector_attempts", sa.Integer(), server_default="0", nullable=False),
    )
    op.add_column("baboon_knowledge_documents", sa.Column("vector_started_at", sa.DateTime(), nullable=True))
    op.create_check_constraint(
        "ck_baboon_knowledge_documents_vector_status", "baboon_knowledge_documents",
        "vector_status IN ('desligada', 'pendente', 'processando', 'pronta', 'falha')",
    )
    op.create_index(
        op.f("ix_baboon_knowledge_documents_vector_status"),
        "baboon_knowledge_documents", ["vector_status"], unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_baboon_knowledge_documents_vector_status"), table_name="baboon_knowledge_documents")
    op.drop_constraint(
        "ck_baboon_knowledge_documents_vector_status", "baboon_knowledge_documents", type_="check"
    )
    op.drop_column("baboon_knowledge_documents", "vector_started_at")
    op.drop_column("baboon_knowledge_documents", "vector_attempts")
    op.drop_column("baboon_knowledge_documents", "vector_detail")
    op.drop_column("baboon_knowledge_documents", "vector_status")

    op.drop_constraint("fk_baboon_knowledge_bases_vector_store_id", "baboon_knowledge_bases", type_="foreignkey")
    op.drop_constraint(
        "fk_baboon_knowledge_bases_embedding_provider_id", "baboon_knowledge_bases", type_="foreignkey"
    )
    op.drop_index(op.f("ix_baboon_knowledge_bases_vector_store_id"), table_name="baboon_knowledge_bases")
    op.drop_index(op.f("ix_baboon_knowledge_bases_embedding_provider_id"), table_name="baboon_knowledge_bases")
    op.drop_column("baboon_knowledge_bases", "vector_generation")
    op.drop_column("baboon_knowledge_bases", "embedding_dimensions")
    op.drop_column("baboon_knowledge_bases", "vector_store_id")
    op.drop_column("baboon_knowledge_bases", "embedding_model")
    op.drop_column("baboon_knowledge_bases", "embedding_provider_id")
    op.drop_column("baboon_knowledge_bases", "semantic_enabled")

    op.drop_index(op.f("ix_baboon_vector_cleanup_vector_store_id"), table_name="baboon_vector_cleanup")
    op.drop_index(op.f("ix_baboon_vector_cleanup_id"), table_name="baboon_vector_cleanup")
    op.drop_table("baboon_vector_cleanup")
    op.drop_index(op.f("ix_baboon_vector_stores_id"), table_name="baboon_vector_stores")
    op.drop_table("baboon_vector_stores")

    op.drop_constraint("ck_baboon_ai_providers_purpose", "baboon_ai_providers", type_="check")
    op.drop_column("baboon_ai_providers", "purpose")
