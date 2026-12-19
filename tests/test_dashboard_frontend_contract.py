"""Os campos que a Visão geral lê no navegador são os que o servidor envia."""

import re
from pathlib import Path
from typing import get_args

import pytest

from schemas import dashboard as schemas

TYPES = (
    Path(__file__).resolve().parents[1] / "frontend" / "src" / "types" / "dashboard.ts"
).read_text(encoding="utf-8")


def _interface(name):
    """Campos de primeiro nível de uma interface, sem os herdados."""
    body = re.search(rf"export interface {name}\b[^{{]*\{{\n(.*?)\n\}}", TYPES, re.S)
    assert body, f"interface {name} não encontrada"
    return dict(re.findall(r"^  (\w+): (.+);$", body.group(1), re.M))


def _inline(declaration):
    return set(re.findall(r"(\w+):", declaration.split("{", 1)[1].rsplit("}", 1)[0]))


def _union(name):
    body = re.search(rf"export type {name} =(.*?);", TYPES, re.S)
    return set(re.findall(r'"([^"]+)"', body.group(1)))


@pytest.mark.parametrize(
    ("interface", "model"),
    [
        ("DashboardDeviceStates", schemas.DashboardDeviceStates),
        ("DashboardOutcomes", schemas.DashboardOutcomes),
        ("DashboardHistory", schemas.DashboardHistory),
        ("DashboardUpcomingSchedule", schemas.DashboardUpcomingSchedule),
        ("DashboardAlert", schemas.DashboardAlert),
        ("DashboardOverview", schemas.DashboardOverviewResponse),
    ],
)
def test_tela_e_servidor_usam_os_mesmos_campos(interface, model):
    fields = _interface(interface)
    assert set(fields) == set(model.model_fields)
    for name, field in model.model_fields.items():
        accepts_null = type(None) in get_args(field.annotation)
        assert fields[name].endswith("| null") == accepts_null, name


def test_blocos_declarados_dentro_da_resposta():
    overview = _interface("DashboardOverview")
    assert _inline(overview["devices"]) == set(schemas.DashboardDevices.model_fields)
    schedules = {"total_active", "upcoming"}
    assert _inline(overview["schedules"]) == schedules == set(schemas.DashboardSchedules.model_fields)
    bucket = set(_interface("DashboardBucket")) | set(_interface("DashboardOutcomes"))
    assert bucket == set(schemas.DashboardBucket.model_fields)


def test_periodos_e_tipos_de_alerta_sao_os_mesmos():
    assert _union("DashboardPeriod") == set(get_args(schemas.DashboardPeriod))
    assert _union("DashboardAlertKind") == set(get_args(schemas.DashboardAlertKind))
