"""AI usage per call, model prices, strict model and release hash

Revision ID: b7e2c4f9a031
Revises: a6d1e8b3c057
Create Date: 2026-12-20

Additive only. baboon_ai_usage stores numbers per AI call (never
conversation text). baboon_ai_prices is versioned: editing a price
creates a new row, so a cost already recorded never changes.
Downgrade drops the new tables and columns; recorded usage is lost.
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = "b7e2c4f9a031"
down_revision: str | None = "a6d1e8b3c057"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_KINDS = ("conversa", "reserva", "resumo", "conserto_json", "embeddings", "teste_conexao")
_ORIGINS = ("medido", "estimado", "desconhecido")


def _em(valores) -> str:
    return ", ".join(f"'{v}'" for v in valores)


def upgrade() -> None:
    op.add_column(
        "baboon_assistants",
        sa.Column("strict_model", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )
    op.add_column("baboon_assistant_releases", sa.Column("snapshot_sha256", sa.String(length=64), nullable=True))

    op.create_table(
        "baboon_ai_prices",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("provider_id", sa.Integer(), nullable=False),
        sa.Column("model", sa.String(length=80), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("input_per_million", sa.Numeric(18, 6), nullable=True),
        sa.Column("output_per_million", sa.Numeric(18, 6), nullable=True),
        sa.Column("cache_read_per_million", sa.Numeric(18, 6), nullable=True),
        sa.Column("cache_write_per_million", sa.Numeric(18, 6), nullable=True),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("valid_from", sa.DateTime(), nullable=False),
        sa.Column("created_by_user_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["provider_id"], ["baboon_ai_providers.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("provider_id", "model", "version", name="uq_baboon_ai_price_version"),
    )
    op.create_index("ix_baboon_ai_prices_id", "baboon_ai_prices", ["id"])
    op.create_index("ix_baboon_ai_prices_provider_id", "baboon_ai_prices", ["provider_id"])

    op.create_table(
        "baboon_ai_usage",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("run_id", sa.Integer(), nullable=True),
        sa.Column("step_id", sa.Integer(), nullable=True),
        sa.Column("assistant_id", sa.Integer(), nullable=True),
        sa.Column("release_id", sa.Integer(), nullable=True),
        sa.Column("provider_id", sa.Integer(), nullable=True),
        sa.Column("provider_name", sa.String(length=80), nullable=True),
        sa.Column("model_requested", sa.String(length=80), nullable=True),
        sa.Column("model_used", sa.String(length=80), nullable=True),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("attempt", sa.Integer(), nullable=True),
        sa.Column("input_tokens", sa.Integer(), nullable=True),
        sa.Column("input_uncached_tokens", sa.Integer(), nullable=True),
        sa.Column("cache_read_tokens", sa.Integer(), nullable=True),
        sa.Column("cache_write_tokens", sa.Integer(), nullable=True),
        sa.Column("output_tokens", sa.Integer(), nullable=True),
        sa.Column("reasoning_tokens", sa.Integer(), nullable=True),
        sa.Column("origin", sa.String(length=15), nullable=False),
        sa.Column("strategy", sa.String(length=60), nullable=True),
        sa.Column("price_id", sa.Integer(), nullable=True),
        sa.Column("cost", sa.Numeric(18, 8), nullable=True),
        sa.Column("currency", sa.String(length=3), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint(f"kind IN ({_em(_KINDS)})", name="ck_baboon_ai_usage_kind"),
        sa.CheckConstraint(f"origin IN ({_em(_ORIGINS)})", name="ck_baboon_ai_usage_origin"),
        sa.PrimaryKeyConstraint("id"),
    )
    for coluna in ("id", "run_id", "assistant_id", "provider_id", "created_at"):
        op.create_index(f"ix_baboon_ai_usage_{coluna}", "baboon_ai_usage", [coluna])


def downgrade() -> None:
    for coluna in ("created_at", "provider_id", "assistant_id", "run_id", "id"):
        op.drop_index(f"ix_baboon_ai_usage_{coluna}", table_name="baboon_ai_usage")
    op.drop_table("baboon_ai_usage")
    op.drop_index("ix_baboon_ai_prices_provider_id", table_name="baboon_ai_prices")
    op.drop_index("ix_baboon_ai_prices_id", table_name="baboon_ai_prices")
    op.drop_table("baboon_ai_prices")
    op.drop_column("baboon_assistant_releases", "snapshot_sha256")
    op.drop_column("baboon_assistants", "strict_model")
