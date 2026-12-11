"""Auditoria da leitura de credenciais do Vault por execuções."""

import json
import logging
from types import SimpleNamespace

from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

import api.vault_credentials as vault_api
from core.http_middleware import RequestContextMiddleware
from core.logging_config import JsonFormatter
from vault.agent_auth import validar_agent_token


class _Capture(logging.Handler):
    def __init__(self):
        super().__init__()
        self.records = []
        self.json = JsonFormatter()

    def emit(self, record):
        self.records.append(json.loads(self.json.format(record)))


def _client():
    app = FastAPI()
    app.add_middleware(RequestContextMiddleware)
    app.include_router(vault_api.agent_router)
    app.dependency_overrides[validar_agent_token] = lambda: SimpleNamespace(agent_id="device-01")
    return TestClient(app)


def _run(monkeypatch, service):
    monkeypatch.setattr(vault_api, "resolver_credencial_agent_service", service)
    capture = _Capture()
    logger = logging.getLogger("control_room")
    logger.addHandler(capture)
    try:
        response = _client().get("/vault/agent/credentials/financeiro/erp?execution_id=91")
    finally:
        logger.removeHandler(capture)
    vault_records = [r for r in capture.records if r.get("component") == "vault"]
    return response, vault_records, json.dumps(capture.records, ensure_ascii=False)


def test_leitura_registra_execucao_device_executor_e_apenas_nomes_dos_campos(monkeypatch):
    def service(**_kwargs):
        return {
            "status": "success",
            "execution_id": 91,
            "user": {"id": 7, "username": "operadora", "name": "Operadora"},
            "credential": {
                "name": "erp",
                "fields": {"usuario": "login-secreto-erp", "senha": "valor-secreto-erp"},
            },
        }

    response, records, texto = _run(monkeypatch, service)

    assert response.status_code == 200
    assert len(records) == 1
    record = records[0]
    assert record["event"] == "vault.credential.read_by_execution"
    assert record["category"] == "AUDIT"
    assert record["execution_id"] == 91
    assert record["agent_id"] == "device-01"
    assert record["actor_username"] == "operadora"
    assert record["resource_name"] == "financeiro/erp"
    assert record["status_after"] == "senha, usuario"
    assert "valor-secreto-erp" not in texto
    assert "login-secreto-erp" not in texto


def test_recusa_registra_motivo_e_preserva_o_status_http(monkeypatch):
    def service(**_kwargs):
        raise HTTPException(status_code=403, detail="Usuário da execução não possui permissão Vault:use.")

    response, records, _texto = _run(monkeypatch, service)

    assert response.status_code == 403
    assert len(records) == 1
    record = records[0]
    assert record["event"] == "vault.credential.read_denied"
    assert record["status"] == "denied"
    assert record["level"] == "WARNING"
    assert record["execution_id"] == 91
    assert record["agent_id"] == "device-01"
    assert "Vault:use" in record["message"]
