"""E-mail alert when an AI budget reaches its limit.

Revision ID: b8e1c4f7a359
Revises: a5d9b3e8f246
Create Date: 2026-12-21

Every existing budget starts with the e-mail off. Downgrade drops the
saved recipients and texts.
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = "b8e1c4f7a359"
down_revision: str | None = "a5d9b3e8f246"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TABLE = "baboon_ai_budgets"


def upgrade() -> None:
    op.add_column(_TABLE, sa.Column("email_enabled", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.alter_column(_TABLE, "email_enabled", server_default=None)
    op.add_column(_TABLE, sa.Column("email_to", sa.JSON(), nullable=True))
    op.add_column(_TABLE, sa.Column("email_subject", sa.String(200), nullable=True))
    op.add_column(_TABLE, sa.Column("email_body", sa.Text(), nullable=True))
    op.add_column(_TABLE, sa.Column("email_period", sa.DateTime(), nullable=True))
    op.add_column(_TABLE, sa.Column("email_status", sa.String(10), nullable=True))
    op.add_column(_TABLE, sa.Column("email_attempts", sa.Integer(), nullable=False, server_default="0"))
    op.alter_column(_TABLE, "email_attempts", server_default=None)
    op.add_column(_TABLE, sa.Column("email_attempted_at", sa.DateTime(), nullable=True))
    op.create_check_constraint(
        "ck_baboon_ai_budget_email_status", _TABLE,
        "email_status IS NULL OR email_status IN ('sending', 'sent', 'partial', 'failed')",
    )


def downgrade() -> None:
    op.drop_constraint("ck_baboon_ai_budget_email_status", _TABLE, type_="check")
    for coluna in (
        "email_attempted_at", "email_attempts", "email_status", "email_period",
        "email_body", "email_subject", "email_to", "email_enabled",
    ):
        op.drop_column(_TABLE, coluna)
