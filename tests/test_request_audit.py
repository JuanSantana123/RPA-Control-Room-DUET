"""Auditoria genérica das ações de usuário feitas via HTTP."""

import json
import logging
from types import SimpleNamespace

from fastapi import Depends, FastAPI, HTTPException
from fastapi.testclient import TestClient

from core.event_logger import log_event
from core.http_middleware import RequestContextMiddleware
from core.logging_config import JsonFormatter
from core.request_context import register_request_actor
from vault.observability import registrar_evento_credencial_vault


class _Capture(logging.Handler):
    def __init__(self):
        super().__init__()
        self.records = []
        self.json = JsonFormatter()

    def emit(self, record):
        self.records.append(json.loads(self.json.format(record)))


def _usuario():
    # Dependência síncrona: roda no threadpool, numa cópia do contexto.
    usuario = SimpleNamespace(id=7, username="operadora")
    register_request_actor(usuario)
    return usuario


def _sem_permissao(usuario=Depends(_usuario)):
    raise HTTPException(status_code=403, detail="Usuário não possui permissão 'Robots:delete'.")


def _app():
    app = FastAPI()
    app.add_middleware(RequestContextMiddleware)

    @app.post("/robots/{robot_id}/run", summary="Executar robô")
    def executar(robot_id: int, usuario=Depends(_usuario)):
        return {"status": "success", "message": "Execução enfileirada."}

    @app.put("/schedules/{schedule_id}", summary="Atualizar agendamento")
    def atualizar(schedule_id: int, usuario=Depends(_usuario)):
        return {"status": "error", "message": "Agendamento inválido."}

    @app.delete("/robots/{robot_id}", summary="Excluir robô")
    def excluir(robot_id: int, usuario=Depends(_sem_permissao)):
        return {"status": "success"}

    @app.post("/vault/credentials", summary="Criar credencial")
    def criar(usuario=Depends(_usuario)):
        log_event(
            "Credencial criada",
            event="vault.credential.created",
            category="AUDIT",
            component="vault",
            status="success",
            actor_user_id=usuario.id,
            actor_username=usuario.username,
        )
        return {"status": "success"}

    @app.delete("/vault/credentials/{credential_id}", summary="Excluir credencial")
    def excluir_credencial(credential_id: int, usuario=Depends(_usuario)):
        # Caminho real: o Vault usa o logger diretamente, sem log_event.
        registrar_evento_credencial_vault(
            event="vault.credential.deleted",
            action="delete",
            message="Credencial excluída",
            credential_id=credential_id,
            credential_name="erp",
            usuario=usuario,
        )
        return {"status": "success"}

    @app.patch("/projects/{project_id}", summary="Atualizar projeto")
    def atualizar_projeto(project_id: int, usuario=Depends(_usuario)):
        # Loggers filhos chegam ao handler por propagação.
        logging.getLogger("control_room.development.teste").info(
            "Projeto atualizado",
            extra={"event": "development.project.updated", "category": "AUDIT", "ui_visible": True},
        )
        return {"status": "success"}

    @app.post("/agents/{agent_id}/execution/stop", summary="Parar execução do Device")
    def parar(agent_id: str, execution_id: int, usuario=Depends(_usuario)):
        return {"status": "success"}

    @app.get("/robots/{robot_id}")
    def ler(robot_id: int, usuario=Depends(_usuario)):
        return {"status": "success"}

    @app.post("/public/ping")
    def ping():
        return {"status": "success"}

    return app


def _run(call):
    capture = _Capture()
    logger = logging.getLogger("control_room")
    logger.addHandler(capture)
    try:
        call(TestClient(_app()))
    finally:
        logger.removeHandler(capture)
    return [record for record in capture.records if record["event"].startswith("http.action.")]


def test_accepted_action_records_actor_route_and_resource():
    records = _run(lambda client: client.post(
        "/robots/42/run?token=segredo-da-query", json={"password": "segredo-do-corpo"}
    ))

    assert len(records) == 1
    record = records[0]
    assert record["event"] == "http.action.accepted"
    assert record["status"] == "accepted"
    assert record["actor_user_id"] == 7
    assert record["actor_username"] == "operadora"
    assert record["endpoint"] == "/robots/{robot_id}/run"
    assert record["resource_type"] == "robot"
    assert record["resource_id"] == "42"
    assert record["message"] == "Solicitação aceita: Executar robô (robô #42)"
    assert record["client_ip"]
    serialized = json.dumps(record)
    assert "segredo-da-query" not in serialized
    assert "segredo-do-corpo" not in serialized
    assert "enfileirada" not in serialized


def test_json_status_error_with_http_200_is_rejected():
    records = _run(lambda client: client.put("/schedules/3"))
    assert [r["status"] for r in records] == ["rejected"]
    assert records[0]["level"] == "WARNING"


def test_forbidden_action_is_denied_with_actor():
    records = _run(lambda client: client.delete("/robots/9"))
    assert [r["status"] for r in records] == ["denied"]
    assert records[0]["actor_username"] == "operadora"
    assert records[0]["http_status"] == 403


def test_domain_event_suppresses_generic_duplicate():
    assert _run(lambda client: client.post("/vault/credentials")) == []
    assert _run(lambda client: client.delete("/vault/credentials/5")) == []
    assert _run(lambda client: client.patch("/projects/3")) == []


def test_reads_and_anonymous_requests_are_not_audited():
    assert _run(lambda client: (client.get("/robots/1"), client.post("/public/ping"))) == []


def test_message_names_affected_items_including_execution_from_query():
    records = _run(lambda client: client.post(
        "/agents/device-01/execution/stop?execution_id=57&token=segredo-da-query"
    ))

    assert len(records) == 1
    record = records[0]
    assert record["message"] == "Solicitação aceita: Parar execução do Device (Device device-01, execução #57)"
    assert record["resource_type"] == "execution"
    assert str(record["resource_id"]) == "57"
    assert "segredo-da-query" not in json.dumps(record, ensure_ascii=False)
