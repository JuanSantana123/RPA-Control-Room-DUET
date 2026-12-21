"""AI budgets only warn: remove the block option.

Revision ID: a5d9b3e8f246
Revises: f4c8a2d7e135
Create Date: 2026-12-21

Every saved budget is kept and only warns from now on. The provider
account is where spending is really limited.
Downgrade restores the column with every budget set to warn.
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = "a5d9b3e8f246"
down_revision: str | None = "f4c8a2d7e135"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_constraint("ck_baboon_ai_budget_action", "baboon_ai_budgets", type_="check")
    op.drop_column("baboon_ai_budgets", "action")


def downgrade() -> None:
    op.add_column(
        "baboon_ai_budgets", sa.Column("action", sa.String(10), nullable=False, server_default="warn"),
    )
    op.alter_column("baboon_ai_budgets", "action", server_default=None)
    op.create_check_constraint("ck_baboon_ai_budget_action", "baboon_ai_budgets", "action IN ('warn', 'block')")
