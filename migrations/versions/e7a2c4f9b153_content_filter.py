"""content filter for agents

Revision ID: e7a2c4f9b153
Revises: c3e8b5d1a742
Create Date: 2026-12-18

- baboon_assistant_settings.content_filter: company filter (blocked terms
  and what to hide: cpf, email, cartao), checked by code on every question
  and answer of every agent.
- baboon_assistants.content_filter: per-agent filter added to the
  company one (blocked terms, what to hide, topic terms). Part of the
  published version.

Both columns are nullable JSONB; empty means no filter, so existing rows
keep today's behavior. Downgrade drops the columns (filters are lost).
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "e7a2c4f9b153"
down_revision: str | None = "c3e8b5d1a742"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "baboon_assistant_settings",
        sa.Column("content_filter", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.add_column(
        "baboon_assistants",
        sa.Column("content_filter", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("baboon_assistants", "content_filter")
    op.drop_column("baboon_assistant_settings", "content_filter")
