"""pdf reader choice for knowledge bases and chat attachments

Revision ID: b8f3d1a6c924
Revises: e7a2c4f9b153
Create Date: 2026-12-18

- baboon_assistant_settings.pdf_reader_location: where a PDF is read,
  'lion' (the server) or 'cheetah' (an AI machine). Default 'lion'.
- baboon_assistant_settings.pdf_reader: which reader, 'pypdf',
  'pdfminer', 'pypdfium2' or 'externo' (a documents provider).
  Default 'pypdf', the reader the code already tried before.
- baboon_assistant_settings.pdf_reader_provider_id: the documents
  provider used by 'externo' (RESTRICT: the provider cannot be deleted
  while it is the PDF reader).
- baboon_ai_providers.purpose also accepts 'documentos'.
- baboon_assistant_run_steps.kind also accepts 'leitor_pdf' (a PDF read
  on an AI machine).

Existing rows get the defaults, so behavior stays the same. Downgrade
drops the columns; it fails while a 'documentos' provider exists,
instead of deleting it. The 'leitor_pdf' steps (history only) are
removed.
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = "b8f3d1a6c924"
down_revision: str | None = "e7a2c4f9b153"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_KINDS_NEW = "kind IN ('ia', 'fonte', 'conhecimento', 'aprovacao', 'mcp', 'leitor_pdf')"
_KINDS_OLD = "kind IN ('ia', 'fonte', 'conhecimento', 'aprovacao', 'mcp')"


def upgrade() -> None:
    op.add_column(
        "baboon_assistant_settings",
        sa.Column("pdf_reader_location", sa.String(length=10), server_default="lion", nullable=False),
    )
    op.add_column(
        "baboon_assistant_settings",
        sa.Column("pdf_reader", sa.String(length=12), server_default="pypdf", nullable=False),
    )
    op.add_column(
        "baboon_assistant_settings",
        sa.Column("pdf_reader_provider_id", sa.Integer(), nullable=True),
    )
    op.create_foreign_key(
        "baboon_assistant_settings_pdf_reader_provider_id_fkey",
        "baboon_assistant_settings",
        "baboon_ai_providers",
        ["pdf_reader_provider_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_check_constraint(
        "ck_baboon_assistant_settings_pdf_reader_location",
        "baboon_assistant_settings",
        "pdf_reader_location IN ('lion', 'cheetah')",
    )
    op.create_check_constraint(
        "ck_baboon_assistant_settings_pdf_reader",
        "baboon_assistant_settings",
        "pdf_reader IN ('pypdf', 'pdfminer', 'pypdfium2', 'externo')",
    )
    op.drop_constraint("ck_baboon_ai_providers_purpose", "baboon_ai_providers", type_="check")
    op.create_check_constraint(
        "ck_baboon_ai_providers_purpose",
        "baboon_ai_providers",
        "purpose IN ('conversa', 'embeddings', 'documentos')",
    )
    op.drop_constraint("ck_baboon_assistant_run_steps_kind", "baboon_assistant_run_steps", type_="check")
    op.create_check_constraint("ck_baboon_assistant_run_steps_kind", "baboon_assistant_run_steps", _KINDS_NEW)


def downgrade() -> None:
    op.execute("DELETE FROM baboon_assistant_run_steps WHERE kind = 'leitor_pdf'")
    op.drop_constraint("ck_baboon_assistant_run_steps_kind", "baboon_assistant_run_steps", type_="check")
    op.create_check_constraint("ck_baboon_assistant_run_steps_kind", "baboon_assistant_run_steps", _KINDS_OLD)
    op.drop_constraint("ck_baboon_ai_providers_purpose", "baboon_ai_providers", type_="check")
    op.create_check_constraint(
        "ck_baboon_ai_providers_purpose",
        "baboon_ai_providers",
        "purpose IN ('conversa', 'embeddings')",
    )
    op.drop_constraint("ck_baboon_assistant_settings_pdf_reader", "baboon_assistant_settings", type_="check")
    op.drop_constraint(
        "ck_baboon_assistant_settings_pdf_reader_location", "baboon_assistant_settings", type_="check"
    )
    op.drop_constraint(
        "baboon_assistant_settings_pdf_reader_provider_id_fkey", "baboon_assistant_settings", type_="foreignkey"
    )
    op.drop_column("baboon_assistant_settings", "pdf_reader_provider_id")
    op.drop_column("baboon_assistant_settings", "pdf_reader")
    op.drop_column("baboon_assistant_settings", "pdf_reader_location")
