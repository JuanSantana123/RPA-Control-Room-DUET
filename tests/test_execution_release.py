"""
Máquina presa não pode travar a fila.

Cobre: queda do Device sem perder a execução, início demorado,
liberação automática quando o Cheetah não conhece mais a execução,
motivo da espera na lista e o botão "Liberar máquina".
"""

import unittest
from datetime import datetime
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import requests
from pydantic import ValidationError
from sqlalchemy import Column, MetaData, Table, create_engine
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import sessionmaker

import agents.monitoring_service as monitor
import api.executions as executions_api
import executions.queue as fila
import executions.reconciliation as reconciliation
import executions.release as release
from executions.dispatch_tracking import acompanhar_despacho, despacho_em_andamento
from models import Agent, AutomationProject, Execution, Robot, RobotFolder, User
from schemas.executions import ExecutionQueueWait, ExecutionReleaseResponse

from tests.test_execution_dispatch_characterization import (  # noqa: F401
    RESERVED_ID,
    RUN,
    Resposta,
    despacho,
)


@compiles(JSONB, "sqlite")
def _jsonb_no_sqlite(_type, _compiler, **_kw):
    return "JSON"


MENSAGEM_CHEETAH_ANTIGO = (
    "O processo do Robot não disponibilizou um PID dentro do tempo esperado."
)


# ------------------------------------------------------------
# Início demorado (pytest: usa a fixture do despacho)
# ------------------------------------------------------------

def _assert_continua(despacho, resultado):
    assert resultado["status"] == "running"
    assert resultado["confirmation_pending"] is True
    assert despacho.execucao.status == "running"
    assert despacho.execucao.finished_at is None


def test_start_still_preparing_keeps_execution_running(despacho):  # noqa: F811
    despacho.respostas[RUN] = Resposta(
        payload={"status": "error", "execution_status": "preparing", "message": "x"}
    )
    _assert_continua(despacho, despacho.executar())


def test_start_stopped_during_preparation_waits_final_result(despacho):  # noqa: F811
    despacho.respostas[RUN] = Resposta(
        payload={"status": "error", "execution_status": "stopped", "message": "x"}
    )
    _assert_continua(despacho, despacho.executar())


def test_old_cheetah_slow_start_keeps_execution_running(despacho):  # noqa: F811
    despacho.respostas[RUN] = Resposta(
        payload={
            "status": "error",
            "execution_status": "error",
            "message": MENSAGEM_CHEETAH_ANTIGO,
        }
    )
    _assert_continua(despacho, despacho.executar())


def test_real_start_failure_still_ends_as_error(despacho):  # noqa: F811
    despacho.respostas[RUN] = Resposta(
        payload={"status": "error", "execution_status": "error", "message": "Falhou"}
    )
    assert despacho.executar()["status"] == "error"
    assert despacho.execucao.status == "error"


def test_dispatch_is_tracked_only_while_it_runs(despacho):  # noqa: F811
    vistos = []
    original = despacho._http

    def espiar(metodo, url, **kwargs):
        if url == RUN:
            vistos.append(despacho_em_andamento(RESERVED_ID))
        return original(metodo, url, **kwargs)

    despacho._http = espiar
    despacho.executar()
    assert vistos == [True]
    assert despacho_em_andamento(RESERVED_ID) is False


# ------------------------------------------------------------
# Banco em memória
# ------------------------------------------------------------

