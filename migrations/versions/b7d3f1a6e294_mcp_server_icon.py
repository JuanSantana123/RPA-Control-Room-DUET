"""Icon sent by the MCP server

Revision ID: b7d3f1a6e294
Revises: c5e8a1d4f962
Create Date: 2026-12-19

- baboon_mcp_servers.icon: small data:image (png, jpeg, webp) read from
  serverInfo.icons in the last connection test. NULL shows the generic
  icon, so existing rows keep their behavior. Downgrade drops the column.
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = "b7d3f1a6e294"
down_revision: str | None = "c5e8a1d4f962"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("baboon_mcp_servers", sa.Column("icon", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("baboon_mcp_servers", "icon")
