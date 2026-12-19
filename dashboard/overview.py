"""Leitura única da Visão geral.

Agrega no banco o que a tela mostra, para ela não baixar o histórico
inteiro nem fazer uma requisição por cartão. Só lê: não altera estado.

Regras:
- robô ocupa o Device inteiro (uma execução por vez, ver
  `executions/reservation.py`), então a capacidade é contada em Devices;
- cada Device tem um estado só, na ordem de `device_state`;
- o período vale para os resultados; Devices, agenda e alertas são do agora;
- alertas de falha olham sempre as últimas 24 horas.
"""

from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import func
from sqlalchemy.orm import Session

from agents.workload import aceita_robo
from core.agent_health import describe_agent_health
from core.queue_policy import get_queue_warning_seconds
from core.timezone import local_now_naive
from models import Agent, Execution, Robot, Schedule

OUTCOMES = ("success", "error", "cancelled", "unknown")
DEVICE_STATES = ("available", "busy", "maintenance", "offline", "stale", "ai_only")
UPCOMING_LIMIT = 5
ALERT_NAMES_LIMIT = 3
ALERT_WINDOW = timedelta(hours=24)

# Duração comparável e unidade de cada período.
_PERIODS = {
    "today": (1, "hour"),
    "24h": (1, "hour"),
    "7d": (7, "day"),
    "30d": (30, "day"),
}


@dataclass(frozen=True)
class PeriodWindow:
    start: datetime
    end: datetime
    previous_start: datetime
    previous_end: datetime
    unit: str

    def buckets(self) -> list[datetime]:
        step = timedelta(hours=1) if self.unit == "hour" else timedelta(days=1)
        current = _truncate(self.start, self.unit)
        result = []
        while current <= self.end:
            result.append(current)
            current += step
        return result


def _truncate(moment: datetime, unit: str) -> datetime:
    hour = moment.hour if unit == "hour" else 0
    return moment.replace(hour=hour, minute=0, second=0, microsecond=0)


def period_window(period: str, now: datetime) -> PeriodWindow:
    """Período atual e o anterior, com a mesma duração e o mesmo horário."""

    days, unit = _PERIODS[period]
    if period == "24h":
        start = now - timedelta(days=1)
    else:
        start = _truncate(now, "day") - timedelta(days=days - 1)
    shift = timedelta(days=days)
    return PeriodWindow(start, now, start - shift, now - shift, unit)


def device_state(device, *, running: bool, now: datetime) -> str:
    """Estado único do Device, do mais restritivo ao livre."""

    if device.accepting_work is not True:
        return "maintenance"
    health, _age = describe_agent_health(device.status, device.last_heartbeat, now=now)
    if health in ("offline", "never_seen"):
        return "offline"
    if health == "stale":
        return "stale"
    if not aceita_robo(device.workload_role):
        return "ai_only"
    return "busy" if running else "available"


def _outcome(status: str) -> str:
    if status in ("success", "error"):
        return status
    if status in ("cancelled", "stopped"):
        return "cancelled"
    # Resultado não confirmado nunca vira sucesso nem falha.
    return "unknown"


def _history(db: Session, period: str, now: datetime) -> dict:
    window = period_window(period, now)
    bucket = func.date_trunc(window.unit, Execution.finished_at)
    rows = (
        db.query(bucket, Execution.status, func.count(Execution.id))
        .filter(
            Execution.finished_at >= window.start,
            Execution.finished_at <= window.end,
            Execution.status.notin_(("queued", "running")),
        )
        .group_by(bucket, Execution.status)
        .all()
    )
    buckets = {start: dict.fromkeys(OUTCOMES, 0) for start in window.buckets()}
    totals = dict.fromkeys(OUTCOMES, 0)
    for start, status, count in rows:
        outcome = _outcome(status)
        buckets[start][outcome] += count
        totals[outcome] += count

    previous_errors = (
        db.query(func.count(Execution.id))
        .filter(
            Execution.status == "error",
            Execution.finished_at >= window.previous_start,
            Execution.finished_at <= window.previous_end,
        )
        .scalar()
    )
    return {
        "period": period,
        "unit": window.unit,
        "start": window.start,
        "totals": totals,
        "previous_errors": previous_errors,
        "buckets": [{"start": start, **values} for start, values in buckets.items()],
    }


def _schedules(db: Session, now: datetime) -> dict:
    active = db.query(Schedule).filter(Schedule.ativo == 1)
    upcoming = (
        db.query(Schedule.id, Schedule.proxima_execucao, Robot.name, Agent.name)
        .join(Robot, Robot.id == Schedule.robot_id)
        .outerjoin(Agent, Agent.agent_id == Schedule.agent_id)
        .filter(Schedule.ativo == 1, Schedule.proxima_execucao >= now)
        .order_by(Schedule.proxima_execucao, Schedule.id)
        .limit(UPCOMING_LIMIT)
        .all()
    )
    return {
        "total_active": active.count(),
        "upcoming": [
            {"id": id_, "next_run_at": next_run, "robot_name": robot, "agent_name": agent}
            for id_, next_run, robot, agent in upcoming
        ],
    }


