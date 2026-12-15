"""add agent AI settings: run mode and questions at the same time

Revision ID: e6c2f8a4b1d9
Revises: d4a7b2e9c1f3
Create Date: 2026-12-15

- ai_run_mode: how an AI Device runs Assistant sources. `sem_tela`
  (default) logs the execution account on without a desktop for each
  question; `sessao_aberta` uses the account's open Windows session.
- ai_max_concurrent: how many sources the Device runs at once
  ("Perguntas ao mesmo tempo"), 1 to 32, default 4.

Existing Devices get the defaults, which match the behavior before this
revision.
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = "e6c2f8a4b1d9"
down_revision: str | None = "d4a7b2e9c1f3"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "agents",
        sa.Column(
            "ai_run_mode",
            sa.String(length=16),
            nullable=False,
            server_default="sem_tela",
        ),
    )
    op.add_column(
        "agents",
        sa.Column(
            "ai_max_concurrent",
            sa.Integer(),
            nullable=False,
            server_default="4",
        ),
    )
    op.create_check_constraint(
        "ck_agents_ai_run_mode",
        "agents",
        "ai_run_mode IN ('sem_tela', 'sessao_aberta')",
    )
    op.create_check_constraint(
        "ck_agents_ai_max_concurrent",
        "agents",
        "ai_max_concurrent BETWEEN 1 AND 32",
    )


def downgrade() -> None:
    op.drop_constraint("ck_agents_ai_max_concurrent", "agents", type_="check")
    op.drop_constraint("ck_agents_ai_run_mode", "agents", type_="check")
    op.drop_column("agents", "ai_max_concurrent")
    op.drop_column("agents", "ai_run_mode")
