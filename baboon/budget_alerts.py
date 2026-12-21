"""
E-mail quando um orçamento de IA chega ao limite.

- a conferência roda logo depois que uma chamada à IA é gravada, fora da
  pergunta. Sem uso da IA, nada roda;
- cada orçamento avisa uma vez por período (dia ou mês);
- o texto é do cliente. Só os campos de CAMPOS são trocados;
- falha no envio nunca chega a quem pergunta. Tenta de novo na próxima
  chamada à IA, depois de um intervalo e até MAX_TENTATIVAS por período.
"""

import logging
import re
import threading
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from fastapi import HTTPException
from sqlalchemy import and_, case, or_
from sqlalchemy.orm import Session, sessionmaker

from baboon import budgets
from core.event_logger import log_event
from core.locale_settings import default_locale
from core.timezone import get_control_room_timezone
from mailer import service as mailer
from mailer.transport import MailError, send_mail
from models import BaboonAiBudget
from schemas.email_settings import clean_email

logger = logging.getLogger(__name__)

CAMPOS = ("nome", "gasto", "limite", "periodo")
MAX_DESTINATARIOS = 20
MAX_ASSUNTO = 200
MAX_TEXTO = 5000
MAX_TENTATIVAS = 3
INTERVALO = timedelta(minutes=10)
# Envio que ficou pela metade porque o servidor parou no meio.
INTERVALO_PARADO = timedelta(minutes=30)

_CAMPO = re.compile(r"\{\{\s*(\w+)\s*\}\}")

_lock = threading.Lock()
_thread: threading.Thread | None = None
# Por dia: um uso logo depois da meia-noite não apaga a conferência de antes.
_pendentes: dict[datetime, tuple] = {}


# ============================================================
# TEXTO DO CLIENTE
# ============================================================

def _campos_certos(texto: str) -> bool:
    desconhecido = next((c for c in _CAMPO.findall(texto) if c not in CAMPOS), None)
    resto = _CAMPO.sub("", texto)
    return desconhecido is None and "{{" not in resto and "}}" not in resto


def limpar_email(email: dict) -> dict:
    """Confere o cadastro do e-mail. Desligado, aceita campos vazios."""

    ligado = bool(email.get("enabled"))
    destinos: dict[str, str] = {}
    for endereco in email.get("to") or []:
        try:
            limpo = clean_email(str(endereco))
        except ValueError as erro:
            raise budgets._erro(422, str(erro)) from None
        destinos.setdefault(limpo.lower(), limpo)
    assunto = str(email.get("subject") or "").strip()
    texto = str(email.get("body") or "").strip()
    if len(destinos) > MAX_DESTINATARIOS:
        raise budgets._erro(422, f"Use até {MAX_DESTINATARIOS} e-mails.")
    if ligado and not destinos:
        raise budgets._erro(422, "Informe quem recebe o e-mail.")
    if ligado and not assunto:
        raise budgets._erro(422, "Informe o assunto do e-mail.")
    if ligado and not texto:
        raise budgets._erro(422, "Informe o texto do e-mail.")
    if len(assunto) > MAX_ASSUNTO or any(ord(c) < 32 for c in assunto):
        raise budgets._erro(422, f"Assunto: use uma linha só, com até {MAX_ASSUNTO} caracteres.")
    if len(texto) > MAX_TEXTO:
        raise budgets._erro(422, f"Texto do e-mail: use até {MAX_TEXTO} caracteres.")
    if not _campos_certos(assunto):
        raise budgets._erro(422, "Assunto: use só os campos {{nome}}, {{gasto}}, {{limite}} e {{periodo}}.")
    if not _campos_certos(texto):
        raise budgets._erro(422, "Texto do e-mail: use só os campos {{nome}}, {{gasto}}, {{limite}} e {{periodo}}.")
    return {"enabled": ligado, "to": list(destinos.values()), "subject": assunto, "body": texto}


def _numero(valor: Decimal, dinheiro: bool, ingles: bool) -> str:
    texto = f"{valor:,.6f}" if dinheiro else f"{valor:,.0f}"
    if dinheiro:
        inteiro, _, casas = texto.partition(".")
        texto = f"{inteiro}.{casas.rstrip('0').ljust(2, '0')}"
    return texto if ingles else texto.translate(str.maketrans(",.", ".,"))


