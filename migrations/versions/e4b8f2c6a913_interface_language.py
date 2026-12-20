"""Interface language: company default and per-user choice

Revision ID: e4b8f2c6a913
Revises: d2a7c9e4b618
Create Date: 2026-12-20

- locale_settings: one row with the default language. No row means pt-BR.
- users.locale: NULL follows the default, so existing users see no change.

Downgrade drops both; the interface goes back to Portuguese only.
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = "e4b8f2c6a913"
down_revision: str | None = "d2a7c9e4b618"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "locale_settings",
        sa.Column("id", sa.Integer(), autoincrement=False, nullable=False),
        sa.Column("default_locale", sa.String(length=16), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("updated_by", sa.Integer(), nullable=True),
        sa.CheckConstraint("id = 1", name="ck_locale_settings_single_row"),
        sa.ForeignKeyConstraint(["updated_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.add_column("users", sa.Column("locale", sa.String(length=16), nullable=True))


def downgrade() -> None:
    op.drop_column("users", "locale")
    op.drop_table("locale_settings")