def _alert(kind: str, severity: str, items: list[tuple[str, datetime | None]]) -> list[dict]:
    """Um alerta por situação, com os nomes mais recentes primeiro."""

    if not items:
        return []
    ordered = sorted(items, key=lambda item: item[1] or datetime.min, reverse=True)
    return [{
        "kind": kind,
        "severity": severity,
        "count": len(items),
        "names": list(dict.fromkeys(name for name, _when in ordered))[:ALERT_NAMES_LIMIT],
        "occurred_at": ordered[0][1],
    }]


def _device_alerts(devices, states: dict, active_agents: set[str]) -> list[dict]:
    groups: dict[str, list] = {"with_work": [], "offline": [], "stale": []}
    for device in devices:
        state = states[device.agent_id]
        # Nunca conectado é instalação pendente, não queda.
        if state not in ("offline", "stale") or device.last_heartbeat is None:
            continue
        item = (device.name, device.last_heartbeat)
        if state == "stale":
            groups["stale"].append(item)
        elif device.agent_id in active_agents:
            groups["with_work"].append(item)
        else:
            groups["offline"].append(item)
    return [
        *_alert("device_offline_with_work", "critical", groups["with_work"]),
        *_alert("device_offline", "warning", groups["offline"]),
        *_alert("device_stale", "warning", groups["stale"]),
    ]


def _queue_alerts(db: Session, now: datetime) -> list[dict]:
    limit = now - timedelta(seconds=get_queue_warning_seconds())
    rows = (
        db.query(Execution.robot_name, Execution.queued_at)
        .filter(Execution.status == "queued", Execution.queued_at < limit)
        .all()
    )
    return _alert("queue_delayed", "warning", [tuple(row) for row in rows])


def _result_alerts(db: Session, now: datetime) -> list[dict]:
    rows = (
        db.query(Execution.status, Execution.robot_name, Execution.finished_at)
        .filter(
            Execution.status.in_(("error", "unknown")),
            Execution.finished_at >= now - ALERT_WINDOW,
            Execution.finished_at <= now,
        )
        .all()
    )
    return [
        *_alert("executions_failed", "warning", [(name, when) for status, name, when in rows if status == "error"]),
        *_alert("executions_unknown", "warning", [(name, when) for status, name, when in rows if status == "unknown"]),
    ]


def _schedule_alerts(db: Session, now: datetime) -> list[dict]:
    rows = (
        db.query(
            Robot.name, Schedule.ativo, Schedule.proxima_execucao,
            Schedule.misfire_grace_seconds, Schedule.ultima_ocorrencia_perdida,
        )
        .join(Robot, Robot.id == Schedule.robot_id)
        .all()
    )
    overdue, missed = [], []
    for name, active, next_run, grace, missed_at in rows:
        tolerance = timedelta(seconds=max(int(grace or 300), 30))
        if active == 1 and next_run is not None and now - next_run > tolerance:
            overdue.append((name, next_run))
        # Execução única perdida fica inativa, e ainda precisa de atenção.
        if missed_at is not None and now - ALERT_WINDOW <= missed_at <= now:
            missed.append((name, missed_at))
    return [
        *_alert("schedule_overdue", "warning", overdue),
        *_alert("schedule_missed", "warning", missed),
    ]


def load_overview(
    db: Session,
    *,
    period: str,
    permissions: frozenset[str],
    now: datetime | None = None,
) -> dict:
    """Monta a Visão geral só com os blocos que a pessoa pode ver."""

    now = now or local_now_naive()
    devices = (
        db.query(
            Agent.agent_id, Agent.name, Agent.status, Agent.last_heartbeat,
            Agent.accepting_work, Agent.workload_role,
        )
        .filter(Agent.is_active == 1)
        .all()
    )
    active = db.query(Execution.agent_id, Execution.status).filter(
        Execution.status.in_(("queued", "running")),
    ).distinct().all()
    running_agents = {agent_id for agent_id, status in active if status == "running"}
    states = {
        device.agent_id: device_state(device, running=device.agent_id in running_agents, now=now)
        for device in devices
    }
    counts = Counter(states.values())

    can_devices = "Agents:view" in permissions
    can_executions = "Executions:view" in permissions
    can_history = "History:view" in permissions
    can_schedules = "Schedules:view" in permissions

    alerts = None
    if can_devices or can_executions or can_history or can_schedules:
        alerts = []
        if can_devices:
            # Dizer que há execução parada exige poder ver execuções.
            busy_agents = {agent_id for agent_id, _status in active} if can_executions else set()
            alerts += _device_alerts(devices, states, busy_agents)
        if can_executions:
            alerts += _queue_alerts(db, now)
        if can_schedules:
            alerts += _schedule_alerts(db, now)
        if can_history:
            alerts += _result_alerts(db, now)
        alerts.sort(key=lambda alert: alert["severity"] != "critical")

    return {
        "status": "success",
        "generated_at": now,
        "devices": {
            "total": len(devices),
            "states": {state: counts[state] for state in DEVICE_STATES},
        },
        "robots_total": db.query(func.count(Robot.id)).scalar(),
        "history": _history(db, period, now) if can_history else None,
        "schedules": _schedules(db, now) if can_schedules else None,
        "alerts": alerts,
    }
