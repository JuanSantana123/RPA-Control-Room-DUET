"""
Prepara as máquinas de IA das versões publicadas (ou por publicar).

Até 4 máquinas ao mesmo tempo, uma instalação por máquina. Nenhuma
conexão ou trava do banco fica presa durante a conversa com a máquina.

Conta Windows: enquanto a senha não foi aceita numa máquina, as outras
com a mesma conta esperam. Se o Windows recusar a conta, todas elas
param em "falhou" sem tentar, para não bloquear a conta.
"""

from __future__ import annotations

import logging
import threading
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import or_
from sqlalchemy.orm import Session

from database import SessionLocal
from baboon import assistants_service, release_devices, source_remote
from baboon.release_devices import FALHOU, INSTALANDO, PENDENTE, PRONTA
from baboon.sources import SourceError
from models import Agent, BaboonAssistant, BaboonAssistantRelease, BaboonAssistantReleaseDevice

logger = logging.getLogger("control_room")

PREPAROS_EM_PARALELO = 4
POLL_SECONDS = 15
ESPERA_INICIAL_SECONDS = 15
ESPERA_MAXIMA_SECONDS = 600
# Um pacote pode levar conferência, envio e instalação. A linha é renovada
# a cada pacote; passou disso, quem preparava não existe mais.
TRAVADA_SECONDS = (
    2 * source_remote.PROBE_TIMEOUT_SECONDS
    + source_remote.UPLOAD_TIMEOUT_SECONDS
    + source_remote.INSTALL_TIMEOUT_SECONDS
    + 300
)

# Passam sozinhas: a máquina volta para a fila e espera um pouco.
CODIGOS_PASSAGEIROS = frozenset({
    "device_indisponivel",
    "device_ocupado",
    "instalacao_em_andamento",
    "sem_sessao_aberta",
    "sessao_indisponivel",
    "sem_servidor_logon",
    "fora_do_horario",
})

_stop = threading.Event()
_wake = threading.Event()
_thread: threading.Thread | None = None
_thread_lock = threading.Lock()


@dataclass(frozen=True)
class Tarefa:
    release_id: int
    agent_id: str
    # Número da tentativa: resultado de tentativa velha é ignorado.
    tentativa: int
    modo: str
    credencial: int | None


def _credencial_da_maquina(agent: Agent) -> int | None:
    """Só o modo sem tela manda a senha para o Windows."""

    if source_remote.modo_do_device(agent) != source_remote.MODO_SEM_TELA:
        return None
    return agent.execution_credential_id


# ============================================================
# BANCO
# ============================================================

def arrumar(db: Session) -> None:
    """Linhas que faltam, travadas e de modo trocado voltam para a fila."""

    sem_linhas = (
        db.query(BaboonAssistantRelease)
        .join(BaboonAssistant, BaboonAssistant.published_release_id == BaboonAssistantRelease.id)
        .filter(
            BaboonAssistant.published.is_(True),
            ~db.query(BaboonAssistantReleaseDevice)
            .filter(BaboonAssistantReleaseDevice.release_id == BaboonAssistantRelease.id)
            .exists(),
        )
        .with_for_update(of=BaboonAssistant)
        .all()
    )
    for versao in sem_linhas:
        release_devices.definir_lista(db, versao, release_devices.lista_da_versao(db, versao))
    db.commit()

    limite = release_devices._agora() - timedelta(seconds=TRAVADA_SECONDS)  # noqa: SLF001
    candidatas = (
        db.query(BaboonAssistantReleaseDevice, Agent)
        .join(Agent, Agent.agent_id == BaboonAssistantReleaseDevice.agent_id)
        .filter(BaboonAssistantReleaseDevice.status.in_((INSTALANDO, PRONTA)))
        .with_for_update(of=BaboonAssistantReleaseDevice, skip_locked=True)
        .all()
    )
    for linha, agent in candidatas:
        travada = linha.status == INSTALANDO and linha.updated_at < limite
        trocou = linha.status == PRONTA and not release_devices.esta_pronta(linha, agent)
        if travada or trocou:
            release_devices.voltar_para_a_fila(linha)
    db.commit()


def devolver_instalando(db: Session) -> None:
    """Ao iniciar: o processo que preparava terminou."""

    for linha in db.query(BaboonAssistantReleaseDevice).filter(BaboonAssistantReleaseDevice.status == INSTALANDO):
        release_devices.voltar_para_a_fila(linha)
    db.commit()


