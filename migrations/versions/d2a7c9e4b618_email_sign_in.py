"""E-mail settings and sign-in code by e-mail

Revision ID: d2a7c9e4b618
Revises: b7d3f1a6e294
Create Date: 2026-12-19

- email_settings: one row with the tool's own outgoing mail server. The
  typed secret is encrypted with the Vault master key. A Vault credential
  can be used instead; it is read only when sending.
- users.email / email_normalized / second_factor: existing users keep
  'totp', so their sign-in does not change.
- user_auth_challenges.email_code_*: HMAC of the code, never the code.

Downgrade drops the table and the columns. Users on 'email' go back to
the authenticator and must enroll it on the next sign-in.
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = "d2a7c9e4b618"
down_revision: str | None = "b7d3f1a6e294"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "email_settings",
        sa.Column("id", sa.Integer(), autoincrement=False, nullable=False),
        sa.Column("host", sa.String(length=253), nullable=False),
        sa.Column("port", sa.Integer(), nullable=False),
        sa.Column("security", sa.String(length=16), nullable=False),
        sa.Column("from_name", sa.String(length=120), nullable=False),
        sa.Column("from_address", sa.String(length=254), nullable=False),
        sa.Column("auth_mode", sa.String(length=16), nullable=False),
        sa.Column("username", sa.String(length=254), nullable=False),
        sa.Column("secret_encrypted", sa.Text(), nullable=True),
        sa.Column("vault_credential_id", sa.Integer(), nullable=True),
        sa.Column("vault_username_field", sa.String(length=255), nullable=True),
        sa.Column("vault_secret_field", sa.String(length=255), nullable=True),
        sa.Column("oauth_token_url", sa.String(length=500), nullable=False),
        sa.Column("oauth_client_id", sa.String(length=255), nullable=False),
        sa.Column("oauth_scope", sa.String(length=500), nullable=False),
        sa.Column("code_minutes", sa.Integer(), nullable=False),
        sa.Column("code_attempts", sa.Integer(), nullable=False),
        sa.Column("resend_seconds", sa.Integer(), nullable=False),
        sa.Column("tested_at", sa.DateTime(), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("updated_by", sa.Integer(), nullable=True),
        sa.CheckConstraint("id = 1", name="ck_email_settings_single_row"),
        sa.ForeignKeyConstraint(["vault_credential_id"], ["vault_credentials.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["updated_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.add_column("users", sa.Column("email", sa.String(length=254), nullable=True))
    op.add_column("users", sa.Column("email_normalized", sa.String(length=254), nullable=True))
    op.add_column("users", sa.Column("second_factor", sa.String(length=16), nullable=False, server_default="totp"))
    op.create_unique_constraint("uq_users_email_normalized", "users", ["email_normalized"])
    op.add_column("user_auth_challenges", sa.Column("email_code_hash", sa.String(length=64), nullable=True))
    op.add_column("user_auth_challenges", sa.Column("email_code_expires_at", sa.DateTime(), nullable=True))
    op.add_column("user_auth_challenges", sa.Column("email_sent_at", sa.DateTime(), nullable=True))
    op.add_column(
        "user_auth_challenges", sa.Column("email_sends", sa.Integer(), nullable=False, server_default=sa.text("0"))
    )


def downgrade() -> None:
    op.execute("UPDATE users SET mfa_required = 1 WHERE second_factor = 'email'")
    op.execute("DELETE FROM user_auth_challenges WHERE phase = 'email_code'")
    for column in ("email_sends", "email_sent_at", "email_code_expires_at", "email_code_hash"):
        op.drop_column("user_auth_challenges", column)
    op.drop_constraint("uq_users_email_normalized", "users", type_="unique")
    for column in ("second_factor", "email_normalized", "email"):
        op.drop_column("users", column)
    op.drop_table("email_settings")
