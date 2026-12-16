"""let the Assistants limits be set on screen

Revision ID: d9f3b5c72a18
Revises: c4e8a2f61d57
Create Date: 2026-12-16

- baboon_assistant_settings: single row (id = 1) with the default
  limits of each question and the ceilings. No row means the code
  defaults, so nothing is inserted here.
- baboon_assistants.max_tool_calls / answer_deadline_seconds: optional
  per-assistant overrides (NULL uses the settings).
- baboon_ai_providers.key_in_url: unlocked on screen with a typed
  confirmation; lets a template put {chave} after "?" in
  pedido.caminho.

Downgrade refuses while a provider sends the key in the address or
uses "?" in pedido.caminho: the previous version cannot serve them.
Settings and overrides are dropped (the previous version had fixed
limits).
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = "d9f3b5c72a18"
down_revision: str | None = "c4e8a2f61d57"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "baboon_assistant_settings",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("max_tool_calls", sa.Integer(), nullable=False),
        sa.Column("call_timeout_seconds", sa.Integer(), nullable=False),
        sa.Column("answer_deadline_seconds", sa.Integer(), nullable=False),
        sa.Column("max_response_mb", sa.Integer(), nullable=False),
        sa.Column("questions_per_minute", sa.Integer(), nullable=False),
        sa.Column("ceiling_tool_calls", sa.Integer(), nullable=False),
        sa.Column("ceiling_deadline_seconds", sa.Integer(), nullable=False),
        sa.Column("ceiling_response_mb", sa.Integer(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("updated_by_user_id", sa.Integer(), nullable=True),
        sa.CheckConstraint("id = 1", name="ck_baboon_assistant_settings_single_row"),
        sa.ForeignKeyConstraint(["updated_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.add_column("baboon_assistants", sa.Column("max_tool_calls", sa.Integer(), nullable=True))
    op.add_column("baboon_assistants", sa.Column("answer_deadline_seconds", sa.Integer(), nullable=True))
    op.add_column(
        "baboon_ai_providers",
        sa.Column("key_in_url", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )


def downgrade() -> None:
    connection = op.get_bind()
    blocked = connection.execute(
        sa.text(
            "SELECT count(*) FROM baboon_ai_providers "
            "WHERE key_in_url OR position('?' IN template->'pedido'->>'caminho') > 0"
        )
    ).scalar()
    if blocked:
        raise RuntimeError(
            f"{blocked} AI provider(s) send the key in the address or use '?' in pedido.caminho; "
            "the previous version cannot serve them. Change their template (or delete them) before downgrading."
        )
    op.drop_column("baboon_ai_providers", "key_in_url")
    op.drop_column("baboon_assistants", "answer_deadline_seconds")
    op.drop_column("baboon_assistants", "max_tool_calls")
    op.drop_table("baboon_assistant_settings")
