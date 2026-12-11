"""Falha do banco ao finalizar uma reserva que não chegou a iniciar.

Antes, o bloco de erro referenciava variáveis inexistentes e trocava a
falha real do banco por NameError, sem registrar o motivo.
"""

import logging
from unittest.mock import MagicMock, patch

import pytest
from sqlalchemy.exc import OperationalError

import executions.reservation as reservation


def _sessao_que_falha() -> MagicMock:
    sessao = MagicMock()
    sessao.query.side_effect = OperationalError("UPDATE executions", {}, Exception("conexão perdida"))
    return sessao


def test_db_failure_keeps_original_error_and_logs_execution(caplog):
    sessao = _sessao_que_falha()

    with patch.object(reservation, "SessionLocal", return_value=sessao):
        with caplog.at_level(logging.ERROR, logger="control_room"):
            with pytest.raises(OperationalError):
                reservation._finalizar_reserva_execucao(
                    execution_id=73,
                    message="Deploy recusado pelo Device",
                )

    sessao.rollback.assert_called_once()
    sessao.close.assert_called_once()

    registros = [r for r in caplog.records if getattr(r, "event", None) == "execution.reservation.finalize.failed"]
    assert len(registros) == 1
    registro = registros[0]
    assert registro.execution_id == 73
    assert registro.resource_type == "execution"
    assert registro.resource_id == 73
    assert registro.error_type == "OperationalError"
    assert registro.status == "failed"
    assert not any(getattr(r, "event", None) == "execution.queue.creation.failed" for r in caplog.records)
