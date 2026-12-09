"""agent enrollment grants

Revision ID: f4b1c8d9e762
Revises: a7c9e4d2f610
Create Date: 2026-10-19
"""

from alembic import op
import sqlalchemy as sa


revision = "f4b1c8d9e762"
down_revision = "a7c9e4d2f610"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "agent_enrollment_grants",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("grant_hash", sa.String(length=64), nullable=False),
        sa.Column("agent_id", sa.String(), nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.Column("consumed_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.ForeignKeyConstraint(["agent_id"], ["agents.agent_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("grant_hash", name="uq_agent_enrollment_grants_grant_hash"),
    )
    op.create_index("ix_agent_enrollment_grants_id", "agent_enrollment_grants", ["id"])
    op.create_index("ix_agent_enrollment_grants_grant_hash", "agent_enrollment_grants", ["grant_hash"], unique=True)
    op.create_index("ix_agent_enrollment_grants_agent_id", "agent_enrollment_grants", ["agent_id"])
    op.create_index("ix_agent_enrollment_grants_expires_at", "agent_enrollment_grants", ["expires_at"])
    op.create_index(
        "uq_agent_enrollment_grants_active_agent",
        "agent_enrollment_grants",
        ["agent_id"],
        unique=True,
        postgresql_where=sa.text("consumed_at IS NULL"),
    )


def downgrade() -> None:
    op.drop_index("uq_agent_enrollment_grants_active_agent", table_name="agent_enrollment_grants")
    op.drop_index("ix_agent_enrollment_grants_expires_at", table_name="agent_enrollment_grants")
    op.drop_index("ix_agent_enrollment_grants_agent_id", table_name="agent_enrollment_grants")
    op.drop_index("ix_agent_enrollment_grants_grant_hash", table_name="agent_enrollment_grants")
    op.drop_index("ix_agent_enrollment_grants_id", table_name="agent_enrollment_grants")
    op.drop_table("agent_enrollment_grants")
