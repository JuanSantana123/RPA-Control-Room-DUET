"""Contrato da Visão geral (`GET /dashboard/overview`).

Bloco nulo significa "esta pessoa não pode ver", nunca "zero".
Datas seguem o padrão do Control Room: horário local, sem fuso.
"""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict

DashboardPeriod = Literal["today", "24h", "7d", "30d"]

DashboardAlertKind = Literal[
    "device_offline_with_work",
    "device_offline",
    "device_stale",
    "queue_delayed",
    "executions_failed",
    "executions_unknown",
    "schedule_overdue",
    "schedule_missed",
]


class _Contract(BaseModel):
    model_config = ConfigDict(extra="forbid")


class DashboardDeviceStates(_Contract):
    """Estados mutuamente exclusivos: a soma é o total de Devices."""

    available: int
    busy: int
    maintenance: int
    offline: int
    stale: int
    ai_only: int


class DashboardDevices(_Contract):
    total: int
    states: DashboardDeviceStates


class DashboardOutcomes(_Contract):
    success: int
    error: int
    # Canceladas na fila e paradas por alguém durante a execução.
    cancelled: int
    # Encerradas sem confirmação do resultado.
    unknown: int


class DashboardBucket(DashboardOutcomes):
    start: datetime


class DashboardHistory(_Contract):
    period: DashboardPeriod
    unit: Literal["hour", "day"]
    start: datetime
    totals: DashboardOutcomes
    previous_errors: int
    buckets: list[DashboardBucket]


class DashboardUpcomingSchedule(_Contract):
    id: int
    robot_name: str
    # Nulo: o Control Room escolhe o Device na hora.
    agent_name: str | None
    next_run_at: datetime


class DashboardSchedules(_Contract):
    total_active: int
    upcoming: list[DashboardUpcomingSchedule]


class DashboardAlert(_Contract):
    kind: DashboardAlertKind
    severity: Literal["critical", "warning"]
    count: int
    names: list[str]
    occurred_at: datetime | None


class DashboardOverviewResponse(_Contract):
    status: Literal["success"]
    generated_at: datetime
    devices: DashboardDevices
    robots_total: int
    history: DashboardHistory | None
    schedules: DashboardSchedules | None
    alerts: list[DashboardAlert] | None
