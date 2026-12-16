"""Variáveis globais: entrega dos valores ao Cheetah durante uma execução.

Sem banco: contrato da rota /vault/agent/variables (autenticação do
Device, corpo estrito, resposta e repasse dos erros controlados).
Em PostgreSQL descartável: a conferência do serviço para Robot e
Development (mesma regra nos dois) e o log técnico só com nomes.
"""

import logging
import os
from datetime import datetime
from types import SimpleNamespace

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from api import variables as variables_api
from schemas import variables as variable_schemas
from vault.agent_auth import validar_agent_token

RUN_DATABASE_TESTS = os.getenv("SAVANNAZ_RUN_DATABASE_TESTS") == "true"
AGENT = SimpleNamespace(agent_id="device-01")


def _client(service):
    app = FastAPI()
    app.include_router(variables_api.variables_agent_router)
    app.dependency_overrides[validar_agent_token] = lambda: AGENT
    app.dependency_overrides[variables_api.get_db] = lambda: None
    original = variables_api.resolve_variables_for_execution
    variables_api.resolve_variables_for_execution = service
    return TestClient(app), original


@pytest.fixture
def client_with():
    restore = []

    def make(service):
        client, original = _client(service)
        restore.append(original)
        return client

    yield make
    for original in restore:
        variables_api.resolve_variables_for_execution = original


# ------------------------------------------------------------
# Rota (sem banco)
# ------------------------------------------------------------


def test_route_requires_the_agent_token():
    rota = next(
        route
        for route in variables_api.variables_agent_router.routes
        if route.path == "/vault/agent/variables"
    )
    assert rota.methods == {"POST"}
    assert rota.response_model is variable_schemas.AgentVariablesResponse
    dependencias = [dep.call for dep in rota.dependant.dependencies]
    assert validar_agent_token in dependencias


def test_route_returns_only_what_the_service_resolved(client_with):
    chamadas = []

    def service(db, agent, execution_id, names):
        chamadas.append((agent.agent_id, execution_id, names))
        return {"financeiro_email": "financeiro@empresa.com"}

    response = client_with(service).post(
        "/vault/agent/variables",
        json={"execution_id": 91, "names": ["financeiro_email"]},
    )

    assert response.status_code == 200
    assert response.json() == {
        "status": "success",
        "variables": {"financeiro_email": "financeiro@empresa.com"},
    }
    assert chamadas == [("device-01", 91, ["financeiro_email"])]


@pytest.mark.parametrize("body", [{"execution_id": 91}, {"execution_id": 91, "names": None}])
def test_route_without_names_asks_for_everything_the_execution_uses(client_with, body):
    chamadas = []

    def service(db, agent, execution_id, names):
        chamadas.append((execution_id, names))
        return {}

    response = client_with(service).post("/vault/agent/variables", json=body)

    assert response.status_code == 200
    assert response.json() == {"status": "success", "variables": {}}
    assert chamadas == [(91, None)]


@pytest.mark.parametrize(
    "body",
    [
        {"execution_id": 91, "names": []},
        {"execution_id": "91", "names": ["a"]},
        {"execution_id": 91, "names": ["a"], "extra": 1},
        {"execution_id": 91, "names": [1]},
        {"execution_id": 91, "names": ["a"] * 201},
        {"execution_id": 91, "names": ["x" * 65]},
        {"execution_id": 91, "names": ["a\nb"]},
        {"execution_id": 91, "names": ["1abc"]},
    ],
)
def test_route_rejects_malformed_requests(client_with, body):
    def service(*args):  # pragma: no cover - nunca deve ser chamado
        raise AssertionError("serviço não deveria ser chamado")

    response = client_with(service).post("/vault/agent/variables", json=body)
    assert response.status_code == 422


def test_route_passes_controlled_errors_through(client_with):
    def service(*args):
        raise HTTPException(409, "Variáveis não encontradas: a, b")

    response = client_with(service).post(
        "/vault/agent/variables",
        json={"execution_id": 91, "names": ["a", "b"]},
    )
    assert response.status_code == 409
    assert response.json() == {"detail": "Variáveis não encontradas: a, b"}


