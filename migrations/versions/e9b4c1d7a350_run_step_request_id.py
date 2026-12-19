"""Request id of each agent run step

Revision ID: e9b4c1d7a350
Revises: d7a2f5c8e143
Create Date: 2026-12-18

baboon_assistant_run_steps.request_id: id sent to the machine in that
call, used to fetch the error text the machine keeps. NULL for older
steps and for steps that did not go to a machine. Downgrade drops the
column.
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = "e9b4c1d7a350"
down_revision: str | None = "d7a2f5c8e143"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "baboon_assistant_run_steps",
        sa.Column("request_id", sa.String(length=64), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("baboon_assistant_run_steps", "request_id")
