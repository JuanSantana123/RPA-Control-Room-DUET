"""secure access and MFA

Revision ID: a7c9e4d2f610
Revises: e2f6a1c8d4b3
Create Date: 2026-10-12
"""

from alembic import op
import sqlalchemy as sa


revision = "a7c9e4d2f610"
down_revision = "e2f6a1c8d4b3"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Existing accounts retain their current login contract. Defaults are
    # switched afterwards so every newly created account requires MFA.
    op.add_column("users", sa.Column("must_change_password", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("users", sa.Column("mfa_required", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("users", sa.Column("mfa_enabled", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("users", sa.Column("mfa_secret_encrypted", sa.Text(), nullable=True))
    op.add_column("users", sa.Column("mfa_recovery_codes_hashes", sa.Text(), nullable=True))
    op.add_column("users", sa.Column("mfa_enrolled_at", sa.DateTime(), nullable=True))
    op.add_column("users", sa.Column("password_changed_at", sa.DateTime(), nullable=True))
    op.alter_column("users", "mfa_required", server_default="1")

    op.create_table(
        "user_auth_challenges",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("phase", sa.String(length=32), nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("consumed_at", sa.DateTime(), nullable=True),
        sa.Column("pending_secret_encrypted", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("token_hash", name="uq_user_auth_challenges_token_hash"),
    )
    op.create_index("ix_user_auth_challenges_id", "user_auth_challenges", ["id"])
    op.create_index("ix_user_auth_challenges_token_hash", "user_auth_challenges", ["token_hash"], unique=True)
    op.create_index("ix_user_auth_challenges_user_id", "user_auth_challenges", ["user_id"])
    op.create_index("ix_user_auth_challenges_phase", "user_auth_challenges", ["phase"])
    op.create_index("ix_user_auth_challenges_expires_at", "user_auth_challenges", ["expires_at"])


def downgrade() -> None:
    op.drop_index("ix_user_auth_challenges_expires_at", table_name="user_auth_challenges")
    op.drop_index("ix_user_auth_challenges_phase", table_name="user_auth_challenges")
    op.drop_index("ix_user_auth_challenges_user_id", table_name="user_auth_challenges")
    op.drop_index("ix_user_auth_challenges_token_hash", table_name="user_auth_challenges")
    op.drop_index("ix_user_auth_challenges_id", table_name="user_auth_challenges")
    op.drop_table("user_auth_challenges")
    for column in (
        "password_changed_at",
        "mfa_enrolled_at",
        "mfa_recovery_codes_hashes",
        "mfa_secret_encrypted",
        "mfa_enabled",
        "mfa_required",
        "must_change_password",
    ):
        op.drop_column("users", column)
