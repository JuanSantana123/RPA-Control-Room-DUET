"""agent favorites, new screens switch, run numbers, model and output per agent

Revision ID: c4d2e9a7f310
Revises: b3e7d1f5c829
Create Date: 2026-12-17

- baboon_assistant_favorites: agents each person marked as favorite.
- baboon_assistant_settings.new_screens: the "Telas novas de Agentes"
  switch, off by default.
- baboon_assistant_audit_events.duration_ms / is_draft: filled only for
  chat.ask from now on; older events stay NULL.
- baboon_assistants: model, creativity, output_format, output_schema and
  guardrails. NULL / "text" keep today's behavior.
- baboon_ai_providers.model_options: models an agent may choose.

Downgrade drops the new columns and table; agents go back to the
provider model, free text output and the default guardrails.
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "c4d2e9a7f310"
down_revision: str | None = "b3e7d1f5c829"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "baboon_assistant_favorites",
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("assistant_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["assistant_id"], ["baboon_assistants.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("user_id", "assistant_id"),
    )
    op.create_index(
        op.f("ix_baboon_assistant_favorites_assistant_id"),
        "baboon_assistant_favorites",
        ["assistant_id"],
        unique=False,
    )
    op.add_column(
        "baboon_assistant_settings",
        sa.Column("new_screens", sa.Boolean(), server_default="false", nullable=False),
    )
    op.add_column("baboon_assistant_audit_events", sa.Column("duration_ms", sa.Integer(), nullable=True))
    op.add_column("baboon_assistant_audit_events", sa.Column("is_draft", sa.Boolean(), nullable=True))
    op.add_column("baboon_assistants", sa.Column("model", sa.String(length=80), nullable=True))
    op.add_column("baboon_assistants", sa.Column("creativity", sa.Float(), nullable=True))
    op.add_column(
        "baboon_assistants",
        sa.Column("output_format", sa.String(length=10), server_default="text", nullable=False),
    )
    op.add_column(
        "baboon_assistants",
        sa.Column("output_schema", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.add_column("baboon_assistants", sa.Column("guardrails", sa.Text(), nullable=True))
    op.add_column(
        "baboon_ai_providers",
        sa.Column("model_options", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("baboon_ai_providers", "model_options")
    op.drop_column("baboon_assistants", "guardrails")
    op.drop_column("baboon_assistants", "output_schema")
    op.drop_column("baboon_assistants", "output_format")
    op.drop_column("baboon_assistants", "creativity")
    op.drop_column("baboon_assistants", "model")
    op.drop_column("baboon_assistant_audit_events", "is_draft")
    op.drop_column("baboon_assistant_audit_events", "duration_ms")
    op.drop_column("baboon_assistant_settings", "new_screens")
    op.drop_index(op.f("ix_baboon_assistant_favorites_assistant_id"), table_name="baboon_assistant_favorites")
    op.drop_table("baboon_assistant_favorites")