def pegar_proxima(db: Session, maquinas_ocupadas: set[str], credenciais_em_teste: set[int]) -> Tarefa | None:
    """Marca a próxima linha como instalando e devolve a tarefa."""

    ligadas = [d.agent_id for d in source_remote.listar_devices_ia(db) if d.agent_id not in maquinas_ocupadas]
    tarefa = None
    if ligadas:
        agora = release_devices._agora()  # noqa: SLF001
        candidatas = (
            db.query(BaboonAssistantReleaseDevice, Agent)
            .join(Agent, Agent.agent_id == BaboonAssistantReleaseDevice.agent_id)
            .filter(
                BaboonAssistantReleaseDevice.status == PENDENTE,
                BaboonAssistantReleaseDevice.agent_id.in_(ligadas),
                or_(
                    BaboonAssistantReleaseDevice.next_attempt_at.is_(None),
                    BaboonAssistantReleaseDevice.next_attempt_at <= agora,
                ),
                db.query(BaboonAssistant.id).filter(release_devices.em_uso()).exists(),
            )
            .order_by(BaboonAssistantReleaseDevice.updated_at, BaboonAssistantReleaseDevice.agent_id)
            .with_for_update(of=BaboonAssistantReleaseDevice, skip_locked=True)
            .all()
        )
        for linha, agent in candidatas:
            credencial = _credencial_da_maquina(agent)
            if credencial in credenciais_em_teste:
                continue
            linha.status = INSTALANDO
            linha.error_code = None
            linha.attempts += 1
            linha.updated_at = agora
            tarefa = Tarefa(
                linha.release_id, linha.agent_id, linha.attempts, source_remote.modo_do_device(agent), credencial
            )
            break
    db.commit()
    return tarefa


def _linha_da_tarefa(db: Session, tarefa: Tarefa) -> BaboonAssistantReleaseDevice | None:
    """None: tiraram a máquina ou outra tentativa assumiu."""

    linha = (
        db.query(BaboonAssistantReleaseDevice)
        .filter(
            BaboonAssistantReleaseDevice.release_id == tarefa.release_id,
            BaboonAssistantReleaseDevice.agent_id == tarefa.agent_id,
        )
        .populate_existing()
        .with_for_update()
        .first()
    )
    if linha is None or linha.status != INSTALANDO or linha.attempts != tarefa.tentativa:
        return None
    return linha


def _proxima_tentativa(tentativas: int) -> datetime:
    espera = min(ESPERA_INICIAL_SECONDS * 2 ** min(tentativas - 1, 10), ESPERA_MAXIMA_SECONDS)
    return release_devices._agora() + timedelta(seconds=espera)  # noqa: SLF001


def _parar_maquinas_da_conta(db: Session, credencial: int, codigo: str) -> None:
    esperando = (
        db.query(BaboonAssistantReleaseDevice, Agent)
        .join(Agent, Agent.agent_id == BaboonAssistantReleaseDevice.agent_id)
        .filter(BaboonAssistantReleaseDevice.status == PENDENTE)
        .order_by(BaboonAssistantReleaseDevice.release_id, BaboonAssistantReleaseDevice.agent_id)
        .with_for_update(of=BaboonAssistantReleaseDevice)
        .all()
    )
    for linha, agent in esperando:
        if _credencial_da_maquina(agent) == credencial:
            linha.status = FALHOU
            linha.error_code = codigo
            linha.updated_at = release_devices._agora()  # noqa: SLF001


def gravar_resultado(db: Session, tarefa: Tarefa, codigo: str | None) -> bool:
    """codigo None = preparada. False: o resultado não vale mais."""

    linha = _linha_da_tarefa(db, tarefa)
    if linha is None:
        db.rollback()
        return False
    falhou = codigo is not None and codigo not in CODIGOS_PASSAGEIROS
    linha.updated_at = release_devices._agora()  # noqa: SLF001
    linha.error_code = codigo
    linha.next_attempt_at = None
    if codigo is None:
        linha.status = PRONTA
        linha.run_mode = tarefa.modo
    elif not falhou:
        linha.status = PENDENTE
        linha.next_attempt_at = _proxima_tentativa(linha.attempts)
    else:
        linha.status = FALHOU
        db.flush()
        if codigo in source_remote.CODIGOS_DA_CONTA and tarefa.credencial is not None:
            _parar_maquinas_da_conta(db, tarefa.credencial, codigo)
    db.commit()
    if falhou:
        # Depois do commit: a auditoria referencia o assistente, que tirar
        # máquina trava antes desta linha. Juntas, uma esperaria a outra.
        assistants_service.auditar_maquina_que_falhou(db, tarefa.release_id, tarefa.agent_id, codigo)
        db.commit()
    return True


# ============================================================
# PREPARO DE UMA MÁQUINA
# ============================================================

