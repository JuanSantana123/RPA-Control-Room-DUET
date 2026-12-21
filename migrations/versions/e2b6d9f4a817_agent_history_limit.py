"""Agents: optional size limit for the conversation history sent to the AI

Revision ID: e2b6d9f4a817
Revises: d8a3f1c6b274
Create Date: 2026-12-21

Additive only. NULL keeps today's behavior (only the number of
messages limits the history). Downgrade drops the column.
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = "e2b6d9f4a817"
down_revision: str | None = "d8a3f1c6b274"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("baboon_assistants", sa.Column("history_max_chars", sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column("baboon_assistants", "history_max_chars")
