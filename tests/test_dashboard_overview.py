"""Visão geral: uma leitura só, agregada no servidor.

Sem banco: contrato, permissão, janelas de período e classificação dos
Devices. Em PostgreSQL descartável: contagens, série, agenda e alertas.
"""

import os
from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from api import dashboard as dashboard_api
from dashboard import overview
from dashboard.overview import device_state, period_window
from schemas import dashboard as schemas

RUN_DATABASE_TESTS = os.getenv("SAVANNAZ_RUN_DATABASE_TESTS") == "true"
NOW = datetime(2026, 3, 18, 14, 35, 20)
ALL = frozenset({"Executions:view", "History:view", "Schedules:view", "Agents:view"})


def _device(**changes):
    base = {
        "status": "online",
        "last_heartbeat": NOW - timedelta(seconds=5),
        "accepting_work": True,
        "workload_role": "rpa",
    }
    return SimpleNamespace(**{**base, **changes})


def test_rota_exige_dashboard_view_e_tem_contrato():
    route = next(r for r in dashboard_api.router.routes if r.path == "/dashboard/overview")
    assert route.response_model is schemas.DashboardOverviewResponse
    calls = [
        d.call for d in route.dependant.dependencies
        if getattr(d.call, "__name__", "") == "verificar_permissao"
    ]
    with patch("auth.permissions.usuario_tem_permissao", return_value=True) as check:
        calls[0](SimpleNamespace(id=1), object())
    assert (check.call_args.kwargs["resource"], check.call_args.kwargs["action"]) == ("Dashboard", "view")


@pytest.mark.parametrize(
    ("period", "start", "previous_start", "previous_end", "unit", "buckets"),
    [
        ("today", datetime(2026, 3, 18), datetime(2026, 3, 17), NOW - timedelta(days=1), "hour", 15),
        ("24h", NOW - timedelta(days=1), NOW - timedelta(days=2), NOW - timedelta(days=1), "hour", 25),
        ("7d", datetime(2026, 3, 12), datetime(2026, 3, 5), NOW - timedelta(days=7), "day", 7),
        ("30d", datetime(2026, 2, 17), datetime(2026, 1, 18), NOW - timedelta(days=30), "day", 30),
    ],
)
def test_janela_compara_periodos_de_mesma_duracao(period, start, previous_start, previous_end, unit, buckets):
    window = period_window(period, NOW)
    assert (window.start, window.end) == (start, NOW)
    assert (window.previous_start, window.previous_end) == (previous_start, previous_end)
    assert window.end - window.start == window.previous_end - window.previous_start
    assert window.unit == unit
    assert len(window.buckets()) == buckets


@pytest.mark.parametrize(
    ("changes", "running", "expected"),
    [
        ({}, False, "available"),
        ({}, True, "busy"),
        ({"accepting_work": False}, False, "maintenance"),
        # Manutenção preserva o robô em andamento, mas não recebe novos.
        ({"accepting_work": False}, True, "maintenance"),
        ({"accepting_work": False, "status": "offline"}, False, "maintenance"),
        ({"status": "offline"}, False, "offline"),
        ({"last_heartbeat": None}, False, "offline"),
        ({"last_heartbeat": NOW - timedelta(minutes=10)}, False, "stale"),
        # Sem sinal vence ocupado: não dá para afirmar que ainda executa.
        ({"last_heartbeat": NOW - timedelta(minutes=10)}, True, "stale"),
        ({"workload_role": "ai"}, False, "ai_only"),
        ({"workload_role": "rpa_ai"}, False, "available"),
    ],
)
def test_cada_device_tem_um_unico_estado(changes, running, expected):
    assert device_state(_device(**changes), running=running, now=NOW) == expected


