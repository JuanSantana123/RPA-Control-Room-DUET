"""add agent TLS certificate fingerprint

Revision ID: a3c5e7f9b2d4
Revises: 6b4f27a19c53
Create Date: 2026-12-11
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = "a3c5e7f9b2d4"
down_revision: str | None = "6b4f27a19c53"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "agents",
        sa.Column("tls_cert_sha256", sa.String(length=64), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("agents", "tls_cert_sha256")
