"""Eventos de auditoria do fluxo de acesso (senha, MFA, sessão).

Garante que cada etapa gere um evento rastreável na página de logs e que
nenhum segredo do fluxo (senha, código TOTP, código de recuperação,
segredo do autenticador, token de desafio, session_id) apareça no registro
formatado.
"""

import json
import logging
import os
import unittest
from unittest.mock import patch

os.environ.setdefault("DATABASE_URL", "postgresql://savannaz_test:savannaz_test@127.0.0.1:1/savannaz_test")

from cryptography.fernet import Fernet
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from auth.mfa_security import totp_code
from auth.preauth_service import issue_challenge
from auth.secure_access_service import (
    SecureAccessError,
    acknowledge_recovery_codes,
    begin_mfa_enrollment,
    change_initial_password,
    confirm_mfa_enrollment,
    verify_second_factor,
)
from auth.security import gerar_hash_senha
from core.logging_config import JsonFormatter
from core.request_context import client_ip_context
from models import Base, User, UserAuthChallenge, UserSession


class _Capture(logging.Handler):
    def __init__(self):
        super().__init__()
        self.records = []
        self.formatter_json = JsonFormatter()

    def emit(self, record):
        self.records.append(json.loads(self.formatter_json.format(record)))


class AccessAuditEventTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite+pysqlite:///:memory:")
        Base.metadata.create_all(
            self.engine,
            tables=[User.__table__, UserSession.__table__, UserAuthChallenge.__table__],
        )
        self.Session = sessionmaker(bind=self.engine)
        self.key = Fernet.generate_key().decode("ascii")
        with self.Session() as session:
            user = User(
                username="operador",
                password_hash=gerar_hash_senha("Temporary-passphrase-42"),
                name="Operador",
                is_active=1,
                must_change_password=1,
                mfa_required=1,
                mfa_enabled=0,
            )
            session.add(user)
            session.commit()
            self.user_id = user.id
        self.capture = _Capture()
        self.logger = logging.getLogger("control_room")
        self.logger.addHandler(self.capture)
        self.ip_token = client_ip_context.set("10.0.0.7")

    def tearDown(self):
        client_ip_context.reset(self.ip_token)
        self.logger.removeHandler(self.capture)
        self.engine.dispose()

    def _events(self):
        return [record["event"] for record in self.capture.records]

    def test_full_access_flow_is_traceable_without_secrets(self):
        secrets_seen = ["Temporary-passphrase-42", "Permanent-passphrase-84"]
        with patch.dict(os.environ, {"SAVANNAZ_IDENTITY_KEY": self.key}, clear=False), self.Session() as session:
            token = issue_challenge(session, self.user_id, "password_change")
            secrets_seen.append(token)
            change_initial_password(session, token, "Permanent-passphrase-84", "Permanent-passphrase-84")

            setup = begin_mfa_enrollment(session, token)
            secrets_seen.append(setup["secret"])
            with self.assertRaises(SecureAccessError):
                confirm_mfa_enrollment(session, token, "000000")
            recovery_codes = confirm_mfa_enrollment(session, token, totp_code(setup["secret"]))
            secrets_seen.extend(recovery_codes)
            browser_session = acknowledge_recovery_codes(session, token, True)
            secrets_seen.append(browser_session)

            second = issue_challenge(session, self.user_id, "mfa_verify")
            secrets_seen.append(second)
            verify_second_factor(session, second, recovery_codes[0])

        events = self._events()
        for expected in [
            "auth.password.initial_changed",
            "auth.mfa.enrollment_started",
            "auth.mfa.code_rejected",
            "auth.mfa.enrolled",
            "auth.login.succeeded",
            "auth.mfa.recovery_code_used",
        ]:
            self.assertIn(expected, events)

        rejected = next(r for r in self.capture.records if r["event"] == "auth.mfa.code_rejected")
        self.assertIn("tentativa 1 de 5", rejected["message"])
        self.assertEqual(rejected["resource_name"], "operador")
        self.assertEqual(rejected["client_ip"], "10.0.0.7")
        self.assertTrue(all(r.get("ui_visible") is not False for r in self.capture.records))

        serialized = json.dumps(self.capture.records)
        for secret in secrets_seen:
            self.assertNotIn(secret, serialized)

    def test_fifth_wrong_code_records_exhausted_challenge(self):
        with patch.dict(os.environ, {"SAVANNAZ_IDENTITY_KEY": self.key}, clear=False), self.Session() as session:
            token = issue_challenge(session, self.user_id, "mfa_enrollment")
            begin_mfa_enrollment(session, token)
            for _ in range(5):
                with self.assertRaises(SecureAccessError):
                    confirm_mfa_enrollment(session, token, "000000")

        self.assertEqual(self._events().count("auth.mfa.code_rejected"), 4)
        exhausted = [r for r in self.capture.records if r["event"] == "auth.mfa.challenge_exhausted"]
        self.assertEqual(len(exhausted), 1)
        self.assertIn("tentativa 5 de 5", exhausted[0]["message"])
        self.assertEqual(exhausted[0]["level"], "WARNING")


if __name__ == "__main__":
    unittest.main()
