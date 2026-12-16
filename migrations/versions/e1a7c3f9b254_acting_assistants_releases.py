"""acting assistants, step-based providers and published versions

Revision ID: e1a7c3f9b254
Revises: d9f3b5c72a18
Create Date: 2026-12-16

- baboon_ai_providers.acts: "Este provedor age" (typed confirmation).
- baboon_assistants.can_act: "Pode agir" (typed confirmation).
- baboon_sources.acting_tools: functions marked "age" (others only read).
- baboon_assistant_releases: frozen copy of an assistant (dev/prd).
  baboon_assistants.published_release_id points at the version in use.
  Every published assistant becomes v1 here, built from what its users
  get today: the draft fields, the provider's current template and the
  latest version of each linked source.
- baboon_conversations: is_draft (test chats of the draft),
  provider_state (open provider session), pending_action and
  pending_expires_at (Aprovar/Negar that survives a restart).
- baboon_messages.images_json: images returned by the provider.

Downgrade refuses while anything here would be lost or misread by the
previous version: acting flags, session templates, pending actions,
draft test chats, or a published assistant whose draft differs from its
published version (the previous version serves the draft).
"""

from collections.abc import Sequence
import json

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "e1a7c3f9b254"
down_revision: str | None = "d9f3b5c72a18"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


SNAPSHOT_FORMAT = 1


def _snapshot(connection, assistant) -> dict:
    """Same shape as baboon.assistants_service._snapshot_do_rascunho."""

    provider = None
    if assistant.provider_id:
        row = connection.execute(
            sa.text(
                "SELECT id, name, kind, model, base_url, template, key_in_url "
                "FROM baboon_ai_providers WHERE id = :id"
            ),
            {"id": assistant.provider_id},
        ).first()
        if row:
            provider = {
                "id": row.id,
                "name": row.name,
                "kind": row.kind,
                "model": row.model,
                "base_url": row.base_url,
                "template": row.template,
                "key_in_url": bool(row.key_in_url),
                "acts": False,
            }
    sources = []
    links = connection.execute(
        sa.text(
            "SELECT s.source_id, "
            "(SELECT v.id FROM baboon_source_versions v WHERE v.source_id = s.source_id "
            " ORDER BY v.version_number DESC LIMIT 1) AS version_id "
            "FROM baboon_assistant_sources s WHERE s.assistant_id = :id ORDER BY s.source_id"
        ),
        {"id": assistant.id},
    ).all()
    for link in links:
        sources.append({"source_id": link.source_id, "version_id": link.version_id, "acting_tools": []})
    return {
        "format": SNAPSHOT_FORMAT,
        "instructions": assistant.instructions or "",
        "max_tool_calls": assistant.max_tool_calls,
        "answer_deadline_seconds": assistant.answer_deadline_seconds,
        "can_act": False,
        "provider": provider,
        "sources": sources,
    }