def _valores(db: Session, orcamento: BaboonAiBudget, gasto: Decimal, inicio: datetime) -> dict[str, str]:
    ingles = default_locale(db) == "en"
    dinheiro = orcamento.unit == "money"

    def quantia(valor: Decimal) -> str:
        numero = _numero(Decimal(valor), dinheiro, ingles)
        return f"{orcamento.currency} {numero}" if dinheiro else f"{numero} tokens"

    dia = inicio.replace(tzinfo=timezone.utc).astimezone(get_control_room_timezone())
    if orcamento.period == "month":
        periodo = dia.strftime("%Y-%m" if ingles else "%m/%Y")
    else:
        periodo = dia.strftime("%Y-%m-%d" if ingles else "%d/%m/%Y")
    nome = budgets.nome_do_alvo(db, orcamento) or ("Company" if ingles else "Empresa")
    return {
        "nome": " ".join(nome.split()), "gasto": quantia(gasto),
        "limite": quantia(orcamento.limit_value), "periodo": periodo,
    }


def _preencher(texto: str, valores: dict[str, str]) -> str:
    # Uma passada só: campo escrito dentro do nome do agente não é trocado.
    return _CAMPO.sub(lambda achado: valores.get(achado.group(1), achado.group(0)), texto)


# ============================================================
# ENVIO
# ============================================================

def _pode_tentar(inicio: datetime, agora: datetime):
    """Condição: ainda não avisou neste período, ou falhou e já esperou."""

    return or_(
        BaboonAiBudget.email_period.is_distinct_from(inicio),
        and_(
            BaboonAiBudget.email_attempts < MAX_TENTATIVAS,
            or_(
                and_(BaboonAiBudget.email_status == "failed",
                     BaboonAiBudget.email_attempted_at <= agora - INTERVALO),
                and_(BaboonAiBudget.email_status == "sending",
                     BaboonAiBudget.email_attempted_at <= agora - INTERVALO_PARADO),
            ),
        ),
    )


def _reservar(db: Session, budget_id: int, inicio: datetime, agora: datetime) -> bool:
    """Marca a vez de enviar. Só uma conferência consegue, mesmo ao mesmo tempo."""

    reservou = (
        db.query(BaboonAiBudget)
        .filter(BaboonAiBudget.id == budget_id, BaboonAiBudget.email_enabled.is_(True), _pode_tentar(inicio, agora))
        .update({
            BaboonAiBudget.email_attempts: case(
                (BaboonAiBudget.email_period == inicio, BaboonAiBudget.email_attempts + 1), else_=1),
            BaboonAiBudget.email_period: inicio,
            BaboonAiBudget.email_status: "sending",
            BaboonAiBudget.email_attempted_at: agora,
        }, synchronize_session=False)
    )
    db.commit()
    return bool(reservou)


def _enviar(db: Session, destinos: list[str], assunto: str, texto: str) -> tuple[int, str]:
    """Quantos e-mails saíram e o motivo da última falha, sem endereço nem segredo."""

    try:
        servidor = mailer.mail_server(db)
    except HTTPException:
        return 0, "configuracao"
    finally:
        db.commit()  # não segura o banco enquanto o servidor de e-mail responde
    enviados, motivo = 0, "-"
    for destino in destinos:
        try:
            send_mail(servidor, to=destino, subject=assunto, text=texto)
            enviados += 1
        except MailError as erro:
            motivo = f"{erro.kind}, smtp={erro.smtp_code or '-'}"
        except Exception as erro:  # noqa: BLE001 - um destino não derruba os outros
            motivo = type(erro).__name__
    return enviados, motivo


