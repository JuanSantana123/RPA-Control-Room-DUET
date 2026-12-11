"""
Uma Execution pode ficar "running" depois que o serviço do Cheetah
reinicia: o Agent passa a responder ao STOP que o execution_id não
corresponde à execução ativa. O STOP do operador deve procurar o
processo pelo PID e, se ele não existir mais, marcar a Execution como
"unknown" em vez de mantê-la presa indefinidamente.
"""

import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from sqlalchemy import Column, MetaData, Table, create_engine
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import sessionmaker

import api.executions as executions_api
import executions.reconciliation as service
from models import Agent, Execution



@compiles(JSONB, "sqlite")
def _jsonb_no_sqlite(_type, _compiler, **_kw):
    return "JSON"


RESPOSTA_ID_DIFERENTE = {
    "status": "error",
    "message": "Execution ID não corresponde à execução atualmente ativa no Agent.",
    "agent_id": "AGENT-ONE",
    "execution_id": 17,
    "current_execution_id": None,
}


class UntrackedExecutionStopTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite+pysqlite:///:memory:")
        # Cópias sem CHECK/FOREIGN KEY específicos do PostgreSQL:
        # o teste cobre a regra de STOP, não o schema.
        metadata = MetaData()
        for tabela in (Agent.__table__, Execution.__table__):
            Table(
                tabela.name,
                metadata,
                *(
                    Column(coluna.name, coluna.type, primary_key=coluna.primary_key)
                    for coluna in tabela.columns
                ),
            )
        metadata.create_all(self.engine)
        self.Session = sessionmaker(bind=self.engine)
        with self.Session() as db:
            db.add(
                Agent(
                    agent_id="AGENT-ONE",
                    agent_token_hash="hash",
                    agent_token_encrypted="encrypted",
                    name="VM1",
                    host="127.0.0.1",
                    port=8000,
                    tls_cert_sha256="ab" * 32,
                    rpa_directory="C:/rpa",
                    is_active=1,
                )
            )
            db.add(
                Execution(
                    id=17,
                    robot_name="servicenow_filas",
                    robot_filename="servicenow_filas.zip",
                    agent_id="AGENT-ONE",
                    status="running",
                    pid=None,
                )
            )
            db.commit()

        self.patches = [
            patch.object(service, "SessionLocal", self.Session),
            patch.object(executions_api, "SessionLocal", self.Session),
            patch.object(executions_api, "descriptografar_agent_token", return_value="token"),
        ]
        for item in self.patches:
            item.start()

    def tearDown(self):
        for item in self.patches:
            item.stop()
        self.engine.dispose()

    def _status(self):
        with self.Session() as db:
            return db.get(Execution, 17).status

    def _stop(self, resposta_agent):
        resposta = MagicMock(status_code=200)
        resposta.json.return_value = resposta_agent
        with patch.object(executions_api, "agent_post", return_value=resposta) as enviar:
            resultado = executions_api.stop_agent_execution(
                agent_id="AGENT-ONE",
                execution_id=17,
                usuario=SimpleNamespace(id=1),
            )
        # O STOP só viaja por HTTPS com o certificado fixado do Device.
        url = enviar.call_args.args[0]
        self.assertTrue(url.startswith("https://127.0.0.1:8000/"))
        self.assertEqual(enviar.call_args.kwargs["fingerprint"], "ab" * 32)
        return resultado

    def test_untracked_execution_without_pid_becomes_unknown(self):
        with patch.object(
            service,
            "reconciliar_execucao_running",
            return_value={"status": "waiting", "reason": "different_agent_execution_without_pid"},
        ):
            resultado = self._stop(RESPOSTA_ID_DIFERENTE)

        self.assertEqual(resultado["status"], "success")
        self.assertTrue(resultado["reconciled"])
        self.assertEqual(resultado["execution_status"], "unknown")
        self.assertEqual(self._status(), "unknown")

    def test_untracked_execution_with_live_process_stays_running(self):
        with patch.object(
            service,
            "reconciliar_execucao_running",
            return_value={"status": "waiting", "reason": "different_agent_execution_process_exists"},
        ):
            resultado = self._stop(RESPOSTA_ID_DIFERENTE)

        self.assertEqual(resultado["status"], "error")
        self.assertIn("Gerenciador de Tarefas", resultado["message"])
        self.assertEqual(self._status(), "running")

    def test_unconfirmed_process_state_never_becomes_unknown(self):
        with patch.object(
            service,
            "reconciliar_execucao_running",
            return_value={"status": "waiting", "reason": "process_existence_unknown"},
        ):
            resultado = self._stop(RESPOSTA_ID_DIFERENTE)

        self.assertEqual(resultado["status"], "error")
        self.assertEqual(self._status(), "running")

    def test_reconciled_dead_pid_reports_success(self):
        def reconciliar(execution_id):
            with self.Session() as db:
                db.get(Execution, execution_id).status = "unknown"
                db.commit()
            return {"status": "reconciled", "execution_status": "unknown"}

        with patch.object(service, "reconciliar_execucao_running", side_effect=reconciliar):
            resultado = self._stop(RESPOSTA_ID_DIFERENTE)

        self.assertEqual(resultado["status"], "success")
        self.assertEqual(self._status(), "unknown")

    def test_tracked_execution_refusal_keeps_original_behavior(self):
        with patch.object(service, "reconciliar_execucao_running") as reconciliar:
            resultado = self._stop(
                {"status": "error", "message": "Nenhum Robot está em execução"}
            )

        reconciliar.assert_not_called()
        self.assertEqual(resultado["status"], "error")
        self.assertEqual(self._status(), "running")


if __name__ == "__main__":
    unittest.main()
