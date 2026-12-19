"""fallback AI providers per agent

Revision ID: c4e9a7d2f618
Revises: b8f3d1a6c924
Create Date: 2026-12-18

- baboon_assistants.fallback_providers: ordered list
  [{"provider_id": 2, "model": null}] tried after the main provider
  (and its fallback model) is rate limited, out of credit, out of time
  or unreachable. NULL = none.

Existing agents keep NULL, so behavior stays the same. Downgrade drops
the column.
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "c4e9a7d2f618"
down_revision: str | None = "b8f3d1a6c924"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "baboon_assistants",
        sa.Column("fallback_providers", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("baboon_assistants", "fallback_providers")
