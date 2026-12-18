"""external MCP servers for agents

Revision ID: c3e8b5d1a742
Revises: a9d4c7e2f318
Create Date: 2026-12-17

- baboon_mcp_servers: external MCP servers (stdio program on the AI
  machine or remote HTTP server). Secrets never live here: they come from
  the Vault or, for per-person login, from baboon_mcp_user_tokens.
- baboon_mcp_server_devices: AI machines allowed to run a server (none =
  the agent's machines).
- baboon_mcp_user_tokens: per-person OAuth tokens, encrypted with the
  Vault master key. Never a password.
- baboon_mcp_oauth_states: per-person logins in progress (state stored as
  a hash, PKCE verifier encrypted, 10 minutes, single use).
- baboon_assistant_mcp_servers: servers and tools chosen in an agent draft.
- baboon_assistant_run_steps.kind accepts 'mcp'.

Downgrade drops the new tables (servers, connected accounts and agent
links are lost) and removes 'mcp' steps before restoring the old check.
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "c3e8b5d1a742"
down_revision: str | None = "a9d4c7e2f318"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_KINDS_OLD = "kind IN ('ia', 'fonte', 'conhecimento', 'aprovacao')"
_KINDS_NEW = "kind IN ('ia', 'fonte', 'conhecimento', 'aprovacao', 'mcp')"


def upgrade() -> None:
    op.create_table(
        "baboon_mcp_servers",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("transport", sa.String(length=10), nullable=False),
        sa.Column("command", sa.String(length=300), nullable=True),
        sa.Column("args", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("env", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("url", sa.String(length=500), nullable=True),
        sa.Column("headers", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("auth_mode", sa.String(length=20), server_default="none", nullable=False),
        sa.Column("auth", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("vault_credential_id", sa.Integer(), nullable=True),
        sa.Column("secret_env", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("timeout_seconds", sa.Integer(), server_default="60", nullable=False),
        sa.Column("protocol_version", sa.String(length=20), nullable=True),
        sa.Column("tools", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("tool_policies", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("tools_updated_at", sa.DateTime(), nullable=True),
        sa.Column("created_by_user_id", sa.Integer(), nullable=True),
        sa.Column("updated_by_user_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint("transport IN ('stdio', 'http')", name="ck_baboon_mcp_servers_transport"),
        sa.CheckConstraint(
            "auth_mode IN ('none', 'vault', 'client_credentials', 'oauth_user')",
            name="ck_baboon_mcp_servers_auth_mode",
        ),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["updated_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["vault_credential_id"], ["vault_credentials.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name"),
    )
    op.create_index(op.f("ix_baboon_mcp_servers_id"), "baboon_mcp_servers", ["id"], unique=False)

    op.create_table(
        "baboon_mcp_server_devices",
        sa.Column("server_id", sa.Integer(), nullable=False),
        sa.Column("agent_id", sa.String(), nullable=False),
        sa.ForeignKeyConstraint(["agent_id"], ["agents.agent_id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["server_id"], ["baboon_mcp_servers.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("server_id", "agent_id"),
    )
    op.create_index(
        op.f("ix_baboon_mcp_server_devices_agent_id"), "baboon_mcp_server_devices", ["agent_id"], unique=False
    )

    op.create_table(
        "baboon_mcp_user_tokens",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("server_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("tokens_encrypted", sa.Text(), nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=True),
        sa.Column("scope", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["server_id"], ["baboon_mcp_servers.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("server_id", "user_id", name="uq_baboon_mcp_user_tokens_server_user"),
    )
    op.create_index(op.f("ix_baboon_mcp_user_tokens_id"), "baboon_mcp_user_tokens", ["id"], unique=False)
    op.create_index(
        op.f("ix_baboon_mcp_user_tokens_server_id"), "baboon_mcp_user_tokens", ["server_id"], unique=False
    )
    op.create_index(op.f("ix_baboon_mcp_user_tokens_user_id"), "baboon_mcp_user_tokens", ["user_id"], unique=False)

    op.create_table(
        "baboon_mcp_oauth_states",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("state_hash", sa.String(length=64), nullable=False),
        sa.Column("server_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("verifier_encrypted", sa.Text(), nullable=False),
        sa.Column("redirect_uri", sa.String(length=500), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["server_id"], ["baboon_mcp_servers.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("state_hash"),
    )
    op.create_index(op.f("ix_baboon_mcp_oauth_states_id"), "baboon_mcp_oauth_states", ["id"], unique=False)
    op.create_index(
        op.f("ix_baboon_mcp_oauth_states_server_id"), "baboon_mcp_oauth_states", ["server_id"], unique=False
    )
    op.create_index(
        op.f("ix_baboon_mcp_oauth_states_user_id"), "baboon_mcp_oauth_states", ["user_id"], unique=False
    )
    op.create_index(
        op.f("ix_baboon_mcp_oauth_states_expires_at"), "baboon_mcp_oauth_states", ["expires_at"], unique=False
    )

    op.create_table(
        "baboon_assistant_mcp_servers",
        sa.Column("assistant_id", sa.Integer(), nullable=False),
        sa.Column("server_id", sa.Integer(), nullable=False),
        sa.Column("tools", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.ForeignKeyConstraint(["assistant_id"], ["baboon_assistants.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["server_id"], ["baboon_mcp_servers.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("assistant_id", "server_id"),
    )
    op.create_index(
        op.f("ix_baboon_assistant_mcp_servers_server_id"), "baboon_assistant_mcp_servers", ["server_id"], unique=False
    )

    op.drop_constraint("ck_baboon_assistant_run_steps_kind", "baboon_assistant_run_steps", type_="check")
    op.create_check_constraint("ck_baboon_assistant_run_steps_kind", "baboon_assistant_run_steps", _KINDS_NEW)


def downgrade() -> None:
    op.execute("DELETE FROM baboon_assistant_run_steps WHERE kind = 'mcp'")
    op.drop_constraint("ck_baboon_assistant_run_steps_kind", "baboon_assistant_run_steps", type_="check")
    op.create_check_constraint("ck_baboon_assistant_run_steps_kind", "baboon_assistant_run_steps", _KINDS_OLD)

    op.drop_index(op.f("ix_baboon_assistant_mcp_servers_server_id"), table_name="baboon_assistant_mcp_servers")
    op.drop_table("baboon_assistant_mcp_servers")
    op.drop_index(op.f("ix_baboon_mcp_oauth_states_expires_at"), table_name="baboon_mcp_oauth_states")
    op.drop_index(op.f("ix_baboon_mcp_oauth_states_user_id"), table_name="baboon_mcp_oauth_states")
    op.drop_index(op.f("ix_baboon_mcp_oauth_states_server_id"), table_name="baboon_mcp_oauth_states")
    op.drop_index(op.f("ix_baboon_mcp_oauth_states_id"), table_name="baboon_mcp_oauth_states")
    op.drop_table("baboon_mcp_oauth_states")
    op.drop_index(op.f("ix_baboon_mcp_user_tokens_user_id"), table_name="baboon_mcp_user_tokens")
    op.drop_index(op.f("ix_baboon_mcp_user_tokens_server_id"), table_name="baboon_mcp_user_tokens")
    op.drop_index(op.f("ix_baboon_mcp_user_tokens_id"), table_name="baboon_mcp_user_tokens")
    op.drop_table("baboon_mcp_user_tokens")
    op.drop_index(op.f("ix_baboon_mcp_server_devices_agent_id"), table_name="baboon_mcp_server_devices")
    op.drop_table("baboon_mcp_server_devices")
    op.drop_index(op.f("ix_baboon_mcp_servers_id"), table_name="baboon_mcp_servers")
    op.drop_table("baboon_mcp_servers")