def test_falha_do_banco_vira_erro_http_sem_texto_interno():
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from auth.dependencies import get_usuario_atual

    app = FastAPI()
    app.include_router(dashboard_api.router)
    app.dependency_overrides[get_usuario_atual] = lambda: SimpleNamespace(id=1)
    with (
        patch("auth.permissions.usuario_tem_permissao", return_value=True),
        patch.object(dashboard_api, "load_overview", side_effect=RuntimeError("segredo interno")),
    ):
        response = TestClient(app, raise_server_exceptions=False).get("/dashboard/overview")
    assert response.status_code == 503
    assert "segredo" not in response.text


def test_stats_antigo_nao_devolve_excecao_crua():
    from dashboard import service

    with patch.object(service, "SessionLocal") as factory:
        factory.return_value.query.side_effect = RuntimeError("segredo interno")
        result = service.consultar_dashboard_stats_service()
    assert result["status"] == "error"
    assert "segredo" not in str(result)


def test_periodo_desconhecido_e_recusado():
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from auth.dependencies import get_usuario_atual

    app = FastAPI()
    app.include_router(dashboard_api.router)
    app.dependency_overrides[get_usuario_atual] = lambda: SimpleNamespace(id=1)
    with patch("auth.permissions.usuario_tem_permissao", return_value=True):
        assert TestClient(app).get("/dashboard/overview?period=ano").status_code == 422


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


def _agent(db, agent_id, **changes):
    from models import Agent

    values = {
        "agent_id": agent_id, "agent_token_hash": f"hash-falso-{agent_id}", "agent_token_encrypted": "falso",
        "name": agent_id.upper(), "host": "h", "port": 8000,
        "rpa_directory": "C:\\x", "status": "online", "is_active": 1, "accepting_work": True,
        "workload_role": "rpa", "environment": "production",
        "last_heartbeat": NOW - timedelta(seconds=5),
    }
    agent = Agent(**{**values, **changes})
    db.add(agent)
    db.commit()
    return agent


def _robot(db, name="Conciliação"):
    from models import Robot

    robot = Robot(name=name, filename=f"{name}.zip", version=1, file_path="x", file_hash="0" * 64)
    db.add(robot)
    db.commit()
    return robot


def _execution(db, agent_id, status, finished=None, robot_name="Conciliação", **changes):
    from models import Execution

    execution = Execution(
        source_type="robot", robot_name=robot_name, robot_filename="x.zip", agent_id=agent_id,
        status=status, finished_at=finished, **changes,
    )
    db.add(execution)
    db.commit()
    return execution


def _schedule(db, robot, **changes):
    from models import Schedule, User

    user = db.query(User).filter_by(username="ana").first()
    if user is None:
        user = User(username="ana", password_hash="x", name="Ana", is_active=1)
        db.add(user)
        db.commit()
    values = {
        "robot_id": robot.id, "user_id": user.id, "tipo": "daily", "data_inicio": NOW, "horario": "08:00",
        "ativo": 1, "misfire_policy": "run_once", "misfire_grace_seconds": 300,
    }
    schedule = Schedule(**{**values, **changes})
    db.add(schedule)
    db.commit()
    return schedule


def _load(db, period="today", permissions=ALL):
    result = overview.load_overview(db, period=period, permissions=permissions, now=NOW)
    return schemas.DashboardOverviewResponse.model_validate(result)


@database
def test_devices_somam_o_total_e_ignoram_excluidos(db):
    _agent(db, "livre")
    _agent(db, "ocupado")
    _agent(db, "manut", accepting_work=False, maintenance_reason="Troca de disco")
    _agent(db, "fora", status="offline")
    _agent(db, "ia", workload_role="ai")
    _agent(db, "excluido", is_active=0)
    _execution(db, "ocupado", "running", started_at=NOW)
    _robot(db)
    result = _load(db)
    assert result.devices.total == 5
    assert result.devices.states.model_dump() == {
        "available": 1, "busy": 1, "maintenance": 1, "offline": 1, "stale": 0, "ai_only": 1,
    }
    assert sum(result.devices.states.model_dump().values()) == result.devices.total
    assert result.robots_total == 1


