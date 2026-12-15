"""add agent workload role (rpa, ai, rpa_ai)

Revision ID: d4a7b2e9c1f3
Revises: c3e8a1f5d7b9
Create Date: 2026-12-14

Every existing Device becomes `rpa`, so robot dispatch keeps its current
behavior. The server default stays so a Device created by older code paths
also lands on `rpa`.
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = "d4a7b2e9c1f3"
down_revision: str | None = "c3e8a1f5d7b9"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "agents",
        sa.Column(
            "workload_role",
            sa.String(length=16),
            nullable=False,
            server_default="rpa",
        ),
    )
    op.create_check_constraint(
        "ck_agents_workload_role",
        "agents",
        "workload_role IN ('rpa', 'ai', 'rpa_ai')",
    )
    op.create_index(
        "ix_agents_workload_role",
        "agents",
        ["workload_role"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_agents_workload_role", table_name="agents")
    op.drop_constraint("ck_agents_workload_role", "agents", type_="check")
    op.drop_column("agents", "workload_role")
