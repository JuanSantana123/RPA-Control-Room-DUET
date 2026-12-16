"""AI provider: key from a Vault credential, global variables in fields

Revision ID: f4b8d2c6a713
Revises: e1a7c3f9b254
Create Date: 2026-12-16

- baboon_ai_providers.vault_credential_id + vault_field_name: the API key
  may come from a field of a Vault credential instead of being typed.
  The field is referenced by name because the Vault recreates the fields
  when a credential is edited.
- baboon_ai_providers.confirmed_origin: server confirmed on save when the
  base address uses a global variable ({{global:NAME}}).

Downgrade refuses while a provider or a published version needs any of
this: the previous version would send no key, or the raw {{global:NAME}}.
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = "f4b8d2c6a713"
down_revision: str | None = "e1a7c3f9b254"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


_FK = "fk_baboon_ai_providers_vault_credential"
_GLOBAL = r"\{\{\s*global\M"


def upgrade() -> None:
    op.add_column("baboon_ai_providers", sa.Column("vault_credential_id", sa.Integer(), nullable=True))
    op.add_column("baboon_ai_providers", sa.Column("vault_field_name", sa.Text(), nullable=True))
    op.add_column("baboon_ai_providers", sa.Column("confirmed_origin", sa.String(length=300), nullable=True))
    op.create_foreign_key(
        _FK, "baboon_ai_providers", "vault_credentials", ["vault_credential_id"], ["id"], ondelete="SET NULL"
    )


def downgrade() -> None:
    connection = op.get_bind()
    checks = (
        (
            "SELECT count(*) FROM baboon_ai_providers WHERE vault_field_name IS NOT NULL",
            {},
            "AI provider(s) take the key from a Vault credential",
        ),
        (
            "SELECT count(*) FROM baboon_ai_providers "
            "WHERE model ~* :p OR coalesce(base_url, '') ~* :p OR template::text ~* :p",
            {"p": _GLOBAL},
            "AI provider(s) use a global variable",
        ),
        (
            "SELECT count(*) FROM baboon_assistant_releases WHERE (snapshot -> 'provider')::text ~* :p",
            {"p": _GLOBAL},
            "version(s) of assistants use a global variable in the AI provider",
        ),
    )
    for query, params, what in checks:
        blocked = connection.execute(sa.text(query), params).scalar()
        if blocked:
            raise RuntimeError(f"{blocked} {what}; the previous version cannot serve them. Change them before downgrading.")

    op.drop_constraint(_FK, "baboon_ai_providers", type_="foreignkey")
    op.drop_column("baboon_ai_providers", "confirmed_origin")
    op.drop_column("baboon_ai_providers", "vault_field_name")
    op.drop_column("baboon_ai_providers", "vault_credential_id")
