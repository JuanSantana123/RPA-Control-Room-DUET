"""
Monitor das aprovações dos assistentes que agem.

Uma ação esperando "Aprovar" ou "Negar" tem prazo (o molde define). Quando
o prazo passa, este monitor nega a ação, avisa na conversa e encerra a
sessão com o provedor. Abrir ou perguntar na conversa faz o mesmo na hora;
o monitor cobre quem nunca mais volta à conversa.
"""

import logging
import threading

from database import SessionLocal
from baboon import assistants_service

logger = logging.getLogger("control_room")
APPROVAL_MONITOR_POLL_SECONDS = 30
approval_monitor_stop_event = threading.Event()
approval_monitor_thread = None
approval_monitor_thread_lock = threading.Lock()


def monitor_aprovacoes_esta_ativo():
    return approval_monitor_thread is not None and approval_monitor_thread.is_alive()


def verificar_aprovacoes_vencidas(session_factory=SessionLocal) -> int:
    """Uma rodada: nega as vencidas. Nunca lança; devolve quantas venceram."""

    db = session_factory()
    try:
        return assistants_service.vencer_aprovacoes(db)
    except Exception:
        db.rollback()
        logger.exception(
            "Falha ao vencer aprovações dos assistentes",
            extra={"event": "assistant_approval_monitor_failed", "status": "error"},
        )
        return 0
    finally:
        db.close()


def monitorar_aprovacoes():
    """Roda logo ao iniciar e depois a cada 30 segundos."""

    while not approval_monitor_stop_event.is_set():
        verificar_aprovacoes_vencidas()
        approval_monitor_stop_event.wait(APPROVAL_MONITOR_POLL_SECONDS)

    logger.info(
        "Monitor de aprovações dos assistentes finalizado",
        extra={"event": "assistant_approval_monitor_stopped", "status": "stopped"},
    )


def iniciar_monitor_aprovacoes():
    """Inicia no máximo um monitor dentro deste processo."""

    global approval_monitor_thread

    with approval_monitor_thread_lock:
        if approval_monitor_thread is not None and approval_monitor_thread.is_alive():
            return

        approval_monitor_stop_event.clear()
        approval_monitor_thread = threading.Thread(
            target=monitorar_aprovacoes,
            daemon=True,
            name="SAVANNAZ-Assistant-Approvals",
        )
        approval_monitor_thread.start()


def parar_monitor_aprovacoes(timeout_seconds=10):
    """Pede o fim e espera o monitor terminar a rodada atual."""

    global approval_monitor_thread

    with approval_monitor_thread_lock:
        current_thread = approval_monitor_thread
        if current_thread is None:
            return
        approval_monitor_stop_event.set()

    current_thread.join(timeout=timeout_seconds)

    if current_thread.is_alive():
        logger.warning(
            "Monitor de aprovações não finalizou dentro do prazo",
            extra={"event": "assistant_approval_monitor_stop_timeout", "status": "warning"},
        )
        return

    with approval_monitor_thread_lock:
        if approval_monitor_thread is current_thread:
            approval_monitor_thread = None