# ------------------------------------------------------------
# Banco descartável
# ------------------------------------------------------------

database = pytest.mark.skipif(
    not RUN_DATABASE_TESTS,
    reason="Defina SAVANNAZ_RUN_DATABASE_TESTS=true somente em um PostgreSQL descartável.",
)


@pytest.fixture
def db():
    if "savannaz_test" not in os.environ["DATABASE_URL"]:
        pytest.fail("Os testes de banco exigem um banco descartável chamado savannaz_test.")
    from sqlalchemy import text

    import models  # noqa: F401
    from database import SessionLocal, criar_banco, engine

    def reset():
        with engine.begin() as connection:
            connection.execute(text("DROP SCHEMA public CASCADE"))
            connection.execute(text("CREATE SCHEMA public"))

    reset()
    criar_banco()
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()
        reset()


def _cenario(db, *, robot_declared=("Financeiro_Email",), dev_declared=None, status="running"):
    """Cria Device, usuário, variáveis, um Robot publicado e duas execuções."""

    from models import Agent, Execution, Robot, RobotVersion, User
    from variables.service import create_variable

    db.add(Agent(agent_id="device-01", agent_token_hash="h1", agent_token_encrypted="e1", rpa_directory="C:/rpa", name="VM", host="10.0.0.9", port=8765,
                 status="online", accepting_work=True, is_active=1,
                 last_heartbeat=datetime(2026, 1, 1)))
    db.add(Agent(agent_id="device-02", agent_token_hash="h2", agent_token_encrypted="e2", rpa_directory="C:/rpa", name="VM 2", host="10.0.0.10", port=8765,
                 status="online", accepting_work=True, is_active=1,
                 last_heartbeat=datetime(2026, 1, 1)))
    user = User(username="ana", password_hash="x", name="ana", is_active=1)
    db.add(user)
    db.commit()
    for name, value in (("financeiro_email", "financeiro@empresa.com"), ("erp_url", "https://erp")):
        create_variable(
            db,
            variable_schemas.GlobalVariableCreateRequest(name=name, value=value, comment=""),
            user_id=user.id,
        )
    robot = Robot(name="Conciliação", filename="c.zip", version=1, file_hash="h", file_path="p")
    db.add(robot)
    db.flush()
    db.add(RobotVersion(robot_id=robot.id, version=1, filename="c.zip", artifact_path="p",
                        file_hash="h", declared_variables=list(robot_declared)))
    robot_run = Execution(source_type="robot", robot_id=robot.id, robot_version=1,
                          robot_name="Conciliação", robot_filename="c.zip",
                          agent_id="device-01", user_id=user.id, status=status)
    dev_run = Execution(source_type="development", robot_name="Projeto",
                        robot_filename="projeto.zip", agent_id="device-01", user_id=user.id,
                        status=status, declared_variables=dev_declared)
    db.add_all([robot_run, dev_run])
    db.commit()
    return robot_run.id, dev_run.id


def _resolve(db, execution_id, names, agent_id="device-01"):
    from variables.service import resolve_variables_for_execution

    return resolve_variables_for_execution(
        db, SimpleNamespace(agent_id=agent_id), execution_id, names
    )


def _erro(db, execution_id, names, agent_id="device-01"):
    with pytest.raises(HTTPException) as error:
        _resolve(db, execution_id, names, agent_id)
    return error.value.status_code, error.value.detail


@database
def test_robot_run_receives_only_the_requested_declared_values(db):
    robot_run, _ = _cenario(db, robot_declared=("Financeiro_Email", "erp_url"))

    assert _resolve(db, robot_run, ["FINANCEIRO_EMAIL"]) == {
        "FINANCEIRO_EMAIL": "financeiro@empresa.com"
    }


