"""
Worker das bases de conhecimento.

Processa os documentos pendentes um de cada vez, dentro do Lion. Acorda
na hora quando um documento é posto ou reprocessado e, sem aviso, a cada
15 segundos. Ao iniciar, devolve para a fila o que ficou travado.
Uma vez por hora também apaga os anexos do chat que venceram.
"""

import logging
import threading
import time

from database import SessionLocal
from baboon import knowledge_processing

logger = logging.getLogger("control_room")
KNOWLEDGE_WORKER_POLL_SECONDS = 15
# Documentos seguidos por rodada antes de olhar de novo o pedido de parar.
KNOWLEDGE_WORKER_BATCH = 20
ANEXOS_LIMPEZA_SEGUNDOS = 3600
_ultima_limpeza_anexos = {"quando": None}
# Vetores que deixaram de valer (troca de modelo, revogação, exclusão).
LIMPEZA_VETORES_SEGUNDOS = 600
_ultima_limpeza_vetores = {"quando": None}

knowledge_worker_stop_event = threading.Event()
knowledge_worker_wake_event = threading.Event()
knowledge_worker_thread = None
knowledge_worker_thread_lock = threading.Lock()


def worker_conhecimento_esta_ativo():
    return knowledge_worker_thread is not None and knowledge_worker_thread.is_alive()


def acordar_worker_conhecimento():
    """Pede uma rodada agora (depois de pôr ou reprocessar um documento)."""

    knowledge_worker_wake_event.set()


def _limpar_anexos(session_factory) -> None:
    agora = time.monotonic()
    ultima = _ultima_limpeza_anexos["quando"]
    if ultima is not None and agora - ultima < ANEXOS_LIMPEZA_SEGUNDOS:
        return
    _ultima_limpeza_anexos["quando"] = agora
    from baboon import chat_attachments

    db = session_factory()
    try:
        chat_attachments.limpar_anexos(db)
    except Exception:
        db.rollback()
        logger.exception(
            "Falha ao limpar os anexos vencidos do chat",
            extra={"event": "chat_attachments_cleanup_failed", "status": "error"},
        )
    finally:
        db.close()


def _vetores(session_factory) -> None:
    """Vetores pendentes e, a cada 10 minutos, a limpeza. Nunca lança."""

    from baboon import knowledge_vectors

    db = session_factory()
    try:
        knowledge_vectors.reiniciar_vetores_travados(db)
        knowledge_vectors.processar_vetores(db, continuar=lambda: not knowledge_worker_stop_event.is_set())
        agora = time.monotonic()
        ultima = _ultima_limpeza_vetores["quando"]
        if ultima is None or agora - ultima >= LIMPEZA_VETORES_SEGUNDOS:
            _ultima_limpeza_vetores["quando"] = agora
            knowledge_vectors.processar_limpezas(db)
    except Exception:
        db.rollback()
        logger.exception(
            "Falha na rodada de vetores do conhecimento",
            extra={"event": "knowledge_vectors_failed", "status": "error"},
        )
    finally:
        db.close()


def rodada_conhecimento(session_factory=SessionLocal) -> int:
    """Uma rodada: anexos vencidos, travados de volta à fila, até 20 documentos e os vetores. Nunca lança."""

    _limpar_anexos(session_factory)
    feitos = 0
    db = session_factory()
    try:
        knowledge_processing.reiniciar_travados(db)
        while feitos < KNOWLEDGE_WORKER_BATCH and not knowledge_worker_stop_event.is_set():
            if not knowledge_processing.processar_proximo(db):
                break
            feitos += 1
    except Exception:
        db.rollback()
        logger.exception(
            "Falha na rodada do worker de conhecimento",
            extra={"event": "knowledge_worker_failed", "status": "error"},
        )
    finally:
        db.close()
    if not knowledge_worker_stop_event.is_set():
        _vetores(session_factory)
    return feitos


def trabalhar():
    while not knowledge_worker_stop_event.is_set():
        knowledge_worker_wake_event.clear()
        if rodada_conhecimento() >= KNOWLEDGE_WORKER_BATCH:
            continue
        knowledge_worker_wake_event.wait(KNOWLEDGE_WORKER_POLL_SECONDS)

    logger.info(
        "Worker de conhecimento finalizado",
        extra={"event": "knowledge_worker_stopped", "status": "stopped"},
    )


def iniciar_worker_conhecimento():
    """Inicia no máximo um worker dentro deste processo."""

    global knowledge_worker_thread

    with knowledge_worker_thread_lock:
        if knowledge_worker_thread is not None and knowledge_worker_thread.is_alive():
            return
        knowledge_worker_stop_event.clear()
        knowledge_worker_thread = threading.Thread(
            target=trabalhar,
            daemon=True,
            name="SAVANNAZ-Knowledge-Worker",
        )
        knowledge_worker_thread.start()


def parar_worker_conhecimento(timeout_seconds=10):
    """Pede o fim e espera o documento atual terminar."""

    global knowledge_worker_thread

    with knowledge_worker_thread_lock:
        current_thread = knowledge_worker_thread
        if current_thread is None:
            return
        knowledge_worker_stop_event.set()
        knowledge_worker_wake_event.set()

    current_thread.join(timeout=timeout_seconds)

    if current_thread.is_alive():
        logger.warning(
            "Worker de conhecimento não finalizou dentro do prazo",
            extra={"event": "knowledge_worker_stop_timeout", "status": "timeout"},
        )
    else:
        knowledge_worker_thread = None
