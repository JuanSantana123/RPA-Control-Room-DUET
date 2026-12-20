"""Email sign-in values from global variables

Revision ID: a6d1e8b3c057
Revises: f5c9a3d7b024
Create Date: 2026-12-20

Stores only the variable names; the values are read when sending.
Downgrade drops the columns, so settings that used a variable lose their
secret: they go back to "not tested" instead of looking ready.
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = "a6d1e8b3c057"
down_revision: str | None = "f5c9a3d7b024"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("email_settings", sa.Column("username_variable", sa.String(length=64), nullable=True))
    op.add_column("email_settings", sa.Column("secret_variable", sa.String(length=64), nullable=True))


def downgrade() -> None:
    op.execute("UPDATE email_settings SET tested_at = NULL WHERE secret_variable IS NOT NULL")
    op.drop_column("email_settings", "secret_variable")
    op.drop_column("email_settings", "username_variable")