@database
def test_without_names_robot_run_receives_every_recorded_variable(db):
    robot_run, _ = _cenario(db, robot_declared=("Financeiro_Email", "erp_url"))

    assert _resolve(db, robot_run, None) == {
        "Financeiro_Email": "financeiro@empresa.com",
        "erp_url": "https://erp",
    }


@database
def test_without_names_and_nothing_recorded_returns_empty(db):
    robot_run, dev_run = _cenario(db, robot_declared=(), dev_declared=None)

    assert _resolve(db, robot_run, None) == {}
    assert _resolve(db, dev_run, None) == {}


@database
def test_robot_that_reads_nothing_is_never_blocked_by_status(db):
    # O Cheetah pergunta em toda execução; um Robot sem variáveis
    # não pode falhar por causa do status da execução.
    robot_run, dev_run = _cenario(db, robot_declared=(), dev_declared=None, status="queued")

    assert _resolve(db, robot_run, None) == {}
    assert _resolve(db, dev_run, None) == {}
    assert _erro(db, robot_run, None, agent_id="device-02")[0] == 403


@database
def test_without_names_still_checks_device_and_status(db):
    robot_run, _ = _cenario(db, status="success")
    assert _erro(db, robot_run, None) == (409, "A execução não está em andamento.")
    assert _erro(db, robot_run, None, agent_id="device-02")[0] == 403


@database
def test_unknown_execution_is_404(db):
    _cenario(db)
    assert _erro(db, 999999, ["financeiro_email"]) == (404, "Execução não encontrada.")


@database
def test_execution_of_another_device_is_403(db):
    robot_run, _ = _cenario(db)
    assert _erro(db, robot_run, ["financeiro_email"], agent_id="device-02") == (
        403,
        "A execução não pertence a este Agent.",
    )


@database
@pytest.mark.parametrize("status", ["queued", "success", "error"])
def test_execution_not_running_is_409(db, status):
    robot_run, _ = _cenario(db, status=status)
    assert _erro(db, robot_run, ["financeiro_email"]) == (409, "A execução não está em andamento.")


@database
def test_robot_asking_for_an_undeclared_name_is_403(db):
    robot_run, _ = _cenario(db, robot_declared=("financeiro_email",))
    assert _erro(db, robot_run, ["financeiro_email", "erp_url"]) == (
        403,
        "O Robot pediu variáveis que não declarou.",
    )


@database
def test_development_follows_the_same_declaration_rule(db):
    _, dev_run = _cenario(db, dev_declared=["erp_url"])

    assert _resolve(db, dev_run, ["erp_url"]) == {"erp_url": "https://erp"}
    assert _erro(db, dev_run, ["financeiro_email"]) == (
        403,
        "O Robot pediu variáveis que não declarou.",
    )


@database
def test_development_without_declaration_gets_nothing(db):
    _, dev_run = _cenario(db, dev_declared=None)
    assert _erro(db, dev_run, ["erp_url"])[0] == 403


@database
def test_declared_but_deleted_names_are_listed_as_409(db):
    from models import GlobalVariable

    robot_run, _ = _cenario(db, robot_declared=("financeiro_email", "erp_url", "token_api"))
    db.query(GlobalVariable).filter(GlobalVariable.name_normalized == "erp_url").delete()
    db.commit()

    assert _erro(db, robot_run, ["financeiro_email", "erp_url", "token_api"]) == (
        409,
        "Variáveis não encontradas: erp_url, token_api",
    )


@database
def test_logs_carry_names_never_values(db, caplog):
    robot_run, _ = _cenario(db, robot_declared=("financeiro_email", "erp_url"))

    with caplog.at_level(logging.DEBUG):
        _resolve(db, robot_run, ["financeiro_email", "erp_url"])
        _erro(db, robot_run, ["financeiro_email", "nao_declarada"])

    texto = "\n".join(record.getMessage() for record in caplog.records)
    assert "financeiro_email" in texto
    assert "financeiro@empresa.com" not in texto
    assert "https://erp" not in texto
