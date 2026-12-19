"""Início e fim de execução usam o mesmo relógio da fila e da Visão geral.

A fila (queued_at), a agenda e a Visão geral já usavam o fuso configurado. Se o
Windows do servidor estiver em outro fuso, gravar início e fim pelo relógio da
máquina deixaria a execução começar antes de entrar na fila.
"""

import ast
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import MagicMock, patch
from zoneinfo import ZoneInfo

import pytest

from core.timezone import bound_reported_end
from executions.cancellation import cancelar_execucao_na_fila
from models import Execution

ROOT = Path(__file__).resolve().parents[1]
# Bem longe de qualquer fuso em que esta suíte possa rodar.
TIMEZONE_ENV = "SAVANNAZ_TIMEZONE"
FAR_ZONE = "Pacific/Kiritimati"
NOW = datetime(2026, 3, 18, 14, 0)


def test_fim_gravado_segue_o_fuso_configurado_e_nao_o_da_maquina():
    db = MagicMock()
    db.query.return_value.filter.return_value.update.return_value = 1
    with patch.dict("os.environ", {TIMEZONE_ENV: FAR_ZONE}):
        cancelar_execucao_na_fila(db, execution_id=1, error_message="x")
    values = db.query.return_value.filter.return_value.update.call_args.args[0]
    expected = datetime.now(ZoneInfo(FAR_ZONE)).replace(tzinfo=None)
    assert abs(values[Execution.finished_at] - expected) < timedelta(seconds=30)


@pytest.mark.parametrize("path", sorted((ROOT / "executions").glob("*.py")), ids=lambda p: p.name)
def test_execucoes_nao_leem_o_relogio_da_maquina(path):
    calls = [
        node.lineno for node in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
        and node.func.attr in {"now", "utcnow", "today"}
    ]
    assert calls == [], f"{path.name}: use core.timezone.local_now_naive"


@pytest.mark.parametrize(
    ("reported", "expected"),
    [
        ("2026-03-18T13:30:00", datetime(2026, 3, 18, 13, 30)),
        # Relógio do dispositivo adiantado: sumiria do histórico até a hora chegar.
        ("2026-03-18T17:30:00", NOW),
        # Relógio atrasado: a duração ficaria negativa.
        ("2026-03-18T10:30:00", NOW),
        ("2026-03-18T16:30:00+00:00", datetime(2026, 3, 18, 13, 30)),
    ],
)
def test_fim_informado_pelo_dispositivo_so_vale_dentro_da_execucao(reported, expected):
    started_at = datetime(2026, 3, 18, 13, 0)
    with patch.dict("os.environ", {TIMEZONE_ENV: "America/Sao_Paulo"}):
        assert bound_reported_end(datetime.fromisoformat(reported), started_at, NOW) == expected
