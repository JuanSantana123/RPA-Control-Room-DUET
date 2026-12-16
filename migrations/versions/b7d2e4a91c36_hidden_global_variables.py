"""let a global variable hide its value

Revision ID: b7d2e4a91c36
Revises: a3c9e5f17b20
Create Date: 2026-12-16

- global_variables.hidden: the value is stored encrypted with the Vault
  master key and never sent in lists, mutations or history.
- global_variable_events.hidden: the event's old/new values are
  encrypted too, so a deleted or unhidden variable keeps a masked past.

Downgrade refuses while a variable is still hidden: the previous version
would hand the encrypted text to robots as if it were the value. Hidden
history values are cleared, because the previous version would show
them as unreadable text.
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = "b7d2e4a91c36"
down_revision: str | None = "a3c9e5f17b20"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "global_variables",
        sa.Column("hidden", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column(
        "global_variable_events",
        sa.Column("hidden", sa.Boolean(), nullable=False, server_default=sa.false()),
    )


def downgrade() -> None:
    connection = op.get_bind()
    hidden = connection.execute(sa.text("SELECT count(*) FROM global_variables WHERE hidden")).scalar()
    if hidden:
        raise RuntimeError(
            f"{hidden} global variable(s) still hide their value. "
            "Show them again in Variáveis before downgrading."
        )
    connection.execute(
        sa.text(
            "UPDATE global_variable_events SET old_value = NULL, new_value = NULL WHERE hidden"
        )
    )
    op.drop_column("global_variable_events", "hidden")
    op.drop_column("global_variables", "hidden")
