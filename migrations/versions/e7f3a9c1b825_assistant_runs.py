"""assistant runs and run steps

Revision ID: e7f3a9c1b825
Revises: d5e1f8b2a614
Create Date: 2026-12-17

- baboon_assistant_runs: one row per question to an agent. It keeps the
  state (na_fila, rodando, aguardando_aprovacao, concluida, falhou,
  cancelada, interrompida), who asked, the agent name at that time, the
  safe error code and message, the cancel request and the timing. It
  never stores the question, the function input or the function output.
  run_key is the identifier the screen sends so it can cancel.
- baboon_assistant_run_steps: one row per step (ia, fonte, conhecimento,
  aprovacao) and per attempt on a machine. Steps still "rodando" are the
  machine occupancy. run_id NULL marks machine use outside a question
  (Testar Fonte, Testar conexão): it counts in the occupancy and is not
  listed in Execuções.

assistant_id has no foreign key, like the audit trail: deleting an agent
keeps its history. Deleting a user or a conversation keeps the run and
clears the link. Deleting a run deletes its steps.

Downgrade drops both tables. The run history is lost; conversations and
the audit trail are not touched.
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "e7f3a9c1b825"
down_revision: str | None = "d5e1f8b2a614"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "baboon_assistant_runs",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("run_key", sa.String(length=36), nullable=True),
        sa.Column("assistant_id", sa.Integer(), nullable=True),
        sa.Column("assistant_name", sa.String(length=200), nullable=True),
        sa.Column("user_id", sa.Integer(), nullable=True),
        sa.Column("user_name", sa.String(length=150), nullable=True),
        sa.Column("conversation_id", sa.Integer(), nullable=True),
        sa.Column("is_draft", sa.Boolean(), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("error_code", sa.String(length=60), nullable=True),
        sa.Column("error_message", sa.String(length=500), nullable=True),
        sa.Column("cancel_requested", sa.Boolean(), nullable=False),
        sa.Column("queue_devices", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("started_at", sa.DateTime(), nullable=False),
        sa.Column("finished_at", sa.DateTime(), nullable=True),
        sa.Column("duration_ms", sa.Integer(), nullable=True),
        sa.CheckConstraint(
            "status IN ('na_fila', 'rodando', 'aguardando_aprovacao', 'concluida', 'falhou', "
            "'cancelada', 'interrompida')",
            name="ck_baboon_assistant_runs_status",
        ),
        sa.ForeignKeyConstraint(["conversation_id"], ["baboon_conversations.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("run_key"),
    )
    for coluna in ("id", "assistant_id", "user_id", "conversation_id", "status", "started_at"):
        op.create_index(
            op.f(f"ix_baboon_assistant_runs_{coluna}"), "baboon_assistant_runs", [coluna], unique=False
        )

    op.create_table(
        "baboon_assistant_run_steps",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("run_id", sa.Integer(), nullable=True),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=True),
        sa.Column("agent_id", sa.String(length=100), nullable=True),
        sa.Column("device_name", sa.String(length=200), nullable=True),
        sa.Column("attempt", sa.Integer(), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("error_code", sa.String(length=60), nullable=True),
        sa.Column("started_at", sa.DateTime(), nullable=False),
        sa.Column("finished_at", sa.DateTime(), nullable=True),
        sa.Column("duration_ms", sa.Integer(), nullable=True),
        sa.CheckConstraint(
            "kind IN ('ia', 'fonte', 'conhecimento', 'aprovacao')",
            name="ck_baboon_assistant_run_steps_kind",
        ),
        sa.CheckConstraint(
            "status IN ('rodando', 'ok', 'falhou', 'cancelada', 'aguardando', 'aprovada', 'negada', "
            "'interrompida')",
            name="ck_baboon_assistant_run_steps_status",
        ),
        sa.ForeignKeyConstraint(["run_id"], ["baboon_assistant_runs.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    for coluna in ("id", "run_id", "agent_id", "status", "started_at"):
        op.create_index(
            op.f(f"ix_baboon_assistant_run_steps_{coluna}"), "baboon_assistant_run_steps", [coluna], unique=False
        )


def downgrade() -> None:
    for coluna in ("started_at", "status", "agent_id", "run_id", "id"):
        op.drop_index(op.f(f"ix_baboon_assistant_run_steps_{coluna}"), table_name="baboon_assistant_run_steps")
    op.drop_table("baboon_assistant_run_steps")
    for coluna in ("started_at", "status", "conversation_id", "user_id", "assistant_id", "id"):
        op.drop_index(op.f(f"ix_baboon_assistant_runs_{coluna}"), table_name="baboon_assistant_runs")
    op.drop_table("baboon_assistant_runs")
