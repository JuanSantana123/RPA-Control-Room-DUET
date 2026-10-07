"""create automation templates and project provenance

Revision ID: d1a4c9f27b60
Revises: 3f7938c26387
Create Date: 2026-10-07
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = "d1a4c9f27b60"
down_revision: str | None = "3f7938c26387"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "automation_templates",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=180), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("current_version_id", sa.Integer(), nullable=True),
        sa.Column("created_by", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("is_active", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_automation_templates_id"), "automation_templates", ["id"])
    op.create_index(op.f("ix_automation_templates_name"), "automation_templates", ["name"], unique=True)
    op.create_index(
        op.f("ix_automation_templates_current_version_id"),
        "automation_templates",
        ["current_version_id"],
    )
    op.create_index(op.f("ix_automation_templates_created_by"), "automation_templates", ["created_by"])
    op.create_index(op.f("ix_automation_templates_is_active"), "automation_templates", ["is_active"])

    op.create_table(
        "automation_template_versions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("template_id", sa.Integer(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("filename", sa.String(), nullable=False),
        sa.Column("artifact_path", sa.String(), nullable=False),
        sa.Column("file_hash", sa.String(length=64), nullable=False),
        sa.Column("published_by", sa.Integer(), nullable=False),
        sa.Column("published_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["published_by"], ["users.id"]),
        sa.ForeignKeyConstraint(["template_id"], ["automation_templates.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "template_id",
            "version",
            name="uq_automation_template_versions_template_version",
        ),
    )
    op.create_index(
        op.f("ix_automation_template_versions_id"),
        "automation_template_versions",
        ["id"],
    )
    op.create_index(
        op.f("ix_automation_template_versions_template_id"),
        "automation_template_versions",
        ["template_id"],
    )
    op.create_index(
        op.f("ix_automation_template_versions_version"),
        "automation_template_versions",
        ["version"],
    )
    op.create_index(
        op.f("ix_automation_template_versions_published_by"),
        "automation_template_versions",
        ["published_by"],
    )
    op.create_index(
        op.f("ix_automation_template_versions_published_at"),
        "automation_template_versions",
        ["published_at"],
    )

    op.create_foreign_key(
        "fk_templates_current_version",
        "automation_templates",
        "automation_template_versions",
        ["current_version_id"],
        ["id"],
        ondelete="SET NULL",
    )

    op.add_column("automation_projects", sa.Column("base_template_id", sa.Integer(), nullable=True))
    op.add_column("automation_projects", sa.Column("base_template_name", sa.String(length=180), nullable=True))
    op.add_column("automation_projects", sa.Column("base_template_version_id", sa.Integer(), nullable=True))
    op.add_column("automation_projects", sa.Column("base_template_version", sa.Integer(), nullable=True))
    op.create_foreign_key(
        "fk_projects_base_template",
        "automation_projects",
        "automation_templates",
        ["base_template_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_foreign_key(
        "fk_projects_base_template_version",
        "automation_projects",
        "automation_template_versions",
        ["base_template_version_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index(
        op.f("ix_automation_projects_base_template_id"),
        "automation_projects",
        ["base_template_id"],
    )
    op.create_index(
        op.f("ix_automation_projects_base_template_version_id"),
        "automation_projects",
        ["base_template_version_id"],
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_automation_projects_base_template_version_id"), table_name="automation_projects")
    op.drop_index(op.f("ix_automation_projects_base_template_id"), table_name="automation_projects")
    op.drop_constraint(
        "fk_projects_base_template_version",
        "automation_projects",
        type_="foreignkey",
    )
    op.drop_constraint(
        "fk_projects_base_template",
        "automation_projects",
        type_="foreignkey",
    )
    op.drop_column("automation_projects", "base_template_version")
    op.drop_column("automation_projects", "base_template_version_id")
    op.drop_column("automation_projects", "base_template_name")
    op.drop_column("automation_projects", "base_template_id")

    op.drop_constraint("fk_templates_current_version", "automation_templates", type_="foreignkey")
    op.drop_index(op.f("ix_automation_template_versions_published_at"), table_name="automation_template_versions")
    op.drop_index(op.f("ix_automation_template_versions_published_by"), table_name="automation_template_versions")
    op.drop_index(op.f("ix_automation_template_versions_version"), table_name="automation_template_versions")
    op.drop_index(op.f("ix_automation_template_versions_template_id"), table_name="automation_template_versions")
    op.drop_index(op.f("ix_automation_template_versions_id"), table_name="automation_template_versions")
    op.drop_table("automation_template_versions")
    op.drop_index(op.f("ix_automation_templates_is_active"), table_name="automation_templates")
    op.drop_index(op.f("ix_automation_templates_created_by"), table_name="automation_templates")
    op.drop_index(op.f("ix_automation_templates_current_version_id"), table_name="automation_templates")
    op.drop_index(op.f("ix_automation_templates_name"), table_name="automation_templates")
    op.drop_index(op.f("ix_automation_templates_id"), table_name="automation_templates")
    op.drop_table("automation_templates")
