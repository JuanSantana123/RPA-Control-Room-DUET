"""Customer PDF readers sent as a ZIP

Revision ID: c5e8a1d4f962
Revises: a3d6f2b8c471
Create Date: 2026-12-19

- baboon_pdf_reader_packages: readers sent by the customer (leitor.py
  in a ZIP). They run only on an AI device.
- baboon_assistant_settings.pdf_reader also accepts 'proprio', with
  pdf_reader_package_id (RESTRICT: a reader in use cannot be deleted).
- baboon_assistant_settings.pdf_reader_timeout_seconds: time to read one
  PDF on an AI device. Default 300, the fixed value used before.

Existing rows keep their behavior. Downgrade moves 'proprio' back to
'pypdf' and drops the list of readers; the ZIP files stay on disk.
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = "c5e8a1d4f962"
down_revision: str | None = "a3d6f2b8c471"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TABLE = "baboon_assistant_settings"
_CHECK = "ck_baboon_assistant_settings_pdf_reader"
_FK = "baboon_assistant_settings_pdf_reader_package_id_fkey"


def upgrade() -> None:
    op.create_table(
        "baboon_pdf_reader_packages",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("created_by_user_id", sa.Integer(), nullable=True),
        sa.Column("created_by_username", sa.String(length=100), nullable=False),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("sha256", name="uq_baboon_pdf_reader_packages_sha256"),
    )
    op.create_index(
        "uq_baboon_pdf_reader_packages_name", "baboon_pdf_reader_packages", [sa.text("lower(name)")], unique=True
    )
    op.add_column(_TABLE, sa.Column("pdf_reader_package_id", sa.Integer(), nullable=True))
    op.create_foreign_key(
        _FK, _TABLE, "baboon_pdf_reader_packages", ["pdf_reader_package_id"], ["id"], ondelete="RESTRICT"
    )
    op.add_column(
        _TABLE, sa.Column("pdf_reader_timeout_seconds", sa.Integer(), server_default="300", nullable=False)
    )
    op.drop_constraint(_CHECK, _TABLE, type_="check")
    op.create_check_constraint(
        _CHECK, _TABLE, "pdf_reader IN ('pypdf', 'pdfminer', 'pypdfium2', 'externo', 'proprio')"
    )


def downgrade() -> None:
    op.execute(f"UPDATE {_TABLE} SET pdf_reader = 'pypdf' WHERE pdf_reader = 'proprio'")
    op.drop_constraint(_CHECK, _TABLE, type_="check")
    op.create_check_constraint(_CHECK, _TABLE, "pdf_reader IN ('pypdf', 'pdfminer', 'pypdfium2', 'externo')")
    op.drop_column(_TABLE, "pdf_reader_timeout_seconds")
    op.drop_constraint(_FK, _TABLE, type_="foreignkey")
    op.drop_column(_TABLE, "pdf_reader_package_id")
    op.drop_index("uq_baboon_pdf_reader_packages_name", table_name="baboon_pdf_reader_packages")
    op.drop_table("baboon_pdf_reader_packages")
