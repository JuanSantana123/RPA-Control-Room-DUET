"""add global variables, their history and declared variable names

Revision ID: a3c9e5f17b20
Revises: e6c2f8a4b1d9
Create Date: 2026-12-15

- global_variables: values set once in the Lion and handed to the
  robots that declare them in savannaz-variables.json.
- global_variable_events: create/update/delete history; keeps the name
  instead of a foreign key so it survives deletion.
- robot_versions.declared_variables: the names a release declared,
  recorded at publish time. Existing releases get an empty list.
- executions.declared_variables: the names a Development run declared;
  NULL for every other execution.
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "a3c9e5f17b20"
down_revision: str | None = "e6c2f8a4b1d9"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "global_variables",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=64), nullable=False),
        sa.Column("name_normalized", sa.String(length=64), nullable=False),
        sa.Column("value", sa.Text(), nullable=False),
        sa.Column("comment", sa.String(length=500), server_default="", nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("created_by", sa.Integer(), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("updated_by", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["updated_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name_normalized"),
    )
    op.create_index(op.f("ix_global_variables_id"), "global_variables", ["id"], unique=False)

    op.create_table(
        "global_variable_events",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("variable_name", sa.String(length=64), nullable=False),
        sa.Column("action", sa.String(length=16), nullable=False),
        sa.Column("old_value", sa.Text(), nullable=True),
        sa.Column("new_value", sa.Text(), nullable=True),
        sa.Column("old_comment", sa.String(length=500), nullable=True),
        sa.Column("new_comment", sa.String(length=500), nullable=True),
        sa.Column("user_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_global_variable_events_id"), "global_variable_events", ["id"], unique=False)
    op.create_index(
        op.f("ix_global_variable_events_variable_name"),
        "global_variable_events",
        ["variable_name"],
        unique=False,
    )

    # The server default only fills existing releases; new rows get the
    # list from the application, as the model declares.
    op.add_column(
        "robot_versions",
        sa.Column(
            "declared_variables",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
    )
    op.alter_column("robot_versions", "declared_variables", server_default=None)

    op.add_column(
        "executions",
        sa.Column("declared_variables", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("executions", "declared_variables")
    op.drop_column("robot_versions", "declared_variables")
    op.drop_index(op.f("ix_global_variable_events_variable_name"), table_name="global_variable_events")
    op.drop_index(op.f("ix_global_variable_events_id"), table_name="global_variable_events")
    op.drop_table("global_variable_events")
    op.drop_index(op.f("ix_global_variables_id"), table_name="global_variables")
    op.drop_table("global_variables")
