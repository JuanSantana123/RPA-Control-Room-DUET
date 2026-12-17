"""let the Assistants settings set how long each Fontes operation runs

Revision ID: a6c2e8f41b93
Revises: f4b8d2c6a713
Create Date: 2026-12-16

- baboon_assistant_settings: source_tool_timeout_seconds (20),
  source_answer_timeout_seconds (150) and
  source_download_timeout_seconds (60). The defaults are the values the
  code used before, so an existing row keeps the same behaviour.

Downgrade drops the columns: the previous version had these times
fixed in code.
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = "a6c2e8f41b93"
down_revision: str | None = "f4b8d2c6a713"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_COLUNAS = (
    ("source_tool_timeout_seconds", "20"),
    ("source_answer_timeout_seconds", "150"),
    ("source_download_timeout_seconds", "60"),
)


def upgrade() -> None:
    for nome, padrao in _COLUNAS:
        op.add_column(
            "baboon_assistant_settings",
            sa.Column(nome, sa.Integer(), nullable=False, server_default=padrao),
        )


def downgrade() -> None:
    for nome, _ in reversed(_COLUNAS):
        op.drop_column("baboon_assistant_settings", nome)
