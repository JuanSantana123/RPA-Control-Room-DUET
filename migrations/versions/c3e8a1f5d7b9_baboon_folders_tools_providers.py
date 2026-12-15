"""baboon assistant folders, source capabilities and openai-compatible providers

Revision ID: c3e8a1f5d7b9
Revises: b7d2f9a4c1e8
Create Date: 2026-12-14
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = "c3e8a1f5d7b9"
down_revision: str | None = "b7d2f9a4c1e8"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """
    Acrescenta, sem apagar nada:

        - pastas e subpastas para organizar assistentes;
        - o que cada versão de Fonte oferece (funções/ferramentas,
          responder, baixar), lido na publicação;
        - provedor de IA no formato da OpenAI, com endereço da API.

    Versões já publicadas ficam com capabilities_json NULL e
    continuam valendo como "buscar" + "baixar".
    """

    # ========================================================
    # PROVEDORES: NOVO TIPO E ENDEREÇO
    # ========================================================

    op.drop_constraint("ck_baboon_ai_providers_kind", "baboon_ai_providers", type_="check")
    op.create_check_constraint(
        "ck_baboon_ai_providers_kind",
        "baboon_ai_providers",
        "kind IN ('anthropic', 'openai_compatible')",
    )
    op.add_column("baboon_ai_providers", sa.Column("base_url", sa.String(length=300), nullable=True))

    # ========================================================
    # VERSÕES DE FONTE: O QUE O fonte.py OFERECE
    # ========================================================

    op.add_column("baboon_source_versions", sa.Column("capabilities_json", sa.Text(), nullable=True))

    # ========================================================
    # PASTAS DOS ASSISTENTES
    # ========================================================

    op.create_table(
        "baboon_assistant_folders",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.Column("parent_id", sa.Integer(), nullable=True),
        sa.Column("created_by_user_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["parent_id"], ["baboon_assistant_folders.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_baboon_assistant_folders_id"), "baboon_assistant_folders", ["id"], unique=False)
    op.create_index(
        op.f("ix_baboon_assistant_folders_parent_id"), "baboon_assistant_folders", ["parent_id"], unique=False
    )

    # Assistentes existentes ficam na raiz (NULL).
    op.add_column("baboon_assistants", sa.Column("folder_id", sa.Integer(), nullable=True))
    op.create_foreign_key(
        "fk_baboon_assistants_folder_id",
        "baboon_assistants",
        "baboon_assistant_folders",
        ["folder_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_index(op.f("ix_baboon_assistants_folder_id"), "baboon_assistants", ["folder_id"], unique=False)


def downgrade() -> None:
    """
    Volta ao esquema anterior.

    Perde a organização em pastas (os assistentes continuam) e
    remove os provedores no formato da OpenAI, que a versão
    anterior não sabe usar: os assistentes ligados a eles ficam
    sem provedor e despublicados.
    """

    op.drop_index(op.f("ix_baboon_assistants_folder_id"), table_name="baboon_assistants")
    op.drop_constraint("fk_baboon_assistants_folder_id", "baboon_assistants", type_="foreignkey")
    op.drop_column("baboon_assistants", "folder_id")

    op.drop_index(op.f("ix_baboon_assistant_folders_parent_id"), table_name="baboon_assistant_folders")
    op.drop_index(op.f("ix_baboon_assistant_folders_id"), table_name="baboon_assistant_folders")
    op.drop_table("baboon_assistant_folders")

    op.drop_column("baboon_source_versions", "capabilities_json")

    op.execute(
        "UPDATE baboon_assistants SET published = false, provider_id = NULL "
        "WHERE provider_id IN (SELECT id FROM baboon_ai_providers WHERE kind <> 'anthropic')"
    )
    op.execute("DELETE FROM baboon_ai_providers WHERE kind <> 'anthropic'")
    op.drop_column("baboon_ai_providers", "base_url")
    op.drop_constraint("ck_baboon_ai_providers_kind", "baboon_ai_providers", type_="check")
    op.create_check_constraint(
        "ck_baboon_ai_providers_kind",
        "baboon_ai_providers",
        "kind IN ('anthropic')",
    )
