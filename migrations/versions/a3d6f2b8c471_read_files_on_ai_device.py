"""Files and sites read on the AI device by default

Revision ID: a3d6f2b8c471
Revises: e9b4c1d7a350
Create Date: 2026-12-19

baboon_assistant_defaults: single row with the reading place an existing
installation already followed, so the new code default ("cheetah") only
reaches fresh installations. It is written when there are users and the
settings were never saved; saved settings keep their own value.

baboon_knowledge_documents.next_attempt_at: a document waiting for an AI
device is not picked again before this time.

Downgrade drops both. Saved settings are not touched either way.
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = "a3d6f2b8c471"
down_revision: str | None = "e9b4c1d7a350"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "baboon_assistant_defaults",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("pdf_reader_location", sa.String(length=10), nullable=False),
        sa.CheckConstraint("id = 1", name="ck_baboon_assistant_defaults_single_row"),
        sa.CheckConstraint(
            "pdf_reader_location IN ('lion', 'cheetah')",
            name="ck_baboon_assistant_defaults_pdf_reader_location",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.execute(
        "INSERT INTO baboon_assistant_defaults (id, pdf_reader_location) "
        "SELECT 1, 'lion' WHERE EXISTS (SELECT 1 FROM users)"
    )
    op.add_column("baboon_knowledge_documents", sa.Column("next_attempt_at", sa.DateTime(), nullable=True))


def downgrade() -> None:
    op.drop_column("baboon_knowledge_documents", "next_attempt_at")
    op.drop_table("baboon_assistant_defaults")
