"""Ferramentas de diagnóstico do MCP do Lion.

diagnosticar_execucao junta, para uma execução, o que as telas já
mostram separado. resumo_operacao conta execuções e Devices. As duas
só leem, não falam com o Device e não concluem a causa de um problema.

Como toda ferramenta do catálogo, começam desligadas.
"""

from __future__ import annotations

from datetime import timedelta
from typing import Literal

from pydantic import Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from agents.repository import listar_agents_ativos
from baboon.external_text import AVISO_TEXTO_EXTERNO, FiltroDeTextoExterno
from baboon.mcp_read_tools import (
    LogMcp,
    McpToolImpl,
    McpToolInputError,
    _Entrada,
    _instante,
    _Saida,
    _texto,
    montar_logs,
)
from core.agent_health import describe_agent_health
from core.timezone import local_now_naive
from executions.queue import obter_espera_fila
from logs.service import listar_logs_service
from models import Agent, Execution, User


MAX_LOGS_DE_PROBLEMA = 20
LOGS_CONFERIDOS = 200
MAX_ROBOS_COM_FALHA = 5
NIVEIS_DE_PROBLEMA = frozenset({"WARNING", "ERROR", "CRITICAL"})
STATUS_DE_FALHA = ("error", "failed")

# Lista fechada: um motivo desconhecido nunca é repassado como veio.
_ESPERA_DESCONHECIDA = "Aguardando a máquina ficar disponível."
_ESPERAS = {
    "agent_offline": "Máquina offline. Começa quando ela voltar.",
    "agent_maintenance": "Máquina em manutenção. Começa quando for liberada.",
    "agent_workload_role": "Esta máquina não aceita robôs. Reveja a Função do dispositivo.",
    "agent_unreachable": "O Cheetah não respondeu. Nova tentativa em instantes.",
    "agent_status_http_error": "O Cheetah respondeu com erro. Nova tentativa em instantes.",
    "agent_invalid_json": "O Cheetah respondeu de forma inesperada. Nova tentativa em instantes.",
    "agent_busy": "Máquina ocupada.",
    "agent_reserved": "Máquina ocupada.",
}


# ============================================================
# diagnosticar_execucao
# ============================================================

class DiagnosticarExecucaoEntrada(_Entrada):
    execucao_id: int = Field(ge=1, description="ID da execução, como devolvido por listar_execucoes.")


class DeviceDiagnostico(_Saida):
    id: str
    nome: str | None
    cadastrado: bool = Field(description="False quando o Device foi removido do Lion.")
    conexao: str = Field(description="healthy, stale, offline ou never_seen, pelo heartbeat.")
    segundos_desde_heartbeat: int | None
    aceitando_trabalho: bool


class DiagnosticarExecucaoSaida(_Saida):
    origem: Literal["texto_externo"] = "texto_externo"
    aviso: str = AVISO_TEXTO_EXTERNO
    execucao_id: int
    status: str
    robo_nome: str | None
    versao: int | None
    na_fila_desde: str | None
    iniciada_em: str | None
    finalizada_em: str | None
    espera: str | None = Field(description="Por que continua na fila. Só para execução na fila.")
    ocupada_por_execucao: int | None
    mensagem_erro: str | None
    device: DeviceDiagnostico | None
    logs_de_problema: list[LogMcp] = Field(
        description="Últimos avisos e erros entre os 200 registros mais recentes. Mais recentes primeiro."
    )


def _device(agent: Agent | None) -> DeviceDiagnostico | None:
    if agent is None:
        return None
    saude, idade = describe_agent_health(agent.status or "", agent.last_heartbeat)
    return DeviceDiagnostico(
        id=agent.agent_id,
        nome=_texto(agent.name, 200),
        cadastrado=bool(agent.is_active),
        conexao=saude,
        segundos_desde_heartbeat=idade,
        aceitando_trabalho=bool(agent.accepting_work),
    )


