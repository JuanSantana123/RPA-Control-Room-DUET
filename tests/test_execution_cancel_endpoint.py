"""POST /executions/{id}/cancel usa o cancelamento atômico da fila.

O endpoint não pode ler "queued" e depois gravar "cancelled": entre as
duas coisas o Worker pode despachar a execução. Aqui o banco falso
sempre mostra a execução como "queued" (a leitura antiga), enquanto o
cancelamento atômico informa o resultado real. As respostas JSON são
as mesmas de antes da mudança.
"""

import os
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

import api.executions as api_executions
from executions.cancellation import ResultadoCancelamento


RUN_DATABASE_TESTS = os.getenv("SAVANNAZ_RUN_DATABASE_TESTS") == "true"

if RUN_DATABASE_TESTS:
    from sqlalchemy import text
    from sqlalchemy.orm import Session

    import models  # noqa: F401
    from database import criar_banco, engine
    from models import Agent, Execution


EXECUTION_ID = 42
USUARIO = SimpleNamespace(id=3)


class Consulta:
    def filter(self, *args, **kwargs):
        return self

    def first(self):
        # Leitura que o fluxo antigo fazia: ainda parece "queued".
        return SimpleNamespace(id=EXECUTION_ID, status="queued")


class BancoFalso:
    def __init__(self):
        self.commits = 0
        self.rollbacks = 0
        self.fechado = False

    def query(self, *args, **kwargs):
        return Consulta()

    def commit(self):
        self.commits += 1

    def rollback(self):
        self.rollbacks += 1

    def close(self):
        self.fechado = True


@pytest.fixture
def cancelamento(monkeypatch):
    banco = BancoFalso()
    atomico = MagicMock()
    falha = MagicMock()
    monkeypatch.setattr(api_executions, "SessionLocal", lambda: banco)
    monkeypatch.setattr(
        api_executions, "cancelar_execucao_na_fila", atomico, raising=False
    )
    monkeypatch.setattr(api_executions, "registrar_falha_cancelamento_fila", falha)
    return SimpleNamespace(banco=banco, atomico=atomico, falha=falha)


def cancelar():
    return api_executions.cancel_execution(
        execution_id=EXECUTION_ID, usuario=USUARIO
    )


def test_cancels_queued_execution(cancelamento):
    cancelamento.atomico.return_value = ResultadoCancelamento("cancelled")

    assert cancelar() == {
        "status": "success",
        "message": "Execução da fila cancelada com sucesso.",
        "execution_id": EXECUTION_ID,
    }
    _, kwargs = cancelamento.atomico.call_args
    assert kwargs["execution_id"] == EXECUTION_ID
    assert kwargs["error_message"] == "Execução cancelada pelo usuário."
    assert cancelamento.banco.fechado


def test_worker_won_the_race(cancelamento):
    cancelamento.atomico.return_value = ResultadoCancelamento(
        "not_queued", "running"
    )

    assert cancelar() == {
        "status": "error",
        "message": "Somente execuções que estão na fila podem ser canceladas.",
        "execution_id": EXECUTION_ID,
        "status_atual": "running",
    }
    assert cancelamento.banco.commits == 0


def test_execution_not_found(cancelamento):
    cancelamento.atomico.return_value = ResultadoCancelamento("not_found")

    assert cancelar() == {
        "status": "error",
        "message": "Execução não encontrada",
        "execution_id": EXECUTION_ID,
    }


def test_database_failure_is_logged_without_details(cancelamento):
    cancelamento.atomico.side_effect = RuntimeError("detalhe interno do banco")

    resposta = cancelar()

    assert resposta == {
        "status": "error",
        "message": "Não foi possível cancelar a execução.",
        "execution_id": EXECUTION_ID,
    }
    assert "detalhe interno" not in str(resposta)
    cancelamento.falha.assert_called_once()
    assert cancelamento.banco.rollbacks == 1
    assert cancelamento.banco.fechado


@unittest.skipUnless(
    RUN_DATABASE_TESTS,
    "Defina SAVANNAZ_RUN_DATABASE_TESTS=true somente em um PostgreSQL descartável.",
)
class CancelEndpointDatabaseTests(unittest.TestCase):
    """O endpoint real, com o UPDATE atômico no PostgreSQL."""

    def setUp(self):
        if "savannaz_test" not in os.environ["DATABASE_URL"]:
            self.fail("Os testes de banco exigem um banco descartável chamado savannaz_test.")
        self._reset_database()
        criar_banco()
        with Session(engine) as session:
            session.add(Agent(
                agent_id="DEV-1",
                agent_token_hash="hash-DEV-1",
                agent_token_encrypted="enc-DEV-1",
                name="DEV-1",
                port=8000,
                rpa_directory="C:\\RPA",
                status="online",
                accepting_work=True,
                is_active=1,
            ))
            session.commit()

    def tearDown(self):
        engine.dispose()
        self._reset_database()

    def _reset_database(self):
        with engine.begin() as connection:
            connection.execute(text("DROP SCHEMA public CASCADE"))
            connection.execute(text("CREATE SCHEMA public"))

    def _criar_execucao(self, status):
        with Session(engine) as session:
            execucao = Execution(
                agent_id="DEV-1",
                robot_name="r",
                robot_filename="r.zip",
                status=status,
            )
            session.add(execucao)
            session.commit()
            return execucao.id

    def _execucao(self, execution_id):
        with Session(engine) as session:
            return session.get(Execution, execution_id)

    def test_cancela_execucao_na_fila(self):
        execution_id = self._criar_execucao("queued")

        resposta = api_executions.cancel_execution(
            execution_id=execution_id, usuario=USUARIO
        )

        self.assertEqual(resposta["status"], "success")
        execucao = self._execucao(execution_id)
        self.assertEqual(execucao.status, "cancelled")
        self.assertIsNotNone(execucao.finished_at)
        self.assertEqual(execucao.error_message, "Execução cancelada pelo usuário.")

    def test_nao_altera_execucao_em_andamento(self):
        execution_id = self._criar_execucao("running")

        resposta = api_executions.cancel_execution(
            execution_id=execution_id, usuario=USUARIO
        )

        self.assertEqual(resposta["status"], "error")
        self.assertEqual(resposta["status_atual"], "running")
        execucao = self._execucao(execution_id)
        self.assertEqual(execucao.status, "running")
        self.assertIsNone(execucao.finished_at)

    def test_execucao_inexistente(self):
        resposta = api_executions.cancel_execution(
            execution_id=999999, usuario=USUARIO
        )

        self.assertEqual(resposta["message"], "Execução não encontrada")