def _preparar(tarefa: Tarefa, session_factory) -> bool:
    """Devolve se a conta Windows foi aceita. Nunca lança."""

    conta_aceita = False
    db = session_factory()
    try:
        codigo = None
        try:
            versao = db.get(BaboonAssistantRelease, tarefa.release_id)
            device = next(
                (d for d in source_remote.listar_devices_ia(db) if d.agent_id == tarefa.agent_id), None
            )
            if versao is None or device is None:
                codigo = "device_indisponivel"
            elif device.modo != tarefa.modo:
                # Trocaram o modo no meio: volta para a fila.
                codigo = "device_ocupado"
            else:
                obrigatorios, opcionais = release_devices.pacotes_da_versao(db, dict(versao.snapshot or {}))
                db.commit()

                def renovar() -> None:
                    linha = _linha_da_tarefa(db, tarefa)
                    if linha is not None:
                        linha.updated_at = release_devices._agora()  # noqa: SLF001
                    db.commit()

                conta_aceita = source_remote.preparar_maquina(db, device, obrigatorios, opcionais, renovar)
        except source_remote.PreparoFalhou as falha:
            codigo = falha.code
        except SourceError as erro:
            codigo = erro.code
        except Exception:
            logger.exception(
                "Falha inesperada ao preparar a máquina de IA",
                extra={"event": "release_device_prepare_failed", "status": "error"},
            )
            codigo = "preparo_falhou"
        db.rollback()
        gravar_resultado(db, tarefa, codigo)
        assistants_service.promover_publicacoes(db, tarefa.release_id)
    except Exception:
        # A linha fica instalando e volta para a fila pelo prazo.
        db.rollback()
        logger.exception(
            "Falha ao gravar o preparo da máquina de IA",
            extra={"event": "release_device_save_failed", "status": "error"},
        )
    finally:
        db.close()
    return conta_aceita


# ============================================================
# RODADA E THREAD
# ============================================================

def rodada(session_factory=SessionLocal, paralelas: int = PREPAROS_EM_PARALELO) -> int:
    """Prepara o que der agora. Termina quando não há mais nada em andamento. Nunca lança."""

    feitas = 0
    andamento: dict[Future, Tarefa] = {}
    contas_aceitas: set[int] = set()
    with ThreadPoolExecutor(max_workers=paralelas, thread_name_prefix="SAVANNAZ-Release-Device") as pool:
        while True:
            db = session_factory()
            try:
                if not andamento:
                    arrumar(db)
                    assistants_service.promover_publicacoes(db)
                while len(andamento) < paralelas and not _stop.is_set():
                    maquinas = {t.agent_id for t in andamento.values()}
                    em_teste = {t.credencial for t in andamento.values() if t.credencial} - contas_aceitas
                    tarefa = pegar_proxima(db, maquinas, em_teste)
                    if tarefa is None:
                        break
                    andamento[pool.submit(_preparar, tarefa, session_factory)] = tarefa
            except Exception:
                db.rollback()
                logger.exception(
                    "Falha na rodada das máquinas de IA",
                    extra={"event": "release_devices_round_failed", "status": "error"},
                )
            finally:
                db.close()
            if not andamento:
                return feitas
            # O prazo curto deixa entrar o que foi publicado no meio.
            prontos, _ = wait(list(andamento), timeout=5, return_when=FIRST_COMPLETED)
            for futuro in prontos:
                tarefa = andamento.pop(futuro)
                feitas += 1
                if futuro.result() and tarefa.credencial:
                    contas_aceitas.add(tarefa.credencial)
                else:
                    contas_aceitas.discard(tarefa.credencial)


def worker_esta_ativo() -> bool:
    return _thread is not None and _thread.is_alive()


def acordar_worker() -> None:
    """Pede uma rodada agora (publicar, pôr máquina ou tentar de novo)."""

    _wake.set()


def trabalhar() -> None:
    try:
        db = SessionLocal()
        try:
            devolver_instalando(db)
        finally:
            db.close()
    except Exception:
        logger.exception(
            "Falha ao retomar o preparo das máquinas de IA",
            extra={"event": "release_devices_resume_failed", "status": "error"},
        )
    while not _stop.is_set():
        _wake.clear()
        rodada()
        _wake.wait(POLL_SECONDS)


def iniciar_worker() -> None:
    """Inicia no máximo um worker dentro deste processo."""

    global _thread

    with _thread_lock:
        if _thread is not None and _thread.is_alive():
            return
        _stop.clear()
        _thread = threading.Thread(target=trabalhar, daemon=True, name="SAVANNAZ-Release-Devices-Worker")
        _thread.start()


def parar_worker(timeout_seconds: float = 10) -> None:
    """Pede o fim. Instalação em andamento continua na máquina e é conferida ao voltar."""

    global _thread

    with _thread_lock:
        atual = _thread
        if atual is None:
            return
        _stop.set()
        _wake.set()
    atual.join(timeout=timeout_seconds)
    if atual.is_alive():
        logger.warning(
            "Worker das máquinas de IA não finalizou dentro do prazo",
            extra={"event": "release_devices_stop_timeout", "status": "timeout"},
        )
    else:
        _thread = None


def limpar_estado() -> None:
    """Só para testes."""

    _stop.clear()
    _wake.clear()
