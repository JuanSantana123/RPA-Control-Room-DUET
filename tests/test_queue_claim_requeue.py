"""Devolução à fila de uma Execution reivindicada que não chegou ao Device.

Usa SQLite em memória só com a tabela executions para validar o
UPDATE condicional real: apenas running sem PID do mesmo Agent volta
para queued, preservando queued_at e priority.
"""

from datetime import datetime

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import executions.reservation as reservation
from models import Execution


QUEUED_AT = datetime(2026, 12, 11, 8, 30, 0)


@pytest.fixture
def sessao(monkeypatch):
    engine = create_engine("sqlite://")
    Execution.__table__.create(engine)
    fabrica = sessionmaker(bind=engine)
    monkeypatch.setattr(reservation, "SessionLocal", fabrica)
    return fabrica


def _criar(fabrica, **campos):
    valores = {
        "id": 55,
        "source_type": "robot",
        "robot_name": "Robo Faturas",
        "robot_filename": "robo_faturas.zip",
        "agent_id": "AGENT-1",
        "status": "running",
        "priority": "high",
        "queued_at": QUEUED_AT,
        "started_at": datetime(2026, 12, 11, 9, 0, 0),
        "pid": None,
    }
    valores.update(campos)
    with fabrica() as db:
        db.add(Execution(**valores))
        db.commit()


def _ler(fabrica):
    with fabrica() as db:
        return db.get(Execution, 55)


def test_claimed_execution_returns_to_queue_keeping_position(sessao):
    _criar(sessao)

    assert reservation._devolver_execucao_para_fila(execution_id=55, agent_id="AGENT-1") is True

    execucao = _ler(sessao)
    assert execucao.status == "queued"
    assert execucao.started_at is None
    assert execucao.queued_at == QUEUED_AT
    assert execucao.priority == "high"


@pytest.mark.parametrize(
    "campos",
    [
        {"pid": 4321},
        {"status": "error"},
        {"status": "completed"},
        {"agent_id": "AGENT-2"},
    ],
)
def test_execution_that_moved_on_is_not_requeued(sessao, campos):
    _criar(sessao, **campos)
    antes = _ler(sessao)

    assert reservation._devolver_execucao_para_fila(execution_id=55, agent_id="AGENT-1") is False

    depois = _ler(sessao)
    assert depois.status == antes.status
    assert depois.started_at == antes.started_at
