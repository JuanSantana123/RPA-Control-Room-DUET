"""hash session credentials, track browser activity

Revision ID: d5a9e3c7f1b2
Revises: c4e8a1f6d2b9
Create Date: 2026-12-14

user_sessions.session_id and user_sessions.access_token now hold only
the SHA-256 (lowercase hex) of the value given to the browser or API
client. Existing rows, revoked ones included, are converted in place,
so open sessions keep working and no plaintext credential stays in the
table. The format must match auth.session_credentials.hash_credencial.

Also adds last_activity_at (browser idle timeout) and revoked_reason
(why a session ended, shown on the login screen).

Downgrade cannot recover the original values from the hashes, so it
revokes every session: everyone signs in again on the older version.
"""

from collections.abc import Sequence
from datetime import datetime
import hashlib

from alembic import op
import sqlalchemy as sa


revision: str = "d5a9e3c7f1b2"
down_revision: str | None = "c4e8a1f6d2b9"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _hash(valor: str) -> str:
    return hashlib.sha256(valor.encode("utf-8")).hexdigest()


def upgrade() -> None:
    op.add_column(
        "user_sessions",
        sa.Column("last_activity_at", sa.DateTime(), nullable=True),
    )
    op.add_column(
        "user_sessions",
        sa.Column("revoked_reason", sa.String(length=32), nullable=True),
    )

    bind = op.get_bind()
    sessoes = sa.table(
        "user_sessions",
        sa.column("id", sa.Integer),
        sa.column("session_id", sa.String),
        sa.column("access_token", sa.String),
        sa.column("revoked", sa.Integer),
        sa.column("last_activity_at", sa.DateTime),
    )

    linhas = bind.execute(
        sa.select(
            sessoes.c.id,
            sessoes.c.session_id,
            sessoes.c.access_token,
        ).where(
            sa.or_(
                sessoes.c.session_id.isnot(None),
                sessoes.c.access_token.isnot(None),
            )
        )
    ).all()

    for linha in linhas:
        valores = {}
        if linha.session_id is not None:
            valores["session_id"] = _hash(linha.session_id)
        if linha.access_token is not None:
            valores["access_token"] = _hash(linha.access_token)
        bind.execute(
            sessoes.update()
            .where(sessoes.c.id == linha.id)
            .values(**valores)
        )

    # Open browser sessions start their idle window at the upgrade,
    # so an update never signs out someone who is using the Lion.
    bind.execute(
        sessoes.update()
        .where(
            sessoes.c.session_id.isnot(None),
            sessoes.c.revoked == 0,
        )
        .values(last_activity_at=datetime.utcnow())
    )


def downgrade() -> None:
    sessoes = sa.table(
        "user_sessions",
        sa.column("revoked", sa.Integer),
    )
    op.get_bind().execute(sessoes.update().values(revoked=1))
    op.drop_column("user_sessions", "revoked_reason")
    op.drop_column("user_sessions", "last_activity_at")
