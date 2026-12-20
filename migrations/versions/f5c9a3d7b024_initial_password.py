"""Initial password: expiry that also marks a pending first access

Revision ID: f5c9a3d7b024
Revises: e4b8f2c6a913
Create Date: 2026-12-20

NULL means the person already signed in or the password has no expiry,
so existing users see no change. Downgrade drops the column.
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = "f5c9a3d7b024"
down_revision: str | None = "e4b8f2c6a913"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("users", sa.Column("initial_password_expires_at", sa.DateTime(), nullable=True))


def downgrade() -> None:
    op.drop_column("users", "initial_password_expires_at")
