import inspect
import json
import unittest
from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest.mock import patch

from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from agents import enrollment_service
from agents.catalog_service import (
    cancelar_provisionamento_agent_service,
    excluir_agent_service,
)
from agents.enrollment_service import (
    AgentEnrollmentError,
    issue_enrollment_grant,
    redeem_enrollment_grant,
)
from models import AgentEnrollmentGrant, Base
from schemas.agent_enrollment import AgentEnrollmentRedeemRequest


class AgentEnrollmentTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite+pysqlite:///:memory:")
        Base.metadata.create_all(self.engine, tables=[AgentEnrollmentGrant.__table__])
        self.Session = sessionmaker(bind=self.engine)
        self.now = datetime(2026, 10, 19, 12, 0, 0)

    def tearDown(self):
        self.engine.dispose()

    def _active_agent(self):
        return SimpleNamespace(agent_id="AGENT-ONE", is_active=1, port=8000)

    def test_grant_is_persisted_as_hash_only_and_redeemed_once(self):
        with self.Session() as session, patch(
            "agents.enrollment_service.local_now_naive",
            return_value=self.now,
        ):
            plaintext = issue_enrollment_grant("AGENT-ONE", session)
            session.commit()
            record = session.query(AgentEnrollmentGrant).one()

            self.assertNotEqual(record.grant_hash, plaintext)
            self.assertEqual(len(record.grant_hash), 64)
            self.assertFalse(hasattr(record, "grant"))

            active_agent = self._active_agent()
            with patch(
                "agents.enrollment_service.buscar_agent_por_id_para_atualizacao",
                return_value=active_agent,
            ), patch(
                "agents.enrollment_service.montar_bootstrap_agent",
                return_value={"agent_id": "AGENT-ONE", "agent_token": "permanent-secret"},
            ):
                bootstrap = redeem_enrollment_grant(plaintext, 8123, session)
                self.assertEqual(bootstrap["agent_id"], "AGENT-ONE")
                self.assertEqual(active_agent.port, 8123)
                with self.assertRaises(AgentEnrollmentError):
                    redeem_enrollment_grant(plaintext, 8123, session)

    def test_redemption_stores_device_certificate_pin_and_rejects_malformed_pin(self):
        with self.Session() as session, patch(
            "agents.enrollment_service.local_now_naive",
            return_value=self.now,
        ):
            malformed = issue_enrollment_grant("AGENT-ONE", session)
            session.commit()
            agent = self._active_agent()
            with patch(
                "agents.enrollment_service.buscar_agent_por_id_para_atualizacao",
                return_value=agent,
            ), patch(
                "agents.enrollment_service.montar_bootstrap_agent",
                return_value={"agent_id": "AGENT-ONE"},
            ):
                with self.assertRaisesRegex(AgentEnrollmentError, "inválido ou expirado"):
                    redeem_enrollment_grant(
                        malformed, 8123, session, tls_cert_sha256="nao-e-sha256"
                    )
                self.assertFalse(hasattr(agent, "tls_cert_sha256"))

                valid = issue_enrollment_grant("AGENT-ONE", session)
                session.commit()
                redeem_enrollment_grant(
                    valid, 8123, session, tls_cert_sha256=":".join(["AB"] * 32)
                )
                self.assertEqual(agent.tls_cert_sha256, "ab" * 32)

    def test_new_grant_supersedes_previous_one(self):
        with self.Session() as session, patch(
            "agents.enrollment_service.local_now_naive",
            return_value=self.now,
        ):
            first = issue_enrollment_grant("AGENT-ONE", session)
            second = issue_enrollment_grant("AGENT-ONE", session)
            session.commit()

            records = session.query(AgentEnrollmentGrant).order_by(AgentEnrollmentGrant.id).all()
            self.assertIsNotNone(records[0].consumed_at)
            self.assertIsNone(records[1].consumed_at)
            self.assertNotEqual(first, second)

    def test_latest_grant_and_explicit_invalidation_share_the_transaction(self):
        self.assertTrue(hasattr(enrollment_service, "latest_enrollment_grant"))
        self.assertTrue(hasattr(enrollment_service, "invalidate_enrollment_grants"))
        with self.Session() as session, patch(
            "agents.enrollment_service.local_now_naive",
            return_value=self.now,
        ):
            issue_enrollment_grant("AGENT-ONE", session)
            record = enrollment_service.latest_enrollment_grant("AGENT-ONE", session)

            self.assertIsNotNone(record)
            self.assertIsNone(record.consumed_at)
            changed = enrollment_service.invalidate_enrollment_grants(
                "AGENT-ONE",
                session,
                now=self.now + timedelta(minutes=5),
            )

            self.assertEqual(changed, 1)
            self.assertEqual(record.consumed_at, self.now + timedelta(minutes=5))

    def test_cancel_pending_agent_invalidates_grants_before_commit(self):
        agent = SimpleNamespace(
            agent_id="AGENT-ONE",
            name="",
            host=None,
            port=8000,
            is_active=1,
        )
        with self.Session() as session, patch(
            "agents.enrollment_service.local_now_naive",
            return_value=self.now,
        ):
            issue_enrollment_grant("AGENT-ONE", session)
            session.commit()

            with patch(
                "agents.catalog_service.buscar_agent_por_id",
                return_value=agent,
            ):
                response = excluir_agent_service("AGENT-ONE", session)

            record = session.query(AgentEnrollmentGrant).one()
            self.assertEqual(response["status"], "success")
            self.assertEqual(agent.is_active, 0)
            self.assertIsNotNone(record.consumed_at)

    def test_expired_or_inactive_grant_uses_same_controlled_error(self):
        with self.Session() as session, patch(
            "agents.enrollment_service.local_now_naive",
            return_value=self.now,
        ):
            expired = issue_enrollment_grant("AGENT-ONE", session)
            record = session.query(AgentEnrollmentGrant).one()
            record.expires_at = self.now - timedelta(seconds=1)
            session.commit()

            with patch(
                "agents.enrollment_service.buscar_agent_por_id_para_atualizacao",
                return_value=self._active_agent(),
            ), self.assertRaisesRegex(AgentEnrollmentError, "inválido ou expirado"):
                redeem_enrollment_grant(expired, 8123, session)

            current = issue_enrollment_grant("AGENT-ONE", session)
            session.commit()
            with patch(
                "agents.enrollment_service.buscar_agent_por_id_para_atualizacao",
                return_value=SimpleNamespace(agent_id="AGENT-ONE", is_active=0),
            ):
                with self.assertRaisesRegex(AgentEnrollmentError, "inválido ou expirado"):
                    redeem_enrollment_grant(current, 8123, session)

    def test_cancelamento_especifico_recusa_agent_que_ja_recebeu_heartbeat(self):
        connected = SimpleNamespace(
            agent_id="AGENT-ONE",
            is_active=1,
            last_heartbeat=self.now,
        )
        with self.Session() as session, patch(
            "agents.catalog_service.buscar_agent_por_id_para_atualizacao",
            return_value=connected,
        ), patch("agents.catalog_service.desativar_agent") as deactivate:
            response = cancelar_provisionamento_agent_service("AGENT-ONE", session)

        self.assertEqual(response["status"], "error")
        self.assertEqual(response["error_code"], "agent_already_connected")
        deactivate.assert_not_called()

    def test_cancelamento_especifico_trava_e_invalida_pendencia_na_mesma_transacao(self):
        pending = SimpleNamespace(
            agent_id="AGENT-ONE",
            is_active=1,
            last_heartbeat=None,
        )
        with self.Session() as session, patch(
            "agents.catalog_service.buscar_agent_por_id_para_atualizacao",
            return_value=pending,
        ) as locked_lookup, patch(
            "agents.catalog_service.invalidate_enrollment_grants",
            return_value=1,
        ) as invalidate:
            response = cancelar_provisionamento_agent_service("AGENT-ONE", session)

        self.assertEqual(response["status"], "success")
        self.assertEqual(pending.is_active, 0)
        locked_lookup.assert_called_once_with(session, "AGENT-ONE")
        invalidate.assert_called_once_with("AGENT-ONE", session)

    def test_redemption_declares_row_lock_for_concurrent_consumers(self):
        source = inspect.getsource(redeem_enrollment_grant)
        self.assertIn("with_for_update", source)

    def test_emission_is_serialized_and_database_allows_only_one_active_grant(self):
        source = inspect.getsource(issue_enrollment_grant)
        self.assertIn("pg_advisory_xact_lock", source)

        with self.Session() as session:
            session.add_all([
                AgentEnrollmentGrant(
                    grant_hash="a" * 64,
                    agent_id="AGENT-ONE",
                    expires_at=self.now + timedelta(hours=1),
                ),
                AgentEnrollmentGrant(
                    grant_hash="b" * 64,
                    agent_id="AGENT-ONE",
                    expires_at=self.now + timedelta(hours=1),
                ),
            ])
            with self.assertRaises(IntegrityError):
                session.commit()

    def test_public_exchange_is_no_store_and_redacts_invalid_details(self):
        from api.agents import redeem_agent_enrollment

        request = AgentEnrollmentRedeemRequest(grant="x" * 40, port=8123)
        with self.Session() as session, patch(
            "api.agents.redeem_enrollment_grant",
            return_value={"agent_id": "AGENT-ONE", "agent_token": "permanent-secret"},
        ) as redeem:
            response = redeem_agent_enrollment(request, session)
            self.assertEqual(response.headers["cache-control"], "no-store")
            self.assertEqual(response.status_code, 200)
            redeem.assert_called_once_with(request.grant, request.port, session, tls_cert_sha256=None)

        with self.Session() as session, patch(
            "api.agents.redeem_enrollment_grant",
            side_effect=AgentEnrollmentError("internal distinction"),
        ):
            response = redeem_agent_enrollment(request, session)
            body = json.loads(response.body)
            self.assertEqual(response.status_code, 401)
            self.assertEqual(body["message"], "Convite de instalação inválido ou expirado.")
            self.assertNotIn("internal distinction", response.body.decode("utf-8"))


if __name__ == "__main__":
    unittest.main()
