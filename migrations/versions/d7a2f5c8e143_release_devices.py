"""AI machines of each published agent version

Revision ID: d7a2f5c8e143
Revises: c4e9a7d2f618
Create Date: 2026-12-18

- baboon_assistant_release_devices: machines of a published version and
  how far their preparation went (packages and libraries installed).
- baboon_assistants.pending_release_id / pending_mode: version waiting
  for its machines ("all" of them or "any" of them) before going live.

Versions published before this table have no rows: the list inside the
version copy keeps being used until the Control Room creates the rows.
Downgrade drops the table and the columns; the copies are not touched.
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = "d7a2f5c8e143"
down_revision: str | None = "c4e9a7d2f618"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

FK_PENDING = "fk_baboon_assistants_pending_release"


def upgrade() -> None:
    op.create_table(
        "baboon_assistant_release_devices",
        sa.Column("release_id", sa.Integer(), nullable=False),
        sa.Column("agent_id", sa.String(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("run_mode", sa.String(length=20), nullable=True),
        sa.Column("error_code", sa.String(length=60), nullable=True),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("next_attempt_at", sa.DateTime(), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint(
            "status IN ('pendente', 'instalando', 'pronta', 'falhou')",
            name="ck_baboon_release_device_status",
        ),
        sa.ForeignKeyConstraint(["release_id"], ["baboon_assistant_releases.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["agent_id"], ["agents.agent_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("release_id", "agent_id"),
    )
    op.create_index(
        "ix_baboon_assistant_release_devices_agent_id", "baboon_assistant_release_devices", ["agent_id"]
    )
    op.add_column("baboon_assistants", sa.Column("pending_release_id", sa.Integer(), nullable=True))
    op.add_column("baboon_assistants", sa.Column("pending_mode", sa.String(length=10), nullable=True))
    op.create_foreign_key(
        FK_PENDING, "baboon_assistants", "baboon_assistant_releases",
        ["pending_release_id"], ["id"], ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint(FK_PENDING, "baboon_assistants", type_="foreignkey")
    op.drop_column("baboon_assistants", "pending_mode")
    op.drop_column("baboon_assistants", "pending_release_id")
    op.drop_index(
        "ix_baboon_assistant_release_devices_agent_id", table_name="baboon_assistant_release_devices"
    )
    op.drop_table("baboon_assistant_release_devices")
