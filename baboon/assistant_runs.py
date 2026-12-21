"""
Execuções dos agentes: cada pergunta vira uma linha com etapas.

- a execução da pergunta em andamento fica num ContextVar: cada pedido
  HTTP roda numa cópia do contexto, então a execução é só dele;
- cada tentativa numa máquina (IA ou função de Fonte) é uma etapa,
  aberta e fechada no mesmo ponto em que a ocupação em memória sobe e
  desce: a ocupação na tela vem das etapas "rodando" no banco;
- as escritas usam uma sessão própria (abre, grava, fecha): não comitam
  nem somem junto com a transação da pergunta;
- gravar o registro nunca derruba a pergunta: a falha vai para o log;
- cancelar marca cancel_requested no banco; a pergunta para na
  próxima etapa (a chamada que já está no ar termina antes).

Nunca guarda o texto da pergunta, a entrada nem a saída das funções.
"""

from __future__ import annotations

import contextvars
import logging
import threading
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime

from sqlalchemy.orm import Session

from core.event_logger import log_event
from models import BaboonAssistantRun, BaboonAssistantRunStep

_COMPONENT = "baboon.runs"

ESTADOS_EM_ANDAMENTO = ("na_fila", "rodando")
ESTADOS_FINAIS = ("concluida", "falhou", "cancelada", "interrompida")


class ExecucaoCancelada(BaseException):
    """
    Quem perguntou cancelou: a pergunta para na etapa seguinte.

    Herda de BaseException (como asyncio.CancelledError): as proteções
    finais "except Exception" das Fontes não engolem o cancelamento.
    """


@dataclass
class _Acompanhamento:
    run_key: str | None = None
    id: int | None = None
    inicio: datetime | None = None
    cancelado: bool = False
    aguardando: bool = False
    conversa_id: int | None = None
    na_fila: bool = False
    posicao: int = 0
    nome_da_acao: str | None = None
    # Última etapa "ia" aberta e ainda não ligada a uma linha de uso.
    passo_ia: int | None = None
    evento: threading.Event = field(default_factory=threading.Event)


_ATUAL: contextvars.ContextVar[_Acompanhamento | None] = contextvars.ContextVar(
    "savannaz_execucao_do_agente", default=None
)

# Atalho em memória para cancelar sem esperar a próxima leitura do banco.
_eventos_lock = threading.Lock()
_eventos: dict[int, threading.Event] = {}


def _agora() -> datetime:
    return datetime.utcnow()


def _ms(inicio: datetime | None, fim: datetime) -> int | None:
    if inicio is None:
        return None
    return max(0, int((fim - inicio).total_seconds() * 1000))


def _registrar_falha(onde: str, falha: Exception) -> None:
    log_event(
        f"Não foi possível gravar a execução do agente ({onde}: {type(falha).__name__}).",
        event="assistant_run.write_failed", category="APPLICATION", component=_COMPONENT, status="error",
        ui_visible=False, level=logging.WARNING,
    )


@contextmanager
def _sessao(db: Session):
    sessao = Session(bind=db.get_bind(), expire_on_commit=False)
    try:
        yield sessao
        sessao.commit()
    except Exception:
        sessao.rollback()
        raise
    finally:
        sessao.close()


def atual() -> _Acompanhamento | None:
    return _ATUAL.get()


# ============================================================
# CICLO DA EXECUÇÃO
# ============================================================

@contextmanager
def acompanhar(db: Session, run_key: str | None = None):
    """
    Envolve uma pergunta (ou a decisão de uma aprovação). A linha só
    nasce em comecar()/retomar(), depois que o acesso foi conferido.
    Na saída, grava o estado final.
    """

    acompanhamento = _Acompanhamento(run_key=run_key)
    marca = _ATUAL.set(acompanhamento)
    try:
        yield acompanhamento
    except BaseException as erro:
        _finalizar(db, acompanhamento, erro)
        raise
    else:
        _finalizar(db, acompanhamento, None)
    finally:
        _ATUAL.reset(marca)
        if acompanhamento.id is not None:
            with _eventos_lock:
                _eventos.pop(acompanhamento.id, None)


