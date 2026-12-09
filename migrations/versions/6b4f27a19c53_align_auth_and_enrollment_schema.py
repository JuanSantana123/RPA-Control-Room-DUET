"""Remove duplicate uniqueness constraints on authentication tokens.

Revision ID: 6b4f27a19c53
Revises: f4b1c8d9e762
"""

from alembic import op


revision = "6b4f27a19c53"
down_revision = "f4b1c8d9e762"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Both columns already have a unique index declared in the ORM.
    op.drop_constraint("uq_user_auth_challenges_token_hash", "user_auth_challenges", type_="unique")
    op.drop_constraint("uq_agent_enrollment_grants_grant_hash", "agent_enrollment_grants", type_="unique")


def downgrade() -> None:
    op.create_unique_constraint("uq_agent_enrollment_grants_grant_hash", "agent_enrollment_grants", ["grant_hash"])
    op.create_unique_constraint("uq_user_auth_challenges_token_hash", "user_auth_challenges", ["token_hash"])
