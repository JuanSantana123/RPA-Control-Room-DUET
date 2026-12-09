import os
import unittest
from datetime import datetime, timedelta

os.environ.setdefault("DATABASE_URL", "postgresql://savannaz_test:savannaz_test@127.0.0.1:1/savannaz_test")

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from auth.preauth_service import (
    ChallengeError,
    advance_challenge,
    consume_challenge,
    issue_challenge,
    record_failed_attempt,
    resolve_challenge,
)
from models import Base, User, UserAuthChallenge


class PreAuthServiceTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite+pysqlite:///:memory:")
        Base.metadata.create_all(self.engine, tables=[User.__table__, UserAuthChallenge.__table__])
        self.Session = sessionmaker(bind=self.engine)
        with self.Session() as session:
            user = User(
                username="operator",
                password_hash="not-used",
                name="Operator",
                is_active=1,
            )
            session.add(user)
            session.commit()
            self.user_id = user.id

    def tearDown(self):
        self.engine.dispose()

    def test_token_is_opaque_hashed_and_can_be_advanced(self):
        with self.Session() as session:
            token = issue_challenge(session, self.user_id, "password_change")
            stored = session.query(UserAuthChallenge).one()
            self.assertNotEqual(stored.token_hash, token)
            self.assertNotIn(token, repr(stored.__dict__))

            challenge = resolve_challenge(session, token, expected_phases={"password_change"})
            advance_challenge(session, challenge, "mfa_enrollment")
            self.assertEqual(resolve_challenge(session, token).phase, "mfa_enrollment")

    def test_expired_replayed_and_wrong_phase_challenges_are_rejected(self):
        with self.Session() as session:
            token = issue_challenge(session, self.user_id, "mfa_verify")
            challenge = session.query(UserAuthChallenge).one()
            with self.assertRaises(ChallengeError):
                resolve_challenge(session, token, expected_phases={"password_change"})

            challenge.expires_at = datetime.utcnow() - timedelta(seconds=1)
            session.commit()
            with self.assertRaises(ChallengeError):
                resolve_challenge(session, token)

            challenge.expires_at = datetime.utcnow() + timedelta(minutes=1)
            session.commit()
            consume_challenge(session, challenge)
            with self.assertRaises(ChallengeError):
                resolve_challenge(session, token)

    def test_attempt_limit_consumes_challenge(self):
        with self.Session() as session:
            token = issue_challenge(session, self.user_id, "mfa_verify")
            challenge = resolve_challenge(session, token)
            for _ in range(4):
                self.assertFalse(record_failed_attempt(session, challenge, maximum_attempts=5))
            self.assertTrue(record_failed_attempt(session, challenge, maximum_attempts=5))
            with self.assertRaises(ChallengeError):
                resolve_challenge(session, token)


if __name__ == "__main__":
    unittest.main()
