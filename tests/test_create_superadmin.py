import os
import io
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("DATABASE_URL", "postgresql://savannaz_test:savannaz_test@127.0.0.1:1/savannaz_test")

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from auth.security import verificar_senha
from models import Base, Permission, Role, RolePermission, User, UserRole
from tools.create_superadmin import (
    build_parser,
    credential_file_is_private,
    provision_superadmin,
    provision_superadmin_with_credential,
    write_private_credentials,
)
import tools.create_superadmin as create_superadmin


class SuperadminProvisioningTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite+pysqlite:///:memory:")
        Base.metadata.create_all(
            self.engine,
            tables=[
                User.__table__,
                Role.__table__,
                Permission.__table__,
                UserRole.__table__,
                RolePermission.__table__,
            ],
        )
        self.Session = sessionmaker(bind=self.engine)
        with self.Session() as session:
            session.add_all([
                Permission(resource="Users", action="view"),
                Permission(resource="Users", action="edit"),
                Permission(resource="Agents", action="create"),
            ])
            session.commit()

    def tearDown(self):
        self.engine.dispose()

    def test_creates_active_superadmin_with_every_permission(self):
        with self.Session() as session:
            result = provision_superadmin(
                session,
                "superadmin",
                "Superadministrador",
                "A-secure-passphrase-42",
                must_change_password=True,
            )

            user = session.query(User).filter_by(username="superadmin").one()
            role = session.query(Role).filter_by(name="Administrador").one()
            self.assertTrue(result.created)
            self.assertEqual(user.is_active, 1)
            self.assertEqual(user.must_change_password, 1)
            self.assertEqual(user.mfa_required, 1)
            self.assertEqual(user.mfa_enabled, 0)
            self.assertTrue(verificar_senha("A-secure-passphrase-42", user.password_hash))
            self.assertEqual(session.query(UserRole).filter_by(user_id=user.id, role_id=role.id).count(), 1)
            self.assertEqual(session.query(RolePermission).filter_by(role_id=role.id).count(), 3)

    def test_existing_password_is_not_overwritten_without_explicit_flag(self):
        with self.Session() as session:
            provision_superadmin(session, "superadmin", "Superadministrador", "Original-passphrase-42")
            original_hash = session.query(User).filter_by(username="superadmin").one().password_hash

            result = provision_superadmin(session, "superadmin", "Novo nome", "Replacement-passphrase-84")

            user = session.query(User).filter_by(username="superadmin").one()
            self.assertFalse(result.created)
            self.assertFalse(result.password_changed)
            self.assertEqual(user.password_hash, original_hash)
            self.assertEqual(user.name, "Novo nome")
            self.assertEqual(session.query(UserRole).count(), 1)
            self.assertEqual(session.query(RolePermission).count(), 3)

    def test_password_update_requires_explicit_flag(self):
        with self.Session() as session:
            provision_superadmin(session, "superadmin", "Superadministrador", "Original-passphrase-42")
            result = provision_superadmin(
                session,
                "superadmin",
                "Superadministrador",
                "Replacement-passphrase-84",
                update_password=True,
            )
            user = session.query(User).filter_by(username="superadmin").one()
            self.assertTrue(result.password_changed)
            self.assertTrue(verificar_senha("Replacement-passphrase-84", user.password_hash))

    def test_manual_installer_password_does_not_force_renewal(self):
        with self.Session() as session:
            provision_superadmin(
                session,
                "superadmin",
                "Superadministrador",
                "Operator-selected-passphrase-42",
                must_change_password=False,
            )
            user = session.query(User).filter_by(username="superadmin").one()
            self.assertEqual(user.must_change_password, 0)
            self.assertEqual(user.mfa_required, 1)

    def test_credential_file_is_private_and_contains_only_requested_values(self):
        with tempfile.TemporaryDirectory() as directory:
            destination = Path(directory) / "initial-superadmin.json"
            write_private_credentials(destination, "superadmin", "Generated-passphrase-42")
            contents = destination.read_text(encoding="utf-8")
            self.assertIn('"username": "superadmin"', contents)
            self.assertIn('"password": "Generated-passphrase-42"', contents)
            self.assertNotIn("DATABASE_URL", contents)
            self.assertTrue(credential_file_is_private(destination))

            with self.assertRaises(FileExistsError):
                write_private_credentials(destination, "superadmin", "Different-passphrase-84")
            self.assertEqual(destination.read_text(encoding="utf-8"), contents)

    def test_generated_credential_preflight_prevents_database_mutation(self):
        with tempfile.TemporaryDirectory() as directory, self.Session() as session:
            destination = Path(directory) / "initial-superadmin.json"
            destination.write_text("preserve", encoding="utf-8")
            with self.assertRaises(FileExistsError):
                provision_superadmin_with_credential(
                    session,
                    "superadmin",
                    "Superadministrador",
                    "Generated-passphrase-42",
                    destination,
                )
            self.assertEqual(session.query(User).count(), 0)
            self.assertEqual(destination.read_text(encoding="utf-8"), "preserve")

    def test_unused_generated_credential_is_removed_for_existing_account(self):
        with tempfile.TemporaryDirectory() as directory, self.Session() as session:
            provision_superadmin(session, "superadmin", "Superadministrador", "Original-passphrase-42")
            destination = Path(directory) / "initial-superadmin.json"
            result = provision_superadmin_with_credential(
                session,
                "superadmin",
                "Superadministrador",
                "Unused-passphrase-84",
                destination,
            )
            self.assertFalse(result.password_changed)
            self.assertFalse(destination.exists())

    def test_existing_predictable_temporary_file_is_never_reused(self):
        with tempfile.TemporaryDirectory() as directory:
            destination = Path(directory) / "initial-superadmin.json"
            sentinel = destination.with_suffix(".json.tmp")
            sentinel.write_text("do-not-touch", encoding="utf-8")
            write_private_credentials(destination, "superadmin", "Generated-passphrase-42")
            self.assertEqual(sentinel.read_text(encoding="utf-8"), "do-not-touch")

    def test_cli_accepts_a_password_from_standard_input_without_echo(self):
        args = build_parser().parse_args(["--password-stdin"])
        reader = getattr(create_superadmin, "password_from_stdin", None)

        self.assertTrue(args.password_stdin)
        self.assertIsNotNone(reader)
        self.assertEqual(reader(io.StringIO("Synthetic-passphrase-42\n")), "Synthetic-passphrase-42")

    def test_cli_bootstraps_the_application_path_in_isolated_python(self):
        script = Path(create_superadmin.__file__).resolve()

        result = subprocess.run(
            [sys.executable, "-I", str(script), "--help"],
            capture_output=True,
            text=True,
            check=False,
        )

        self.assertEqual(result.returncode, 0, result.stderr or result.stdout)
        self.assertIn("superadministrador", result.stdout)


if __name__ == "__main__":
    unittest.main()
