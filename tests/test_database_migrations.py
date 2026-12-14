import os
import unittest


RUN_DATABASE_TESTS = os.getenv("SAVANNAZ_RUN_DATABASE_TESTS") == "true"

if RUN_DATABASE_TESTS:
    import models  # noqa: F401
    from database import Base, criar_banco, engine
    from sqlalchemy import inspect, text
    from sqlalchemy.exc import OperationalError
    from sqlalchemy.orm import Session

    from auth.preauth_service import ChallengeError, consume_challenge, issue_challenge, resolve_challenge
    from models import User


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
        }.issubset(agent_columns))
        self.assertIn("ck_agents_operational_availability", agent_constraints)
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
        self.assertEqual(revision, "c4e8a1f6d2b9")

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

        self.assertEqual(revision, "c4e8a1f6d2b9")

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