def comecar(db: Session, *, usuario, assistente, draft: bool, conversa_id: int | None = None) -> None:
    acompanhamento = _ATUAL.get()
    if acompanhamento is None or acompanhamento.id is not None:
        return
    inicio = _agora()
    try:
        with _sessao(db) as sessao:
            linha = BaboonAssistantRun(
                run_key=acompanhamento.run_key,
                assistant_id=assistente.id,
                assistant_name=(assistente.name or "")[:200] or None,
                user_id=getattr(usuario, "id", None),
                user_name=(getattr(usuario, "username", None) or "")[:150] or None,
                conversation_id=conversa_id,
                is_draft=bool(draft),
                status="rodando",
                started_at=inicio,
            )
            sessao.add(linha)
            sessao.flush()
            acompanhamento.id = linha.id
    except Exception as falha:
        _registrar_falha("comecar", falha)
        return
    acompanhamento.inicio = inicio
    acompanhamento.conversa_id = conversa_id
    with _eventos_lock:
        _eventos[acompanhamento.id] = acompanhamento.evento


def retomar(db: Session, *, usuario, assistente, conversa_id: int, aprovado: bool) -> None:
    """Decisão de uma aprovação: continua a execução que esperava."""

    acompanhamento = _ATUAL.get()
    if acompanhamento is None or acompanhamento.id is not None:
        return
    agora = _agora()
    try:
        with _sessao(db) as sessao:
            linha = (
                sessao.query(BaboonAssistantRun)
                .filter(
                    BaboonAssistantRun.conversation_id == conversa_id,
                    BaboonAssistantRun.status == "aguardando_aprovacao",
                )
                .order_by(BaboonAssistantRun.id.desc())
                .first()
            )
            if linha is not None:
                linha.status = "rodando"
                etapa = (
                    sessao.query(BaboonAssistantRunStep)
                    .filter(BaboonAssistantRunStep.run_id == linha.id, BaboonAssistantRunStep.status == "aguardando")
                    .order_by(BaboonAssistantRunStep.id.desc())
                    .first()
                )
                if etapa is not None:
                    etapa.status = "aprovada" if aprovado else "negada"
                    etapa.finished_at = agora
                    etapa.duration_ms = _ms(etapa.started_at, agora)
                acompanhamento.posicao = (
                    sessao.query(BaboonAssistantRunStep).filter(BaboonAssistantRunStep.run_id == linha.id).count()
                )
                acompanhamento.id = linha.id
                acompanhamento.inicio = linha.started_at
                acompanhamento.conversa_id = conversa_id
    except Exception as falha:
        _registrar_falha("retomar", falha)
        return
    if acompanhamento.id is None:
        comecar(db, usuario=usuario, assistente=assistente, draft=False, conversa_id=conversa_id)
        return
    with _eventos_lock:
        _eventos[acompanhamento.id] = acompanhamento.evento


def concluir(resultado: dict, *, nome_da_acao: str | None = None) -> None:
    """Lê o resultado da pergunta: conversa e se ficou esperando aprovação."""

    acompanhamento = _ATUAL.get()
    if acompanhamento is None:
        return
    conversa = resultado.get("conversation") if isinstance(resultado, dict) else None
    if isinstance(conversa, dict) and isinstance(conversa.get("id"), int):
        acompanhamento.conversa_id = conversa["id"]
    if isinstance(resultado, dict) and resultado.get("status") == "awaiting_approval":
        acompanhamento.aguardando = True
        pendente = resultado.get("pending_action")
        if nome_da_acao is None and isinstance(pendente, dict):
            nome_da_acao = pendente.get("name") or pendente.get("nome")
        acompanhamento.nome_da_acao = str(nome_da_acao)[:200] if nome_da_acao else None


def _codigo_e_aviso(erro: BaseException) -> tuple[str, str]:
    """
    Código e aviso seguros. O aviso do provedor nunca leva o detalhe que
    quem configura vê na tela: a execução aparece para quem audita.
    """

    from baboon import ai_provider, sources
    from baboon.assistants_service import SOURCE_ERROR_MESSAGES, mensagem_do_provedor

    for candidato in (erro, erro.__cause__):
        if isinstance(candidato, ai_provider.ProviderError):
            return str(candidato.code)[:60], mensagem_do_provedor(candidato)[:500]
        if isinstance(candidato, sources.SourceError):
            aviso = SOURCE_ERROR_MESSAGES.get(candidato.code, "A Fonte falhou.")
            return str(candidato.code)[:60], aviso[:500]
    status = getattr(erro, "status_code", None)
    aviso = getattr(erro, "message", None)
    codigo = f"http_{status}" if isinstance(status, int) else "erro_interno"
    if not isinstance(aviso, str) or not aviso or codigo == "erro_interno":
        aviso = "A pergunta falhou."
    return codigo, aviso[:500]


