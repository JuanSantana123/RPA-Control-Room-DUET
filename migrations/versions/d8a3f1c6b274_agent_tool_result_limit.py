"""Agents: optional limit for each tool result sent to the AI

Revision ID: d8a3f1c6b274
Revises: c4f7a9d2e615
Create Date: 2026-12-21

Additive only. NULL keeps today's behavior (the whole result goes to the
AI). Downgrade drops the column.
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = "d8a3f1c6b274"
down_revision: str | None = "c4f7a9d2e615"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("baboon_assistants", sa.Column("tool_result_max_chars", sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column("baboon_assistants", "tool_result_max_chars")