def _avisar_um(db: Session, budget_id: int, agora: datetime) -> bool:
    orcamento = db.get(BaboonAiBudget, budget_id)
    if orcamento is None:
        return False
    inicio = budgets.inicio_do_periodo(orcamento.period, agora)
    if not db.query(BaboonAiBudget.id).filter(BaboonAiBudget.id == budget_id, _pode_tentar(inicio, agora)).first():
        return False
    gasto = budgets.gasto_no_periodo(db, orcamento, agora)
    if gasto < orcamento.limit_value:
        return False
    valores = _valores(db, orcamento, gasto, inicio)
    destinos = list(orcamento.email_to or [])
    assunto = _preencher(orcamento.email_subject or "", valores)
    texto = _preencher(orcamento.email_body or "", valores)
    if not _reservar(db, budget_id, inicio, agora):
        return False

    enviados, motivo = _enviar(db, destinos, assunto, texto)
    situacao = "sent" if enviados == len(destinos) else "partial" if enviados else "failed"
    # Se alguém mudou o orçamento durante o envio, o estado novo vale.
    db.query(BaboonAiBudget).filter(
        BaboonAiBudget.id == budget_id, BaboonAiBudget.email_period == inicio,
        BaboonAiBudget.email_status == "sending", BaboonAiBudget.email_attempted_at == agora,
    ).update({BaboonAiBudget.email_status: situacao}, synchronize_session=False)
    db.commit()
    completo = situacao == "sent"
    log_event(
        "E-mail de orçamento de IA enviado" if completo
        else f"E-mail de orçamento de IA falhou (enviados: {enviados} de {len(destinos)}, motivo: {motivo})",
        event="ai_budget.email", category="INTEGRATION", component="baboon",
        status="success" if completo else "failed", action="send",
        resource_type="ai_budget", resource_id=budget_id,
        level=logging.INFO if completo else logging.WARNING,
    )
    return enviados > 0


def verificar_orcamentos(abrir_sessao, agora: datetime | None = None) -> int:
    """Confere os orçamentos com e-mail ligado. Devolve quantos avisaram."""

    agora = agora or datetime.utcnow()
    avisados = 0
    with abrir_sessao() as db:
        if not mailer.is_ready(db):
            return 0
        ligados = db.query(BaboonAiBudget.id).filter(
            BaboonAiBudget.email_enabled.is_(True)).order_by(BaboonAiBudget.id).all()
        for (numero,) in ligados:
            try:
                avisados += _avisar_um(db, numero, agora)
            except Exception as erro:  # noqa: BLE001 - um orçamento não para os outros
                db.rollback()
                logger.error(
                    "Falha ao conferir o orçamento de IA",
                    extra={"event": "ai_budget.email_check_failed", "status": "error",
                           "resource_id": numero, "error_type": type(erro).__name__},
                )
    return avisados


# ============================================================
# DISPARO
# ============================================================

def _trabalhar() -> None:
    global _thread

    while True:
        with _lock:
            if not _pendentes:
                _thread = None
                return
            pedido = _pendentes.pop(min(_pendentes))
        try:
            verificar_orcamentos(*pedido)
        except Exception as erro:  # noqa: BLE001 - o próximo uso confere de novo
            logger.error(
                "Falha ao conferir os orçamentos de IA",
                extra={"event": "ai_budget.email_check_failed", "status": "error",
                       "error_type": type(erro).__name__},
            )


def _disparar(abrir_sessao, agora: datetime) -> None:
    """Uma conferência por vez. Uso que chega no meio pede só mais uma volta."""

    global _thread

    dia = budgets.inicio_do_periodo("day", agora)
    with _lock:
        anterior = _pendentes.get(dia)
        if anterior is None or anterior[1] < agora:
            _pendentes[dia] = (abrir_sessao, agora)
        if _thread is None:
            _thread = threading.Thread(target=_trabalhar, name="ai-budget-email", daemon=True)
            _thread.start()


def conferir_depois_do_uso(db: Session, agora: datetime) -> None:
    """Chamado depois de gravar o uso. Não espera o envio e nunca levanta erro."""

    try:
        # Nunca a sessão da pergunta: ela pode estar no meio de outra coisa.
        abrir_sessao = sessionmaker(bind=db.get_bind())
        with abrir_sessao() as sessao:
            ligado = sessao.query(BaboonAiBudget.id).filter(BaboonAiBudget.email_enabled.is_(True)).first()
        if ligado:
            _disparar(abrir_sessao, agora)
    except Exception as erro:  # noqa: BLE001 - o aviso nunca derruba a pergunta
        logger.error(
            "Falha ao conferir os orçamentos de IA",
            extra={"event": "ai_budget.email_check_failed", "status": "error", "error_type": type(erro).__name__},
        )