def _finalizar(db: Session, acompanhamento: _Acompanhamento, erro: BaseException | None) -> None:
    if acompanhamento.id is None:
        return
    agora = _agora()
    try:
        with _sessao(db) as sessao:
            linha = sessao.get(BaboonAssistantRun, acompanhamento.id)
            if linha is None:
                return
            if acompanhamento.conversa_id is not None and linha.conversation_id is None:
                from models import BaboonConversation

                # A conversa pode ter sido desfeita junto com a falha.
                if sessao.get(BaboonConversation, acompanhamento.conversa_id) is not None:
                    linha.conversation_id = acompanhamento.conversa_id
            if erro is None and acompanhamento.aguardando:
                linha.status = "aguardando_aprovacao"
                _fechar_abertas(sessao, linha.id, "interrompida", agora)
                acompanhamento.posicao += 1
                sessao.add(BaboonAssistantRunStep(
                    run_id=linha.id, position=acompanhamento.posicao, kind="aprovacao",
                    name=acompanhamento.nome_da_acao, status="aguardando", started_at=agora,
                ))
                return
            if erro is None:
                linha.status = "concluida"
            elif acompanhamento.cancelado or isinstance(erro, ExecucaoCancelada):
                linha.status = "cancelada"
                linha.error_code = "cancelada"
                linha.error_message = "A pergunta foi cancelada."
            else:
                linha.status = "falhou"
                linha.error_code, linha.error_message = _codigo_e_aviso(erro)
            _fechar_abertas(sessao, linha.id, "cancelada" if linha.status == "cancelada" else "interrompida", agora)
            linha.finished_at = agora
            linha.duration_ms = _ms(linha.started_at, agora)
    except Exception as falha:
        _registrar_falha("finalizar", falha)


def _fechar_abertas(sessao: Session, run_id: int, status: str, agora: datetime) -> None:
    for etapa in (
        sessao.query(BaboonAssistantRunStep)
        .filter(BaboonAssistantRunStep.run_id == run_id, BaboonAssistantRunStep.status == "rodando")
        .all()
    ):
        etapa.status = status
        etapa.finished_at = agora
        etapa.duration_ms = _ms(etapa.started_at, agora)


# ============================================================
# ETAPAS
# ============================================================

def verificar_cancelamento(db: Session | None = None) -> None:
    """Lança ExecucaoCancelada se quem perguntou cancelou."""

    acompanhamento = _ATUAL.get()
    if acompanhamento is None or acompanhamento.id is None:
        return
    if acompanhamento.cancelado or acompanhamento.evento.is_set():
        acompanhamento.cancelado = True
        raise ExecucaoCancelada()
    if db is None:
        return
    try:
        with _sessao(db) as sessao:
            pedido = (
                sessao.query(BaboonAssistantRun.cancel_requested)
                .filter(BaboonAssistantRun.id == acompanhamento.id)
                .scalar()
            )
    except Exception as falha:
        _registrar_falha("verificar_cancelamento", falha)
        return
    if pedido:
        acompanhamento.cancelado = True
        raise ExecucaoCancelada()


def _inserir_etapa(sessao: Session, etapa: BaboonAssistantRunStep) -> int:
    sessao.add(etapa)
    sessao.flush()
    return etapa.id


