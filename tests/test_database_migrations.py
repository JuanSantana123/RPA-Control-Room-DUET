import os
import unittest


RUN_DATABASE_TESTS = os.getenv("SAVANNAZ_RUN_DATABASE_TESTS") == "true"

if RUN_DATABASE_TESTS:
    import models  # noqa: F401
    from database import Base, criar_banco, engine
    from sqlalchemy import inspect, text
    from sqlalchemy.exc import IntegrityError, OperationalError
    from sqlalchemy.orm import Session

    from auth.preauth_service import ChallengeError, consume_challenge, issue_challenge, resolve_challenge
    from auth.session_credentials import hash_credencial
    from pathlib import Path

    import database
    from alembic import command
    from alembic.config import Config
    from alembic.script import ScriptDirectory
    from baboon.assistants_service import _valores_configurados
    from models import BaboonAssistantSettings, BaboonPdfReaderPackage, User


@unittest.skipUnless(
    RUN_DATABASE_TESTS,
    "Defina SAVANNAZ_RUN_DATABASE_TESTS=true somente em um PostgreSQL descartável.",
)
class DatabaseMigrationTests(unittest.TestCase):
    def setUp(self):
        database_url = os.environ["DATABASE_URL"]
        if "savannaz_test" not in database_url:
            self.fail("Os testes de migração exigem um banco descartável chamado savannaz_test.")
        self._reset_database()

    def tearDown(self):
        self._reset_database()

    def _reset_database(self):
        with engine.begin() as connection:
            connection.execute(text("DROP SCHEMA public CASCADE"))
            connection.execute(text("CREATE SCHEMA public"))

    def test_fresh_database_is_upgraded_to_head(self):
        criar_banco()

        with engine.connect() as connection:
            inspector = inspect(connection)
            tables = set(inspector.get_table_names())
            agent_columns = {column["name"] for column in inspector.get_columns("agents")}
            project_columns = {
                column["name"]
                for column in inspector.get_columns("automation_projects")
            }
            user_columns = {column["name"] for column in inspector.get_columns("users")}
            session_columns = {
                column["name"]
                for column in inspector.get_columns("user_sessions")
            }
            agent_constraints = {
                constraint["name"]
                for constraint in inspector.get_check_constraints("agents")
            }
            revision = connection.execute(
                text("SELECT version_num FROM alembic_version")
            ).scalar_one()

        self.assertIn("executions", tables)
        self.assertIn("automation_projects", tables)
        self.assertIn("automation_templates", tables)
        self.assertIn("automation_template_versions", tables)
        self.assertTrue({
            "accepting_work",
            "maintenance_reason",
            "availability_updated_at",
            "workload_role",
            "ai_run_mode",
            "ai_max_concurrent",
        }.issubset(agent_columns))
        self.assertIn("ck_agents_operational_availability", agent_constraints)
        self.assertIn("ck_agents_workload_role", agent_constraints)
        self.assertIn("ck_agents_ai_run_mode", agent_constraints)
        self.assertIn("ck_agents_ai_max_concurrent", agent_constraints)
        self.assertTrue({
            "base_template_id",
            "base_template_name",
            "base_template_version_id",
            "base_template_version",
        }.issubset(project_columns))
        self.assertIn("user_auth_challenges", tables)
        self.assertIn("agent_enrollment_grants", tables)
        self.assertTrue({
            "mcp_tokens",
            "mcp_tool_settings",
            "mcp_tool_roles",
            "mcp_settings",
            "mcp_audit_events",
        }.issubset(tables))
        self.assertTrue({
            "must_change_password",
            "mfa_required",
            "mfa_enabled",
            "mfa_secret_encrypted",
            "mfa_recovery_codes_hashes",
        }.issubset(user_columns))
        self.assertTrue({
            "last_activity_at",
            "revoked_reason",
        }.issubset(session_columns))
        self.assertEqual(revision, self._alembic_head())

    def _alembic_head(self):
        config = Config(str(Path(database.__file__).with_name("alembic.ini")))
        return ScriptDirectory.from_config(config).get_current_head()

    def _alembic(self, action, revision):
        config = Config(str(Path(database.__file__).with_name("alembic.ini")))
        with engine.begin() as connection:
            config.attributes["connection"] = connection
            action(config, revision)

    def _old_schema_user(self, username):
        """Insere por SQL: o modelo atual tem colunas que o esquema antigo ainda não tem."""
        with engine.begin() as connection:
            return connection.execute(
                text(
                    "INSERT INTO users (username, name, password_hash, is_active, "
                    "must_change_password, mfa_required, mfa_enabled, created_at) VALUES "
                    "(:username, 'Operator', 'test-only', 1, 0, 1, 0, now()) RETURNING id"
                ),
                {"username": username},
            ).scalar_one()

    def test_session_credentials_are_hashed_in_place_and_downgrade_revokes(self):
        self._alembic(command.upgrade, "c4e8a1f6d2b9")
        user_id = self._old_schema_user("test-operator")
        with engine.begin() as connection:
            connection.execute(
                text(
                    "INSERT INTO user_sessions "
                    "(session_id, access_token, user_id, created_at, expires_at, revoked) VALUES "
                    "('browser-plain', NULL, :user_id, now(), now() + interval '1 hour', 0), "
                    "(NULL, 'api-plain', :user_id, now(), now() + interval '1 hour', 0), "
                    "('old-plain', NULL, :user_id, now(), now() + interval '1 hour', 1)"
                ),
                {"user_id": user_id},
            )

        self._alembic(command.upgrade, "head")

        with engine.connect() as connection:
            rows = connection.execute(text(
                "SELECT session_id, access_token, revoked, last_activity_at "
                "FROM user_sessions ORDER BY id"
            )).all()
        browser, api, old = rows
        self.assertEqual(browser.session_id, hash_credencial("browser-plain"))
        self.assertIsNotNone(browser.last_activity_at)
        self.assertEqual(api.access_token, hash_credencial("api-plain"))
        self.assertIsNone(api.last_activity_at)
        self.assertEqual(old.session_id, hash_credencial("old-plain"))
        self.assertIsNone(old.last_activity_at)
        self.assertNotIn("plain", " ".join(
            str(value) for row in rows for value in (row.session_id, row.access_token)
        ))

        self._alembic(command.downgrade, "c4e8a1f6d2b9")

        with engine.connect() as connection:
            revoked = connection.execute(
                text("SELECT DISTINCT revoked FROM user_sessions")
            ).scalars().all()
            session_columns = {
                column["name"]
                for column in inspect(connection).get_columns("user_sessions")
            }
        self.assertEqual(revoked, [1])
        self.assertNotIn("last_activity_at", session_columns)
        self.assertNotIn("revoked_reason", session_columns)

    def test_ai_provider_templates_are_backfilled_and_downgrade_guarded(self):
        self._alembic(command.upgrade, "b7d2e4a91c36")
        with engine.begin() as connection:
            connection.execute(
                text(
                    "INSERT INTO baboon_ai_providers (name, kind, model, base_url, created_at, updated_at) VALUES "
                    "('Com reserva', 'anthropic', 'claude-opus-5-5', NULL, now(), now()), "
                    "('Sem reserva', 'anthropic', 'claude-modelo-antigo', NULL, now(), now()), "
                    "('Local', 'openai_compatible', 'modelo-local', 'http://servidor-ia:11434/v1', now(), now())"
                )
            )

        self._alembic(command.upgrade, "head")

        with engine.connect() as connection:
            rows = {
                row.name: row
                for row in connection.execute(
                    text("SELECT name, base_url, template FROM baboon_ai_providers")
                ).all()
            }
            nullable = {
                column["name"]: column["nullable"]
                for column in inspect(connection).get_columns("baboon_ai_providers")
            }
        self.assertFalse(nullable["template"])
        com, sem, local = rows["Com reserva"], rows["Sem reserva"], rows["Local"]
        self.assertEqual(com.base_url, "https://api.anthropic.com/v1")
        self.assertIn("anthropic-beta", com.template["pedido"]["cabecalhos"])
        self.assertEqual(com.template["pedido"]["corpo"]["fallbacks"], "default")
        self.assertNotIn("anthropic-beta", sem.template["pedido"]["cabecalhos"])
        self.assertNotIn("fallbacks", sem.template["pedido"]["corpo"])
        self.assertEqual(sem.template["pedido"]["caminho"], "/messages")
        self.assertEqual(local.base_url, "http://servidor-ia:11434/v1")
        self.assertEqual(local.template["pedido"]["caminho"], "/chat/completions")

        # Moldes prontos: a versão anterior ainda serve, então o downgrade passa.
        self._alembic(command.downgrade, "b7d2e4a91c36")
        self._alembic(command.upgrade, "head")

        with engine.begin() as connection:
            connection.execute(
                text(
                    "UPDATE baboon_ai_providers SET template = jsonb_set(template, "
                    "'{pedido,corpo,max_completion_tokens}', '4000') WHERE name = 'Local'"
                )
            )
        with self.assertRaises(RuntimeError):
            self._alembic(command.downgrade, "b7d2e4a91c36")
        with engine.connect() as connection:
            columns = {
                column["name"]
                for column in inspect(connection).get_columns("baboon_ai_providers")
            }
        self.assertIn("template", columns)

    def test_assistant_limits_and_key_in_url_downgrade_guarded(self):
        self._alembic(command.upgrade, "head")
        with engine.connect() as connection:
            inspector = inspect(connection)
            self.assertIn("baboon_assistant_settings", inspector.get_table_names())
            provider_columns = {c["name"]: c for c in inspector.get_columns("baboon_ai_providers")}
            assistant_columns = {c["name"] for c in inspector.get_columns("baboon_assistants")}
        self.assertFalse(provider_columns["key_in_url"]["nullable"])
        self.assertTrue({"max_tool_calls", "answer_deadline_seconds"} <= assistant_columns)

        with engine.begin() as connection:
            connection.execute(
                text(
                    "INSERT INTO baboon_ai_providers (name, kind, model, base_url, template, created_at, updated_at) "
                    "VALUES ('Azure', 'openai_compatible', 'gpt', 'https://recurso.exemplo/openai', "
                    "'{\"pedido\": {\"caminho\": \"/chat/completions?api-version=2024-10-21\"}}', now(), now())"
                )
            )
            self.assertFalse(
                connection.execute(text("SELECT key_in_url FROM baboon_ai_providers")).scalar()
            )
        with self.assertRaises(RuntimeError):
            self._alembic(command.downgrade, "c4e8a2f61d57")

        with engine.begin() as connection:
            connection.execute(text("DELETE FROM baboon_ai_providers"))
        self._alembic(command.downgrade, "c4e8a2f61d57")
        with engine.connect() as connection:
            inspector = inspect(connection)
            self.assertNotIn("baboon_assistant_settings", inspector.get_table_names())
            self.assertNotIn(
                "key_in_url", {c["name"] for c in inspector.get_columns("baboon_ai_providers")}
            )

    def _lugar_de_leitura(self):
        with Session(engine) as session:
            return _valores_configurados(session)["pdf_reader_location"]

    def test_reading_place_default_only_reaches_fresh_installations(self):
        # Instalação nova: nenhum usuário quando a migração passa.
        self._alembic(command.upgrade, "head")
        self.assertEqual(self._lugar_de_leitura(), "cheetah")

        # Quem já usava, sem nunca ter salvo as configurações: segue no Lion.
        self._alembic(command.downgrade, "e9b4c1d7a350")
        with engine.connect() as connection:
            self.assertNotIn("baboon_assistant_defaults", inspect(connection).get_table_names())
        self._old_schema_user("ja-usava")
        self._alembic(command.upgrade, "head")
        self.assertEqual(self._lugar_de_leitura(), "lion")

        # Configurações salvas valem mais que a marca, e o downgrade não mexe nelas.
        with Session(engine) as session:
            valores = _valores_configurados(session) | {"pdf_reader_location": "cheetah"}
            session.add(BaboonAssistantSettings(id=1, **valores))
            session.commit()
        self.assertEqual(self._lugar_de_leitura(), "cheetah")
        self._alembic(command.downgrade, "e9b4c1d7a350")
        self._alembic(command.upgrade, "head")
        self.assertEqual(self._lugar_de_leitura(), "cheetah")

    def test_downgrade_of_custom_pdf_reader_goes_back_to_pypdf(self):
        self._alembic(command.upgrade, "head")
        with Session(engine) as session:
            leitor = BaboonPdfReaderPackage(
                name="Meu OCR", sha256="a" * 64, size_bytes=1, created_by_username="admin")
            session.add(leitor)
            session.flush()
            valores = _valores_configurados(session) | {
                "pdf_reader_location": "cheetah", "pdf_reader": "proprio", "pdf_reader_package_id": leitor.id}
            session.add(BaboonAssistantSettings(id=1, **valores))
            session.commit()
            # Nome repetido (sem diferenciar maiúsculas) e leitor em uso: o banco recusa.
            session.add(BaboonPdfReaderPackage(
                name="MEU ocr", sha256="b" * 64, size_bytes=1, created_by_username="admin"))
            with self.assertRaises(IntegrityError):
                session.commit()
            session.rollback()
            session.delete(session.get(BaboonPdfReaderPackage, leitor.id))
            with self.assertRaises(IntegrityError):
                session.commit()
        self._alembic(command.downgrade, "a3d6f2b8c471")
        with engine.connect() as connection:
            lido = connection.execute(text("SELECT pdf_reader FROM baboon_assistant_settings")).scalar_one()
            self.assertEqual(lido, "pypdf")
            self.assertNotIn("baboon_pdf_reader_packages", inspect(connection).get_table_names())
        self._alembic(command.upgrade, "head")

    def test_postgresql_challenge_serializes_consumption(self):
        criar_banco()
        with Session(engine) as owner, Session(engine) as contender:
            user = User(username="test-operator", name="Operator", password_hash="test-only")
            owner.add(user)
            owner.flush()
            token = issue_challenge(owner, user.id, "mfa_verify")
            challenge = resolve_challenge(owner, token, expected_phases={"mfa_verify"})

            contender.execute(text("SET LOCAL lock_timeout = '200ms'"))
            with self.assertRaises(OperationalError) as locked:
                resolve_challenge(contender, token, expected_phases={"mfa_verify"})
            self.assertEqual(locked.exception.orig.pgcode, "55P03")
            contender.rollback()

            consume_challenge(owner, challenge)
            with self.assertRaises(ChallengeError):
                resolve_challenge(contender, token, expected_phases={"mfa_verify"})

    def test_equivalent_legacy_schema_is_stamped(self):
        Base.metadata.create_all(bind=engine)

        criar_banco()

        with engine.connect() as connection:
            revision = connection.execute(
                text("SELECT version_num FROM alembic_version")
            ).scalar_one()

        self.assertEqual(revision, self._alembic_head())

    def test_drifted_legacy_schema_is_rejected_without_stamp(self):
        Base.metadata.create_all(bind=engine)
        with engine.begin() as connection:
            connection.execute(text("DROP INDEX ix_users_username"))

        with self.assertRaisesRegex(RuntimeError, "diverge do baseline"):
            criar_banco()

        with engine.connect() as connection:
            self.assertNotIn(
                "alembic_version",
                inspect(connection).get_table_names(),
            )


if __name__ == "__main__":
    unittest.main()
