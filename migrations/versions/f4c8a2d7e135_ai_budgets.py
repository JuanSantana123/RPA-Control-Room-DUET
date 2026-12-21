"""Agents: AI budgets by agent, folder or whole installation

Revision ID: f4c8a2d7e135
Revises: e2b6d9f4a817
Create Date: 2026-12-21

Additive only. An empty table keeps today's behavior (no limit).
Downgrade drops the table.
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = "f4c8a2d7e135"
down_revision: str | None = "e2b6d9f4a817"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "baboon_ai_budgets",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("scope", sa.String(10), nullable=False),
        sa.Column(
            "assistant_id", sa.Integer(), sa.ForeignKey("baboon_assistants.id", ondelete="CASCADE"), nullable=True,
        ),
        sa.Column(
            "folder_id", sa.Integer(), sa.ForeignKey("baboon_assistant_folders.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column("period", sa.String(10), nullable=False),
        sa.Column("unit", sa.String(10), nullable=False),
        sa.Column("currency", sa.String(3), nullable=True),
        sa.Column("limit_value", sa.Numeric(20, 6), nullable=False),
        sa.Column("action", sa.String(10), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint("scope IN ('agent', 'folder', 'global')", name="ck_baboon_ai_budget_scope"),
        sa.CheckConstraint("period IN ('day', 'month')", name="ck_baboon_ai_budget_period"),
        sa.CheckConstraint("unit IN ('tokens', 'money')", name="ck_baboon_ai_budget_unit"),
        sa.CheckConstraint("action IN ('warn', 'block')", name="ck_baboon_ai_budget_action"),
        sa.CheckConstraint("limit_value > 0", name="ck_baboon_ai_budget_limit"),
    )
    op.create_index("ix_baboon_ai_budgets_id", "baboon_ai_budgets", ["id"])
    op.create_index("ix_baboon_ai_budgets_assistant_id", "baboon_ai_budgets", ["assistant_id"])
    op.create_index("ix_baboon_ai_budgets_folder_id", "baboon_ai_budgets", ["folder_id"])


def downgrade() -> None:
    op.drop_table("baboon_ai_budgets")