def abrir_passo(
    db: Session | None,
    tipo: str,
    nome: str | None = None,
    *,
    agent_id: str | None = None,
    device_name: str | None = None,
    tentativa: int | None = None,
    request_id: str | None = None,
) -> int | None:
    """
    Abre uma etapa. Dentro de uma pergunta, confere antes se ela foi
    cancelada. Fora de uma pergunta (Testar Fonte), a etapa só conta
    na ocupação da máquina. Sem banco, não registra nada.
    """

    if db is None:
        return None
    acompanhamento = _ATUAL.get()
    run_id = acompanhamento.id if acompanhamento is not None else None
    if run_id is not None:
        verificar_cancelamento(db)
        acompanhamento.posicao += 1
        posicao = acompanhamento.posicao
    else:
        posicao = 1
    try:
        with _sessao(db) as sessao:
            passo_id = _inserir_etapa(sessao, BaboonAssistantRunStep(
                run_id=run_id, position=posicao, kind=tipo,
                name=(str(nome)[:200] if nome else None),
                agent_id=agent_id, device_name=(device_name or None) and device_name[:200],
                attempt=tentativa, request_id=request_id, status="rodando", started_at=_agora(),
            ))
    except Exception as falha:
        _registrar_falha("abrir_passo", falha)
        return None
    if tipo == "ia" and acompanhamento is not None:
        acompanhamento.passo_ia = passo_id
    return passo_id


def tomar_passo_ia() -> int | None:
    """
    A etapa "ia" que atendeu a chamada que acabou de voltar. Cada etapa
    vale para uma linha de uso só: uma chamada sem etapa nova (provedor
    direto) fica sem etapa em vez de herdar a anterior.
    """

    acompanhamento = _ATUAL.get()
    if acompanhamento is None:
        return None
    passo_id, acompanhamento.passo_ia = acompanhamento.passo_ia, None
    return passo_id


def fechar_passo(db: Session | None, passo_id: int | None, status: str, codigo: str | None = None) -> None:
    if db is None or passo_id is None:
        return
    agora = _agora()
    try:
        with _sessao(db) as sessao:
            etapa = sessao.get(BaboonAssistantRunStep, passo_id)
            if etapa is None or etapa.status != "rodando":
                return
            etapa.status = status
            etapa.error_code = (str(codigo)[:60] if codigo else None)
            etapa.finished_at = agora
            etapa.duration_ms = _ms(etapa.started_at, agora)
    except Exception as falha:
        _registrar_falha("fechar_passo", falha)


@contextmanager
def passo(db: Session | None, tipo: str, nome: str | None = None):
    """Etapa sem máquina (busca no Conhecimento)."""

    passo_id = abrir_passo(db, tipo, nome)
    try:
        yield
    except BaseException as erro:
        fechar_passo(db, passo_id, "falhou", getattr(erro, "code", None) or type(erro).__name__)
        raise
    else:
        fechar_passo(db, passo_id, "ok")


def marcar_na_fila(db: Session | None, na_fila: bool, devices: list[str] | None = None) -> None:
    """A pergunta está esperando vaga nas máquinas (ou voltou a rodar)."""

    acompanhamento = _ATUAL.get()
    if db is None or acompanhamento is None or acompanhamento.id is None:
        return
    if acompanhamento.na_fila == na_fila:
        return
    acompanhamento.na_fila = na_fila
    try:
        with _sessao(db) as sessao:
            linha = sessao.get(BaboonAssistantRun, acompanhamento.id)
            if linha is None or linha.status not in ESTADOS_EM_ANDAMENTO:
                return
            linha.status = "na_fila" if na_fila else "rodando"
            linha.queue_devices = sorted(set(devices or [])) if na_fila else None
    except Exception as falha:
        _registrar_falha("marcar_na_fila", falha)


# ============================================================
# CANCELAR, ENCERRAR, LION PAROU
# ============================================================

def pedir_cancelamento(db: Session, run_id: int) -> None:
    """Marca no banco (vale entre pedidos) e avisa a pergunta deste processo."""

    with _sessao(db) as sessao:
        linha = sessao.get(BaboonAssistantRun, run_id)
        if linha is None:
            return
        linha.cancel_requested = True
    with _eventos_lock:
        evento = _eventos.get(run_id)
    if evento is not None:
        evento.set()


def encerrar_aguardando(
    db: Session, conversa_id: int, *, status: str, codigo: str, mensagem: str, etapa: str = "cancelada",
) -> None:
    """A ação que esperava venceu ou foi cancelada: encerra a execução."""

    agora = _agora()
    try:
        with _sessao(db) as sessao:
            for linha in (
                sessao.query(BaboonAssistantRun)
                .filter(
                    BaboonAssistantRun.conversation_id == conversa_id,
                    BaboonAssistantRun.status == "aguardando_aprovacao",
                )
                .all()
            ):
                for passo_aberto in (
                    sessao.query(BaboonAssistantRunStep)
                    .filter(
                        BaboonAssistantRunStep.run_id == linha.id,
                        BaboonAssistantRunStep.status == "aguardando",
                    )
                    .all()
                ):
                    passo_aberto.status = etapa
                    passo_aberto.finished_at = agora
                    passo_aberto.duration_ms = _ms(passo_aberto.started_at, agora)
                linha.status = status
                linha.error_code = codigo[:60]
                linha.error_message = mensagem[:500]
                linha.finished_at = agora
                linha.duration_ms = _ms(linha.started_at, agora)
    except Exception as falha:
        _registrar_falha("encerrar_aguardando", falha)