class ComBanco(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite+pysqlite:///:memory:")
        metadata = MetaData()
        for modelo in (Agent, Execution, Robot, RobotFolder, User, AutomationProject):
            tabela = modelo.__table__
            Table(
                tabela.name,
                metadata,
                *(
                    Column(c.name, c.type, primary_key=c.primary_key)
                    for c in tabela.columns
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
                    status="online",
                    accepting_work=True,
                    workload_role="rpa",
                    is_active=1,
                )
            )
            db.commit()
        self.criar(17, "running")

        reconciliation._sem_rastreio_desde.clear()
        fila._motivos_espera_registrados.clear()
        fila._execucao_bloqueante.clear()
        self.relogio = 1000.0
        for alvo, nome, valor in (
            (reconciliation, "SessionLocal", self.Session),
            (reconciliation, "descriptografar_agent_token", lambda _v: "token"),
            (reconciliation, "agora_monotonico", lambda: self.relogio),
            (release, "SessionLocal", self.Session),
            (release, "descriptografar_agent_token", lambda _v: "token"),
            (fila, "SessionLocal", self.Session),
            (fila, "descriptografar_agent_token", lambda _v: "token"),
            (executions_api, "SessionLocal", self.Session),
            (monitor, "SessionLocal", self.Session),
        ):
            item = patch.object(alvo, nome, valor)
            item.start()
            self.addCleanup(item.stop)
        self.addCleanup(self.engine.dispose)

    def criar(self, id_, status, pid=None, agent_id="AGENT-ONE"):
        with self.Session() as db:
            db.add(
                Execution(
                    id=id_,
                    source_type="robot",
                    robot_name="robo",
                    robot_filename="robo.zip",
                    agent_id=agent_id,
                    status=status,
                    priority="normal",
                    queued_at=datetime(2026, 12, 18, 10, 0),
                    pid=pid,
                )
            )
            db.commit()

    def execucao(self, id_=17):
        with self.Session() as db:
            return db.get(Execution, id_)

    def definir(self, modelo, chave, **campos):
        with self.Session() as db:
            objeto = db.get(modelo, chave)
            for nome, valor in campos.items():
                setattr(objeto, nome, valor)
            db.commit()


def resposta(payload, status_code=200):
    item = MagicMock(status_code=status_code)
    item.json.return_value = payload
    return item


class MonitorTests(ComBanco):
    def test_offline_device_keeps_execution_until_it_answers(self):
        with self.Session() as db:
            agente = db.query(Agent).one()
            agente.last_heartbeat = datetime(2020, 1, 1)
            db.commit()

        monitor.verificar_agents_offline()

        with self.Session() as db:
            self.assertEqual(db.query(Agent).one().status, "offline")
        atual = self.execucao()
        self.assertEqual(atual.status, "running")
        self.assertIsNone(atual.finished_at)
        self.assertIsNone(atual.error_message)


class ReconciliacaoTests(ComBanco):
    def reconciliar(self, payload, existe=None):
        def responder(url, **_kw):
            if "/execution/process/" in url:
                return resposta({"exists": existe})
            if isinstance(payload, BaseException):
                raise payload
            return resposta(payload)

        with patch.object(reconciliation, "agent_get", side_effect=responder):
            return reconciliation.reconciliar_execucao_running(17)

    LIVRE = {"execution_status": "idle", "active_execution_id": None, "last_execution": None}

    def test_pid_is_recovered_after_slow_start(self):
        self.reconciliar(
            {
                "execution_status": "running",
                "last_execution": {"execution_id": 17, "status": "running", "pid": 4321},
            }
        )
        self.assertEqual(self.execucao().pid, 4321)

    def test_preparing_execution_is_recognized_by_active_id(self):
        resultado = self.reconciliar(
            {
                "execution_status": "running",
                "active_execution_id": 17,
                "last_execution": {"execution_id": 9, "status": "success"},
            }
        )
        self.assertEqual(resultado["status"], "running")

    def test_execution_unknown_to_idle_device_is_released_after_window(self):
        self.assertEqual(self.reconciliar(self.LIVRE)["status"], "waiting")
        self.relogio += 119
        self.reconciliar(self.LIVRE)
        self.assertEqual(self.execucao().status, "running")
        self.relogio += 1
        resultado = self.reconciliar(self.LIVRE)
        self.assertEqual(resultado["execution_status"], "unknown")
        self.assertEqual(self.execucao().status, "unknown")
        self.assertIsNotNone(self.execucao().finished_at)

    def test_lost_contact_restarts_the_window(self):
        self.reconciliar(self.LIVRE)
        self.relogio += 100
        self.reconciliar(requests.ConnectionError())
        self.relogio += 100
        self.reconciliar(self.LIVRE)
        self.assertEqual(self.execucao().status, "running")

    def test_busy_old_cheetah_never_releases_by_itself(self):
        ocupado = {
            "execution_status": "running",
            "last_execution": {"execution_id": 9, "status": "success"},
        }
        self.reconciliar(ocupado)
        self.relogio += 999
        self.reconciliar(ocupado)
        self.assertEqual(self.execucao().status, "running")

    def test_dispatch_in_progress_is_never_released(self):
        with acompanhar_despacho() as marcar:
            marcar(17)
            self.reconciliar(self.LIVRE)
            self.relogio += 999
            resultado = self.reconciliar(self.LIVRE)
        self.assertEqual(resultado["reason"], "dispatch_in_progress")
        self.assertEqual(self.execucao().status, "running")


class MotivoDaEsperaTests(ComBanco):
    def setUp(self):
        super().setUp()
        self.criar(18, "queued")

    def ciclo(self, estado):
        with (
            patch.object(fila, "reconciliar_execucoes_running"),
            patch.object(fila, "agent_get", return_value=resposta(estado)),
        ):
            fila.processar_ciclo_fila()

    def espera(self):
        lista = executions_api.list_executions(usuario=SimpleNamespace(id=1))
        return next(e for e in lista["executions"] if e["id"] == 18)["queue_wait"]

    def test_row_without_evaluation_has_no_reason(self):
        self.assertIsNone(self.espera())

    def test_busy_device_names_the_blocking_execution(self):
        self.ciclo({"execution_status": "running", "active_execution_id": 17})
        self.assertEqual(
            self.espera(),
            {"reason": "agent_busy", "execution_id": 17, "execution_active": True},
        )

    def test_blocking_execution_already_closed_here_is_reported(self):
        self.definir(Execution, 17, status="error")
        self.ciclo(
            {
                "execution_status": "running",
                "last_execution": {"execution_id": 17, "status": "running"},
            }
        )
        self.assertEqual(
            self.espera(),
            {"reason": "agent_busy", "execution_id": 17, "execution_active": False},
        )

    def test_finished_last_execution_is_not_blamed(self):
        self.definir(Execution, 17, status="success")
        self.ciclo(
            {
                "execution_status": "running",
                "last_execution": {"execution_id": 17, "status": "success"},
            }
        )
        self.assertIsNone(self.espera()["execution_id"])

    def test_reserved_device_names_the_running_execution(self):
        with patch.object(fila, "_executar_robot", return_value={"agent_busy": True}), \
                patch.object(fila, "obter_contexto_execucao_log", return_value={}):
            self.ciclo({"execution_status": "idle"})
        self.assertEqual(
            self.espera(),
            {"reason": "agent_reserved", "execution_id": 17, "execution_active": True},
        )

    def test_running_row_has_no_queue_reason(self):
        self.ciclo({"execution_status": "running", "active_execution_id": 17})
        lista = executions_api.list_executions(usuario=SimpleNamespace(id=1))
        linha = next(e for e in lista["executions"] if e["id"] == 17)
        self.assertIsNone(linha["queue_wait"])

    def test_contract_rejects_unknown_reason(self):
        with self.assertRaises(ValidationError):
            ExecutionQueueWait(reason="qualquer", execution_id=None, execution_active=False)


class LiberarMaquinaTests(ComBanco):
    def liberar(self, *respostas, execution_id=17, estado=None, existe=False):
        def consultar(url, **_kw):
            if "/execution/process/" in url:
                return resposta({"exists": existe})
            return resposta(estado or ReconciliacaoTests.LIVRE)

        with (
            patch.object(release, "agent_post", side_effect=list(respostas)) as enviar,
            patch.object(reconciliation, "agent_get", side_effect=consultar),
        ):
            resultado = release.liberar_maquina("AGENT-ONE", execution_id)
        self.chamadas = [c.args[0].split(":8000")[1] for c in enviar.call_args_list]
        for chamada in enviar.call_args_list:
            self.assertEqual(chamada.kwargs["fingerprint"], "ab" * 32)
        return ExecutionReleaseResponse.model_validate(resultado)

    def ok(self, release_status):
        return resposta({"status": "success", "release_status": release_status})

    def test_released_machine_closes_execution_as_unknown(self):
        resultado = self.liberar(self.ok("released"))
        self.assertEqual(resultado.release_status, "released")
        self.assertEqual(self.execucao().status, "unknown")

    def test_idle_machine_closes_execution_as_unknown(self):
        resultado = self.liberar(self.ok("idle"))
        self.assertEqual(resultado.status, "success")
        self.assertEqual(self.execucao().status, "unknown")

    def test_final_result_known_by_device_wins_over_unknown(self):
        resultado = self.liberar(
            self.ok("idle"),
            estado={
                "execution_status": "idle",
                "last_execution": {"execution_id": 17, "status": "success"},
            },
        )
        self.assertEqual(resultado.execution_status, "success")
        self.assertEqual(self.execucao().status, "success")

    def test_robot_being_closed_keeps_execution_until_result(self):
        resultado = self.liberar(self.ok("stopping"))
        self.assertEqual(resultado.release_status, "stopping")
        self.assertEqual(self.execucao().status, "running")

    def test_machine_busy_with_another_execution(self):
        resultado = self.liberar(
            resposta({"status": "error", "current_execution_id": 99})
        )
        self.assertEqual(resultado.status, "success")
        self.assertIn("#99", resultado.message)
        self.assertEqual(self.execucao().status, "unknown")

    def test_surviving_process_is_reported(self):
        self.definir(Execution, 17, pid=4321)
        resultado = self.liberar(self.ok("idle"), existe=True)
        self.assertEqual(self.execucao().status, "unknown")
        self.assertIn("4321", resultado.message)

    def test_unreachable_machine_frees_only_the_queue(self):
        resultado = self.liberar(requests.ConnectionError())
        self.assertEqual(resultado.release_status, "database_only")
        self.assertIn("não respondeu", resultado.message)
        self.assertEqual(self.execucao().status, "unknown")

    def test_old_cheetah_falls_back_to_stop(self):
        resultado = self.liberar(resposta({}, 404), resposta({"status": "success"}))
        self.assertEqual(self.chamadas, ["/execution/release", "/execution/stop"])
        self.assertEqual(resultado.release_status, "stopping")
        self.assertEqual(self.execucao().status, "running")

    def test_old_cheetah_that_cannot_stop_asks_for_service_restart(self):
        resultado = self.liberar(
            resposta({}, 404), resposta({"status": "error", "message": "interno"})
        )
        self.assertEqual(resultado.release_status, "database_only")
        self.assertIn("Cheetah", resultado.message)
        self.assertNotIn("interno", resultado.message)
        self.assertEqual(self.execucao().status, "unknown")

    def test_execution_already_closed_here_still_frees_the_machine(self):
        self.definir(Execution, 17, status="error")
        resultado = self.liberar(self.ok("released"))
        self.assertEqual(self.chamadas, ["/execution/release"])
        self.assertEqual(resultado.status, "success")
        self.assertEqual(self.execucao().status, "error")

    def test_unreachable_machine_with_nothing_to_free_is_an_error(self):
        self.definir(Execution, 17, status="error")
        self.assertEqual(self.liberar(requests.ConnectionError()).status, "error")

    def test_queued_execution_is_refused(self):
        self.criar(18, "queued")
        resultado = self.liberar(execution_id=18)
        self.assertEqual(resultado.status, "error")
        self.assertEqual(self.execucao(18).status, "queued")

    def test_execution_of_another_device_is_refused(self):
        self.criar(19, "running", agent_id="AGENT-TWO")
        self.assertEqual(self.liberar(execution_id=19).status, "error")
        self.assertEqual(self.execucao(19).status, "running")

    def test_dispatch_in_progress_is_refused(self):
        with acompanhar_despacho() as marcar:
            marcar(17)
            resultado = self.liberar()
        self.assertEqual(resultado.status, "error")
        self.assertEqual(self.execucao().status, "running")

    def test_queue_is_preserved(self):
        self.criar(18, "queued")
        self.liberar(self.ok("released"))
        self.assertEqual(self.execucao(18).status, "queued")

    def test_route_requires_stop_permission_and_typed_response(self):
        rota = next(
            r
            for r in executions_api.router.routes
            if r.path == "/agents/{agent_id}/execution/release"
        )
        self.assertIs(rota.response_model, ExecutionReleaseResponse)
        stop = next(
            r
            for r in executions_api.router.routes
            if r.path == "/agents/{agent_id}/execution/stop"
        )

        def permissoes(r):
            return [
                tuple(c.cell_contents for c in d.call.__closure__ or ())
                for d in r.dependant.dependencies
            ]

        self.assertEqual(
            [str(p) for p in permissoes(rota)], [str(p) for p in permissoes(stop)]
        )


if __name__ == "__main__":
    unittest.main()