def diagnosticar_execucao(
    db: Session,
    usuario: User,
    entrada: DiagnosticarExecucaoEntrada,
) -> DiagnosticarExecucaoSaida:
    execucao = db.get(Execution, entrada.execucao_id)
    if not execucao:
        raise McpToolInputError("Execução não encontrada.")

    agent = None
    if execucao.agent_id:
        agent = db.query(Agent).filter(Agent.agent_id == execucao.agent_id).first()

    espera, ocupada_por = None, None
    if execucao.status == "queued":
        motivo, ocupada_por = obter_espera_fila(execucao.id) or (None, None)
        espera = _ESPERAS.get(motivo, _ESPERA_DESCONHECIDA)

    resposta = listar_logs_service(limit=LOGS_CONFERIDOS, execution_id=execucao.id)
    if resposta.get("status") != "success":
        # O serviço já registrou o detalhe técnico no log do sistema.
        raise RuntimeError("Falha ao ler os logs.")
    problemas = [
        item for item in resposta.get("logs", [])
        if str(item.get("level") or "").upper() in NIVEIS_DE_PROBLEMA
    ][:MAX_LOGS_DE_PROBLEMA]

    filtro = FiltroDeTextoExterno(db)
    return DiagnosticarExecucaoSaida(
        execucao_id=execucao.id,
        status=execucao.status,
        robo_nome=_texto(execucao.robot_name, 200),
        versao=execucao.robot_version,
        na_fila_desde=_instante(execucao.queued_at),
        iniciada_em=_instante(execucao.started_at),
        finalizada_em=_instante(execucao.finished_at),
        espera=espera,
        ocupada_por_execucao=ocupada_por,
        mensagem_erro=filtro.limpar(execucao.error_message, 500),
        device=_device(agent),
        logs_de_problema=montar_logs(problemas, filtro),
    )


# ============================================================
# resumo_operacao
# ============================================================

class ResumoOperacaoEntrada(_Entrada):
    horas: int = Field(default=24, ge=1, le=168, description="Período das execuções terminadas.")


class RoboComFalhas(_Saida):
    robo_nome: str | None
    falhas: int


class ResumoOperacaoSaida(_Saida):
    horas: int
    na_fila: int
    mais_antiga_na_fila_segundos: int | None
    rodando: int
    terminadas: dict[str, int] = Field(description="Quantidade por estado final no período.")
    robos_com_mais_falhas: list[RoboComFalhas]
    devices: dict[str, int] = Field(description="Quantidade por conexão: healthy, stale, offline, never_seen.")
    devices_em_manutencao: int


def resumo_operacao(
    db: Session,
    usuario: User,
    entrada: ResumoOperacaoEntrada,
) -> ResumoOperacaoSaida:
    agora = local_now_naive()
    desde = agora - timedelta(hours=entrada.horas)

    na_fila, mais_antiga = (
        db.query(func.count(Execution.id), func.min(Execution.queued_at))
        .filter(Execution.status == "queued")
        .one()
    )
    rodando = db.query(func.count(Execution.id)).filter(Execution.status == "running").scalar()
    terminadas = (
        db.query(Execution.status, func.count(Execution.id))
        .filter(Execution.finished_at >= desde, Execution.status.notin_(("queued", "running")))
        .group_by(Execution.status)
        .all()
    )
    falhas = func.count(Execution.id)
    piores = (
        db.query(Execution.robot_name, falhas)
        .filter(Execution.finished_at >= desde, Execution.status.in_(STATUS_DE_FALHA))
        .group_by(Execution.robot_name)
        .order_by(falhas.desc(), Execution.robot_name)
        .limit(MAX_ROBOS_COM_FALHA)
        .all()
    )

    devices: dict[str, int] = {}
    em_manutencao = 0
    for agent in listar_agents_ativos(db):
        saude, _ = describe_agent_health(agent.status or "", agent.last_heartbeat)
        devices[saude] = devices.get(saude, 0) + 1
        em_manutencao += not agent.accepting_work

    return ResumoOperacaoSaida(
        horas=entrada.horas,
        na_fila=na_fila,
        mais_antiga_na_fila_segundos=(
            max(0, int((agora - mais_antiga).total_seconds())) if mais_antiga else None
        ),
        rodando=rodando,
        terminadas=dict(sorted((status, total) for status, total in terminadas)),
        robos_com_mais_falhas=[
            RoboComFalhas(robo_nome=_texto(nome, 200), falhas=total) for nome, total in piores
        ],
        devices=devices,
        devices_em_manutencao=em_manutencao,
    )


MCP_DIAGNOSTIC_TOOLS: dict[str, McpToolImpl] = {
    "diagnosticar_execucao": McpToolImpl(
        DiagnosticarExecucaoEntrada, DiagnosticarExecucaoSaida, diagnosticar_execucao
    ),
    "resumo_operacao": McpToolImpl(ResumoOperacaoEntrada, ResumoOperacaoSaida, resumo_operacao),
}