def marcar_interrompidas(db: Session) -> int:
    """
    Ao iniciar o Lion: o que estava na fila ou rodando parou junto com
    o processo. Vira "interrompida" (nunca concluída nem falhou). A
    espera por aprovação continua: a ação tem prazo próprio.
    """

    agora = _agora()
    linhas = (
        db.query(BaboonAssistantRun)
        .filter(BaboonAssistantRun.status.in_(ESTADOS_EM_ANDAMENTO))
        .all()
    )
    for linha in linhas:
        linha.status = "interrompida"
        linha.error_code = "interrompida"
        linha.error_message = "O Control Room reiniciou durante a pergunta."
        linha.finished_at = agora
        linha.duration_ms = _ms(linha.started_at, agora)
    for etapa in db.query(BaboonAssistantRunStep).filter(BaboonAssistantRunStep.status == "rodando").all():
        etapa.status = "interrompida"
        etapa.finished_at = agora
        etapa.duration_ms = _ms(etapa.started_at, agora)
    db.commit()
    return len(linhas)


def apagar_antigas(db: Session, antes: datetime) -> int:
    """Execuções e usos de máquina mais velhos que o prazo de guarda."""

    db.query(BaboonAssistantRunStep).filter(
        BaboonAssistantRunStep.run_id.is_(None), BaboonAssistantRunStep.started_at < antes,
    ).delete(synchronize_session=False)
    ids = [
        ident for (ident,) in db.query(BaboonAssistantRun.id)
        .filter(BaboonAssistantRun.started_at < antes, BaboonAssistantRun.status.in_(ESTADOS_FINAIS))
        .all()
    ]
    if ids:
        db.query(BaboonAssistantRunStep).filter(BaboonAssistantRunStep.run_id.in_(ids)).delete(
            synchronize_session=False
        )
        db.query(BaboonAssistantRun).filter(BaboonAssistantRun.id.in_(ids)).delete(synchronize_session=False)
    db.commit()
    return len(ids)


# ============================================================
# OCUPAÇÃO
# ============================================================

def ocupacao_por_device(db: Session) -> dict[str, int]:
    """Etapas em andamento por máquina (inclui Testar Fonte)."""

    from sqlalchemy import func

    return {
        agent_id: total
        for agent_id, total in (
            db.query(BaboonAssistantRunStep.agent_id, func.count(BaboonAssistantRunStep.id))
            .filter(BaboonAssistantRunStep.status == "rodando", BaboonAssistantRunStep.agent_id.isnot(None))
            .group_by(BaboonAssistantRunStep.agent_id)
            .all()
        )
    }


def na_fila_por_device(db: Session) -> dict[str, int]:
    """Perguntas esperando vaga, por máquina que elas podem usar."""

    contagem: dict[str, int] = {}
    for (devices,) in db.query(BaboonAssistantRun.queue_devices).filter(BaboonAssistantRun.status == "na_fila").all():
        for agent_id in devices or []:
            if isinstance(agent_id, str):
                contagem[agent_id] = contagem.get(agent_id, 0) + 1
    return contagem


def limpar_estado() -> None:
    """Só para testes."""

    with _eventos_lock:
        _eventos.clear()
    _ATUAL.set(None)


__all__ = [
    "ExecucaoCancelada",
    "abrir_passo",
    "acompanhar",
    "apagar_antigas",
    "atual",
    "comecar",
    "concluir",
    "encerrar_aguardando",
    "fechar_passo",
    "marcar_interrompidas",
    "marcar_na_fila",
    "na_fila_por_device",
    "ocupacao_por_device",
    "passo",
    "pedir_cancelamento",
    "retomar",
    "verificar_cancelamento",
]
