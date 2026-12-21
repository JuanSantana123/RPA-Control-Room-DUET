"""AI usage: input split by part and reason for a blank cost

Revision ID: c4f7a9d2e615
Revises: b7e2c4f9a031
Create Date: 2026-12-21

Additive only. input_parts holds token counts per part of the input
(never text) and no_cost_reason a short code. Rows recorded before this
revision keep both NULL. Downgrade drops the two columns.
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "c4f7a9d2e615"
down_revision: str | None = "b7e2c4f9a031"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("baboon_ai_usage", sa.Column("input_parts", postgresql.JSONB(), nullable=True))
    op.add_column("baboon_ai_usage", sa.Column("no_cost_reason", sa.String(length=20), nullable=True))
    op.create_check_constraint(
        "ck_baboon_ai_usage_no_cost_reason", "baboon_ai_usage",
        "no_cost_reason IN ('modelo_sem_preco', 'parte_sem_preco', 'tokens_desconhecidos')",
    )


def downgrade() -> None:
    op.drop_constraint("ck_baboon_ai_usage_no_cost_reason", "baboon_ai_usage", type_="check")
    op.drop_column("baboon_ai_usage", "no_cost_reason")
    op.drop_column("baboon_ai_usage", "input_parts")
