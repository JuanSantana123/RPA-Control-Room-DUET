import asyncio
import json
import os
import unittest
from unittest.mock import patch

os.environ.setdefault("DATABASE_URL", "postgresql://savannaz_test:savannaz_test@127.0.0.1:1/savannaz_test")

from cryptography.fernet import Fernet
from fastapi import FastAPI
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
from auth.security import gerar_hash_senha, verificar_senha
from models import Base, User, UserAuthChallenge, UserSession


def test_first_access_rejects_short_password_without_echoing_it():
    from api.auth import router

    app = FastAPI()
    app.include_router(router)
    candidate = "Qa!123abc"
    body = json.dumps({"new_password": candidate, "confirmation": candidate}).encode()
    messages = []

    async def receive():
        return {"type": "http.request", "body": body}

    async def send(message):
        messages.append(message)

    asyncio.run(app({
        "type": "http",
        "method": "POST",
        "path": "/auth/first-access/password",
        "headers": [(b"content-type", b"application/json")],
        "query_string": b"",
    }, receive, send))

    assert messages[0]["status"] == 422
    assert candidate.encode() not in messages[1]["body"]
    assert json.loads(messages[1]["body"])["detail"] == "A senha deve possuir pelo menos 12 caracteres."


class SecureAccessServiceTests(unittest.TestCase):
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
                username="superadmin",
                password_hash=gerar_hash_senha("Temporary-passphrase-42"),
                name="Superadministrador",
                is_active=1,
                must_change_password=1,
                mfa_required=1,
                mfa_enabled=0,
            )
            session.add(user)
            session.commit()
            self.user_id = user.id

    def tearDown(self):
        self.engine.dispose()

    def test_first_access_requires_distinct_password_then_mfa_and_acknowledgement(self):
        with patch.dict(os.environ, {"SAVANNAZ_IDENTITY_KEY": self.key}, clear=False), self.Session() as session:
            token = issue_challenge(session, self.user_id, "password_change")
            with self.assertRaises(SecureAccessError):
                change_initial_password(
                    session, token, "Temporary-passphrase-42", "Temporary-passphrase-42"
                )

            phase, session_id = change_initial_password(
                session, token, "Permanent-passphrase-84", "Permanent-passphrase-84"
            )
            self.assertEqual(phase, "mfa_enrollment")
            self.assertIsNone(session_id)
            user = session.get(User, self.user_id)
            self.assertEqual(user.must_change_password, 0)
            self.assertTrue(verificar_senha("Permanent-passphrase-84", user.password_hash))

            setup = begin_mfa_enrollment(session, token)
            self.assertIn("<svg", setup["qr_svg"])
            recovery_codes = confirm_mfa_enrollment(
                session, token, totp_code(setup["secret"])
            )
            self.assertEqual(len(recovery_codes), 10)
            self.assertEqual(session.query(UserSession).count(), 0)

            with self.assertRaises(SecureAccessError):
                acknowledge_recovery_codes(session, token, False)
            browser_session = acknowledge_recovery_codes(session, token, True)
            self.assertGreater(len(browser_session), 32)
            self.assertEqual(session.query(UserSession).count(), 1)

    def test_recovery_code_is_consumed_during_a_later_login(self):
        with patch.dict(os.environ, {"SAVANNAZ_IDENTITY_KEY": self.key}, clear=False), self.Session() as session:
            first = issue_challenge(session, self.user_id, "mfa_enrollment")
            setup = begin_mfa_enrollment(session, first)
            recovery_codes = confirm_mfa_enrollment(session, first, totp_code(setup["secret"]))
            acknowledge_recovery_codes(session, first, True)

            second = issue_challenge(session, self.user_id, "mfa_verify")
            verify_second_factor(session, second, recovery_codes[0])
            third = issue_challenge(session, self.user_id, "mfa_verify")
            with self.assertRaises(SecureAccessError):
                verify_second_factor(session, third, recovery_codes[0])


if __name__ == "__main__":
    unittest.main()
