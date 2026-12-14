"""Sessões do Lion: hash das credenciais, inatividade e um computador por vez.

O banco guarda somente o SHA-256 do session_id do navegador e do
access_token da API. A sessão do navegador expira depois de 30 minutos
sem uso (só POST /auth/activity conta como uso) e um login novo encerra
a sessão do navegador anterior da mesma pessoa.
"""

import os
import unittest
from datetime import datetime, timedelta
from unittest.mock import patch

os.environ.setdefault("DATABASE_URL", "postgresql://savannaz_test:savannaz_test@127.0.0.1:1/savannaz_test")

from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from auth.authentication_service import fazer_logout_service
from auth.dependencies import validar_usuario_bearer
from auth.origin_security import obter_origins_permitidos
from auth.secure_access_service import create_browser_session
from auth.session import (
    obter_usuario_da_sessao,
    registrar_atividade_sessao,
    resolver_sessao_navegador,
)
from auth.session_credentials import (
    MOTIVO_EXPIRADA,
    MOTIVO_INATIVIDADE,
    MOTIVO_LOGOUT,
    MOTIVO_SUBSTITUIDA,
    SESSAO_ENCERRADA_HEADER,
    hash_credencial,
)
from models import Base, User, UserSession


class SessionSecurityTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite+pysqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(
            self.engine,
            tables=[User.__table__, UserSession.__table__],
        )
        self.Session = sessionmaker(bind=self.engine)
        with self.Session() as db:
            user = User(
                username="operador",
                password_hash="test-only",
                name="Operador",
                is_active=1,
            )
            db.add(user)
            db.commit()
            self.user_id = user.id

        self.patches = [
            patch("auth.session.SessionLocal", self.Session),
            patch("auth.dependencies.SessionLocal", self.Session),
            patch("auth.secure_access_service.registrar_sessao_criada"),
            patch("auth.authentication_service.registrar_logout"),
        ]
        for active in self.patches:
            active.start()

    def tearDown(self):
        for active in self.patches:
            active.stop()
        self.engine.dispose()

    # --------------------------------------------------------
    # Auxiliares
    # --------------------------------------------------------

    def _login(self) -> str:
        with self.Session() as db:
            user = db.get(User, self.user_id)
            return create_browser_session(db, user)

    def _sessao(self, session_id: str) -> UserSession:
        with self.Session() as db:
            sessao = (
                db.query(UserSession)
                .filter(UserSession.session_id == hash_credencial(session_id))
                .one()
            )
            db.expunge(sessao)
            return sessao

    def _alterar(self, session_id: str, **valores) -> None:
        with self.Session() as db:
            db.query(UserSession).filter(
                UserSession.session_id == hash_credencial(session_id)
            ).update(valores)
            db.commit()

    def _criar_token_api(self, token: str) -> None:
        with self.Session() as db:
            db.add(UserSession(
                access_token=hash_credencial(token),
                user_id=self.user_id,
                expires_at=datetime.utcnow() + timedelta(hours=1),
                revoked=0,
            ))
            db.commit()

    def _valores_guardados(self) -> list[str]:
        with self.Session() as db:
            return [
                value
                for row in db.query(UserSession).all()
                for value in (row.session_id, row.access_token)
                if value is not None
            ]

    # --------------------------------------------------------
    # Hash
    # --------------------------------------------------------

    def test_browser_session_is_stored_only_as_hash(self):
        session_id = self._login()

        self.assertEqual(self._valores_guardados(), [hash_credencial(session_id)])
        self.assertNotIn(session_id, self._valores_guardados())
        self.assertEqual(obter_usuario_da_sessao(session_id).id, self.user_id)
        self.assertIsNone(obter_usuario_da_sessao(hash_credencial(session_id)))

    def test_api_token_is_validated_by_hash(self):
        self._criar_token_api("api-token-value")

        self.assertNotIn("api-token-value", self._valores_guardados())
        self.assertEqual(validar_usuario_bearer("api-token-value").id, self.user_id)
        with self.assertRaises(HTTPException) as erro:
            validar_usuario_bearer(hash_credencial("api-token-value"))
        self.assertEqual(erro.exception.status_code, 401)

    def test_logout_revokes_cookie_and_token_by_hash(self):
        session_id = self._login()
        self._criar_token_api("api-token-value")

        with self.Session() as db:
            user = db.get(User, self.user_id)
            fazer_logout_service(
                usuario=user,
                db=db,
                session_id=session_id,
                access_token="api-token-value",
            )

        resultado = resolver_sessao_navegador(session_id)
        self.assertIsNone(resultado.usuario)
        self.assertEqual(resultado.motivo, MOTIVO_LOGOUT)
        with self.assertRaises(HTTPException):
            validar_usuario_bearer("api-token-value")

    # --------------------------------------------------------
    # Um computador por vez
    # --------------------------------------------------------

    def test_new_login_ends_previous_browser_session_but_keeps_api_token(self):
        self._criar_token_api("api-token-value")
        primeira = self._login()
        segunda = self._login()

        anterior = resolver_sessao_navegador(primeira)
        self.assertIsNone(anterior.usuario)
        self.assertEqual(anterior.motivo, MOTIVO_SUBSTITUIDA)
        self.assertEqual(resolver_sessao_navegador(segunda).usuario.id, self.user_id)
        self.assertEqual(validar_usuario_bearer("api-token-value").id, self.user_id)

    # --------------------------------------------------------
    # Inatividade e tempo total
    # --------------------------------------------------------

    def test_session_expires_after_thirty_minutes_without_activity(self):
        session_id = self._login()
        self._alterar(
            session_id,
            last_activity_at=datetime.utcnow() - timedelta(minutes=31),
        )

        resultado = resolver_sessao_navegador(session_id)

        self.assertIsNone(resultado.usuario)
        self.assertEqual(resultado.motivo, MOTIVO_INATIVIDADE)
        sessao = self._sessao(session_id)
        self.assertEqual(sessao.revoked, 1)
        self.assertEqual(sessao.revoked_reason, MOTIVO_INATIVIDADE)

    def test_ordinary_requests_do_not_count_as_activity(self):
        session_id = self._login()
        antes = datetime.utcnow() - timedelta(minutes=20)
        self._alterar(session_id, last_activity_at=antes)

        resolver_sessao_navegador(session_id)

        self.assertEqual(self._sessao(session_id).last_activity_at, antes)

    def test_activity_renews_the_idle_window(self):
        session_id = self._login()
        self._alterar(
            session_id,
            last_activity_at=datetime.utcnow() - timedelta(minutes=29),
        )

        self.assertEqual(registrar_atividade_sessao(session_id).usuario.id, self.user_id)

        renovada = self._sessao(session_id).last_activity_at
        self.assertGreater(renovada, datetime.utcnow() - timedelta(minutes=1))

    def test_activity_does_not_extend_the_eight_hour_limit(self):
        session_id = self._login()
        self._alterar(session_id, expires_at=datetime.utcnow() - timedelta(seconds=1))

        resultado = registrar_atividade_sessao(session_id)

        self.assertIsNone(resultado.usuario)
        self.assertEqual(resultado.motivo, MOTIVO_EXPIRADA)

    def test_rows_without_activity_fall_back_to_creation_time(self):
        session_id = self._login()
        self._alterar(
            session_id,
            last_activity_at=None,
            created_at=datetime.utcnow() - timedelta(minutes=31),
        )

        self.assertEqual(
            resolver_sessao_navegador(session_id).motivo,
            MOTIVO_INATIVIDADE,
        )

    # --------------------------------------------------------
    # Contrato HTTP
    # --------------------------------------------------------

    def _cliente(self) -> TestClient:
        from api.auth import router

        app = FastAPI()
        app.include_router(router)
        return TestClient(app)

    def _origin(self) -> str:
        return sorted(obter_origins_permitidos())[0]

    def test_activity_endpoint_contract(self):
        session_id = self._login()
        cliente = self._cliente()
        cliente.cookies.set("session_id", session_id)

        resposta = cliente.post("/auth/activity", headers={"Origin": self._origin()})

        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(
            resposta.json(),
            {"status": "success", "idle_timeout_seconds": 1800},
        )

    def test_activity_endpoint_requires_trusted_origin(self):
        session_id = self._login()
        cliente = self._cliente()
        cliente.cookies.set("session_id", session_id)

        resposta = cliente.post("/auth/activity")

        self.assertEqual(resposta.status_code, 403)

    def test_ended_session_returns_reason_header_and_message(self):
        primeira = self._login()
        self._login()
        cliente = self._cliente()
        cliente.cookies.set("session_id", primeira)

        resposta = cliente.get("/auth/me")

        self.assertEqual(resposta.status_code, 401)
        self.assertEqual(resposta.headers[SESSAO_ENCERRADA_HEADER], MOTIVO_SUBSTITUIDA)
        self.assertEqual(
            resposta.json(),
            {"detail": "Sua sessão foi encerrada porque você entrou em outro computador."},
        )

    def test_idle_session_is_refused_by_activity_endpoint(self):
        session_id = self._login()
        self._alterar(
            session_id,
            last_activity_at=datetime.utcnow() - timedelta(minutes=31),
        )
        cliente = self._cliente()
        cliente.cookies.set("session_id", session_id)

        resposta = cliente.post("/auth/activity", headers={"Origin": self._origin()})

        self.assertEqual(resposta.status_code, 401)
        self.assertEqual(resposta.headers[SESSAO_ENCERRADA_HEADER], MOTIVO_INATIVIDADE)
        self.assertEqual(resposta.json(), {"detail": "Sua sessão expirou por inatividade."})

    def test_unknown_cookie_keeps_the_generic_answer(self):
        cliente = self._cliente()
        cliente.cookies.set("session_id", "nao-existe")

        resposta = cliente.get("/auth/me")

        self.assertEqual(resposta.status_code, 401)
        self.assertNotIn(SESSAO_ENCERRADA_HEADER, resposta.headers)
        self.assertEqual(resposta.json(), {"detail": "Usuário não autenticado."})


if __name__ == "__main__":
    unittest.main()