@database
def test_serie_separa_resultados_e_compara_com_o_periodo_anterior(db):
    _agent(db, "a")
    _execution(db, "a", "success", NOW.replace(hour=9))
    _execution(db, "a", "success", NOW.replace(hour=9, minute=1))
    _execution(db, "a", "error", NOW.replace(hour=10))
    _execution(db, "a", "stopped", NOW.replace(hour=10))
    _execution(db, "a", "cancelled", NOW.replace(hour=10))
    _execution(db, "a", "unknown", NOW.replace(hour=11))
    _execution(db, "a", "error", NOW - timedelta(days=1, hours=1))
    _execution(db, "a", "error", NOW - timedelta(days=1) + timedelta(minutes=5))
    _execution(db, "a", "running", None, started_at=NOW)
    history = _load(db).history
    assert history.totals.model_dump() == {"success": 2, "error": 1, "cancelled": 2, "unknown": 1}
    # A falha de ontem depois deste horário não entra na comparação.
    assert history.previous_errors == 1
    assert len(history.buckets) == 15
    assert history.buckets[9].success == 2
    assert history.buckets[10].model_dump(exclude={"start"}) == {"success": 0, "error": 1, "cancelled": 2, "unknown": 0}
    assert history.buckets[9].start == NOW.replace(hour=9, minute=0, second=0)


@database
def test_agenda_traz_os_cinco_proximos_ativos_em_ordem(db):
    robot = _robot(db)
    _agent(db, "a")
    for hours in (7, 3, 1, 2, 6, 5):
        _schedule(db, robot, proxima_execucao=NOW + timedelta(hours=hours), agent_id="a" if hours == 1 else None)
    _schedule(db, robot, proxima_execucao=NOW + timedelta(minutes=5), ativo=0)
    schedules = _load(db).schedules
    assert schedules.total_active == 6
    assert [item.next_run_at for item in schedules.upcoming] == [NOW + timedelta(hours=h) for h in (1, 2, 3, 5, 6)]
    assert schedules.upcoming[0].agent_name == "A"
    assert schedules.upcoming[1].agent_name is None
    assert schedules.upcoming[0].robot_name == "Conciliação"


@database
def test_alertas_vem_de_fatos_e_nao_se_repetem(db):
    robot = _robot(db)
    _agent(db, "manut", accepting_work=False, maintenance_reason="Troca de disco", status="offline")
    _agent(db, "fora", status="offline")
    _agent(db, "novo", status="offline", last_heartbeat=None)
    _agent(db, "parado", status="offline")
    _agent(db, "mudo", last_heartbeat=NOW - timedelta(minutes=10))
    _execution(db, "parado", "queued", queued_at=NOW - timedelta(hours=1))
    _execution(db, "fora", "error", NOW - timedelta(hours=2))
    _execution(db, "fora", "error", NOW - timedelta(hours=1))
    _execution(db, "fora", "error", NOW - timedelta(days=3), robot_name="Antigo")
    _execution(db, "fora", "unknown", NOW - timedelta(hours=1))
    _schedule(db, robot, proxima_execucao=NOW - timedelta(hours=1))
    _schedule(db, robot, proxima_execucao=NOW + timedelta(days=1), ultima_ocorrencia_perdida=NOW - timedelta(hours=3))
    alerts = {item.kind: item for item in _load(db).alerts}
    assert set(alerts) == {
        "device_offline_with_work", "device_offline", "device_stale", "queue_delayed",
        "executions_failed", "executions_unknown", "schedule_overdue", "schedule_missed",
    }
    assert alerts["device_offline_with_work"].severity == "critical"
    assert alerts["device_offline_with_work"].names == ["PARADO"]
    # Nunca conectado é instalação pendente, não queda.
    assert alerts["device_offline"].names == ["FORA"]
    assert alerts["device_offline"].severity == "warning"
    assert alerts["executions_failed"].count == 2
    assert alerts["executions_failed"].names == ["Conciliação"]
    assert alerts["executions_failed"].occurred_at == NOW - timedelta(hours=1)
    assert _load(db).alerts[0].severity == "critical"