def upgrade() -> None:
    op.add_column(
        "baboon_ai_providers",
        sa.Column("acts", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )
    op.add_column(
        "baboon_sources",
        sa.Column("acting_tools", postgresql.JSONB(astext_type=sa.Text()), nullable=False,
                  server_default=sa.text("'[]'::jsonb")),
    )
    op.create_table(
        "baboon_assistant_releases",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("assistant_id", sa.Integer(), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("snapshot", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("published_by_user_id", sa.Integer(), nullable=True),
        sa.Column("published_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["assistant_id"], ["baboon_assistants.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["published_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("assistant_id", "version_number", name="uq_baboon_assistant_release_number"),
    )
    op.create_index(op.f("ix_baboon_assistant_releases_id"), "baboon_assistant_releases", ["id"], unique=False)
    op.create_index(
        op.f("ix_baboon_assistant_releases_assistant_id"), "baboon_assistant_releases", ["assistant_id"], unique=False
    )
    op.add_column("baboon_assistants", sa.Column("published_release_id", sa.Integer(), nullable=True))
    op.create_foreign_key(
        "fk_baboon_assistants_published_release",
        "baboon_assistants",
        "baboon_assistant_releases",
        ["published_release_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.add_column(
        "baboon_assistants",
        sa.Column("can_act", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )
    op.add_column(
        "baboon_conversations",
        sa.Column("is_draft", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )
    op.add_column(
        "baboon_conversations",
        sa.Column("provider_state", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.add_column(
        "baboon_conversations",
        sa.Column("pending_action", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.add_column("baboon_conversations", sa.Column("pending_expires_at", sa.DateTime(), nullable=True))
    op.create_index(
        op.f("ix_baboon_conversations_pending_expires_at"),
        "baboon_conversations",
        ["pending_expires_at"],
        unique=False,
    )
    op.add_column("baboon_messages", sa.Column("images_json", sa.Text(), nullable=True))

    # Every published assistant becomes v1, unchanged for its users.
    connection = op.get_bind()
    published = connection.execute(
        sa.text(
            "SELECT id, instructions, provider_id, max_tool_calls, answer_deadline_seconds, updated_at "
            "FROM baboon_assistants WHERE published ORDER BY id"
        )
    ).all()
    for assistant in published:
        release_id = connection.execute(
            sa.text(
                "INSERT INTO baboon_assistant_releases "
                "(assistant_id, version_number, snapshot, published_by_user_id, published_at) "
                "VALUES (:assistant_id, 1, CAST(:snapshot AS jsonb), NULL, now() AT TIME ZONE 'utc') RETURNING id"
            ),
            {"assistant_id": assistant.id, "snapshot": json.dumps(_snapshot(connection, assistant))},
        ).scalar()
        connection.execute(
            sa.text("UPDATE baboon_assistants SET published_release_id = :release WHERE id = :id"),
            {"release": release_id, "id": assistant.id},
        )


def _draft_differs(connection, assistant) -> bool:
    release = connection.execute(
        sa.text("SELECT snapshot FROM baboon_assistant_releases WHERE id = :id"),
        {"id": assistant.published_release_id},
    ).scalar()
    if release is None:
        return True
    current = _snapshot(connection, assistant)
    current["can_act"] = bool(assistant.can_act)
    if current["provider"] is not None:
        current["provider"]["acts"] = bool(
            connection.execute(
                sa.text("SELECT acts FROM baboon_ai_providers WHERE id = :id"), {"id": assistant.provider_id}
            ).scalar()
        )
    for source in current["sources"]:
        source["acting_tools"] = list(
            connection.execute(
                sa.text("SELECT acting_tools FROM baboon_sources WHERE id = :id"), {"id": source["source_id"]}
            ).scalar()
            or []
        )
    return json.dumps(current, sort_keys=True) != json.dumps(
        {**release, "format": SNAPSHOT_FORMAT}, sort_keys=True
    )


def downgrade() -> None:
    connection = op.get_bind()
    checks = (
        ("SELECT count(*) FROM baboon_ai_providers WHERE acts", "AI provider(s) marked as acting"),
        ("SELECT count(*) FROM baboon_ai_providers WHERE template ? 'sessao'", "AI provider(s) with a session template"),
        ("SELECT count(*) FROM baboon_assistants WHERE can_act", "assistant(s) allowed to act"),
        ("SELECT count(*) FROM baboon_sources WHERE acting_tools <> '[]'::jsonb", "source(s) with acting functions"),
        ("SELECT count(*) FROM baboon_conversations WHERE pending_action IS NOT NULL", "conversation(s) awaiting approval"),
        ("SELECT count(*) FROM baboon_conversations WHERE provider_state IS NOT NULL", "open provider session(s)"),
        ("SELECT count(*) FROM baboon_conversations WHERE is_draft", "draft test conversation(s)"),
    )
    for query, what in checks:
        blocked = connection.execute(sa.text(query)).scalar()
        if blocked:
            raise RuntimeError(
                f"{blocked} {what}; the previous version cannot serve them. "
                "Turn them off (or delete them) before downgrading."
            )
    assistants = connection.execute(
        sa.text(
            "SELECT id, instructions, provider_id, max_tool_calls, answer_deadline_seconds, can_act, "
            "published_release_id FROM baboon_assistants WHERE published ORDER BY id"
        )
    ).all()
    differing = [a.id for a in assistants if _draft_differs(connection, a)]
    if differing:
        raise RuntimeError(
            f"{len(differing)} published assistant(s) have a draft that differs from the published version "
            f"(ids {differing[:20]}); the previous version would serve the draft. Publish them, or restore "
            "the draft, before downgrading."
        )

    op.drop_column("baboon_messages", "images_json")
    op.drop_index(op.f("ix_baboon_conversations_pending_expires_at"), table_name="baboon_conversations")
    op.drop_column("baboon_conversations", "pending_expires_at")
    op.drop_column("baboon_conversations", "pending_action")
    op.drop_column("baboon_conversations", "provider_state")
    op.drop_column("baboon_conversations", "is_draft")
    op.drop_column("baboon_assistants", "can_act")
    op.drop_constraint("fk_baboon_assistants_published_release", "baboon_assistants", type_="foreignkey")
    op.drop_column("baboon_assistants", "published_release_id")
    op.drop_index(op.f("ix_baboon_assistant_releases_assistant_id"), table_name="baboon_assistant_releases")
    op.drop_index(op.f("ix_baboon_assistant_releases_id"), table_name="baboon_assistant_releases")
    op.drop_table("baboon_assistant_releases")
    op.drop_column("baboon_sources", "acting_tools")
    op.drop_column("baboon_ai_providers", "acts")
