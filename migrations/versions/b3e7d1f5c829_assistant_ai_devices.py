"""let each assistant choose the AI machines it runs on

Revision ID: b3e7d1f5c829
Revises: a6c2e8f41b93
Create Date: 2026-12-16

- baboon_assistant_devices: link between an assistant and the AI
  Devices (agents) it may route to. A new machine never joins an
  assistant by itself.

No data is copied: existing assistants start with no machine. A
published assistant without machines stops answering until someone
chooses machines and publishes again (decided by the product owner).

Downgrade drops the table: the previous version routed every question
to any AI Device.
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = "b3e7d1f5c829"
down_revision: str | None = "a6c2e8f41b93"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "baboon_assistant_devices",
        sa.Column("assistant_id", sa.Integer(), nullable=False),
        sa.Column("agent_id", sa.String(), nullable=False),
        sa.ForeignKeyConstraint(["assistant_id"], ["baboon_assistants.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["agent_id"], ["agents.agent_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("assistant_id", "agent_id"),
    )
    op.create_index(
        op.f("ix_baboon_assistant_devices_agent_id"), "baboon_assistant_devices", ["agent_id"], unique=False
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_baboon_assistant_devices_agent_id"), table_name="baboon_assistant_devices")
    op.drop_table("baboon_assistant_devices")