@database
def test_sem_permissao_o_bloco_vem_nulo_e_nao_zerado(db):
    robot = _robot(db)
    _agent(db, "fora", status="offline")
    _execution(db, "fora", "error", NOW)
    _execution(db, "fora", "queued", queued_at=NOW - timedelta(hours=1))
    _schedule(db, robot, proxima_execucao=NOW - timedelta(hours=1))
    result = _load(db, permissions=frozenset())
    assert result.history is None
    assert result.schedules is None
    assert result.alerts is None
    # Contagens já eram visíveis para quem só tem Dashboard:view.
    assert result.devices.total == 1
    only_agents = _load(db, permissions=frozenset({"Agents:view"}))
    assert [item.kind for item in only_agents.alerts] == ["device_offline"]


@database
def test_operacao_vazia(db):
    result = _load(db, "7d")
    assert result.devices.total == 0
    assert result.history.totals.success == 0
    assert result.schedules.upcoming == []
    assert result.alerts == []


@database
def test_execucoes_em_andamento_ocupam_o_mesmo_numero_de_devices(db):
    for agent_id in ("a", "b", "c"):
        _agent(db, agent_id)
    _execution(db, "a", "running")
    _execution(db, "b", "running")
    states = _load(db).devices.states
    assert (states.busy, states.available) == (2, 1)


@database
def test_execucao_em_device_sem_sinal_conta_no_estado_do_device(db):
    """Diferença legítima: há execução, mas o estado que aparece é o pior."""
    _agent(db, "a", last_heartbeat=NOW - timedelta(hours=1))
    _execution(db, "a", "running")
    states = _load(db).devices.states
    assert states.busy == 0
    assert states.stale + states.offline == 1


@database
def test_fila_presa_a_um_device_nao_usa_os_livres(db):
    """Cada execução já nasce com o Device escolhido; outro livre não a recebe."""
    _agent(db, "a")
    _agent(db, "b")
    _execution(db, "a", "running")
    _execution(db, "a", "queued", queued_at=NOW - timedelta(minutes=1))
    states = _load(db).devices.states
    assert (states.busy, states.available) == (1, 1)


@database
def test_falhas_do_alerta_sao_as_do_indicador_de_24h(db):
    _agent(db, "a")
    for hours in (1, 2, 20, 30):
        _execution(db, "a", "error", finished=NOW - timedelta(hours=hours))
    day, today = _load(db, "24h"), _load(db, "today")
    alert = next(item for item in day.alerts if item.kind == "executions_failed")
    assert alert.count == day.history.totals.error == 3
    # "Hoje" começa à meia-noite; o alerta continua olhando as últimas 24 horas.
    assert today.history.totals.error == 2
    assert next(item for item in today.alerts if item.kind == "executions_failed").count == 3


@database
def test_resultado_enviado_com_relogio_adiantado_continua_no_historico(db):
    """O fim vinha do relógio do Device: adiantado, a execução sumia do período."""
    from agent_executions import service
    from core.timezone import local_now_naive
    from models import Execution
    from schemas.agent_executions import ExecutionResultRequest

    agent = _agent(db, "a")
    start = local_now_naive() - timedelta(minutes=10)
    execution = _execution(db, "a", "running", started_at=start)
    ahead = (local_now_naive() + timedelta(hours=3)).isoformat()
    request = ExecutionResultRequest(
        execution_id=execution.id, agent_id="a", status="error", message="x",
        started_at=start.isoformat(), finished_at=ahead,
    )
    with patch.object(service, "agendar_verificacao_bloqueio_idle"):
        service.receber_resultado_execucao_service(execution.id, request, agent)
    db.expire_all()
    finished = db.get(Execution, execution.id).finished_at
    assert start <= finished <= local_now_naive()
