"""Segundo passo por código enviado por e-mail.

O código vive na linha do desafio de acesso: só o HMAC dele fica no
banco. Reenviar usa a mesma linha, então não devolve tentativas. A
ordem de travas é sempre pessoa e depois desafio.
"""

from __future__ import annotations

import json
import logging
import secrets
from collections.abc import Callable
from datetime import datetime, timedelta

from fastapi import HTTPException
from sqlalchemy.orm import Session

from auth.authentication_audit import (
    registrar_codigo_email_enviado,
    registrar_codigo_email_nao_enviado,
    registrar_codigo_mfa_recusado,
    registrar_codigo_recuperacao_usado,
)
from auth.mfa_security import (
    IdentitySecurityError,
    consume_recovery_code,
    email_code_matches,
    hash_email_code,
)
from auth.preauth_service import (
    ChallengeError,
    consume_challenge,
    find_challenge_user,
    issue_challenge,
    record_failed_attempt,
    resolve_challenge,
    rotate_challenge_token,
)
from auth.secure_access_service import SecureAccessError, create_browser_session
from core.locale_settings import effective_locale
from mailer.service import get_settings, mail_server
from mailer.transport import MailError, send_mail
from models import User, UserAuthChallenge

logger = logging.getLogger(__name__)

PHASE = "email_code"
MAXIMUM_SENDS_PER_HOUR = 10
# Depois que o código vence, ainda dá para pedir outro na mesma tela.
GRACE_MINUTES = 10


def mask_email(address: str | None) -> str:
    local, _, domain = (address or "").partition("@")
    return f"{local[:1]}***@{domain}" if domain else ""


def _rules(db: Session) -> tuple[int, int, int]:
    """(validade em minutos, tentativas, espera em segundos)."""

    row = get_settings(db)
    return (row.code_minutes, row.code_attempts, row.resend_seconds) if row else (10, 5, 60)


def _lock_user(db: Session, user_id: int) -> User:
    user = (
        db.query(User)
        .filter(User.id == user_id, User.is_active == 1)
        .populate_existing()
        .with_for_update()
        .one_or_none()
    )
    if user is None or user.second_factor != "email":
        db.rollback()
        raise SecureAccessError("Não foi possível continuar o acesso.")
    return user


def _open(db: Session, token: str) -> tuple[UserAuthChallenge, User]:
    user = _lock_user(db, find_challenge_user(db, token))
    try:
        return resolve_challenge(db, token, expected_phases={PHASE}), user
    except ChallengeError:
        db.rollback()
        raise


def _seconds_until(moment: datetime, now: datetime) -> int:
    return max(0, int((moment - now).total_seconds() + 0.999))


def _has_live_code(challenge: UserAuthChallenge, now: datetime) -> bool:
    return bool(
        challenge.email_code_hash and challenge.email_code_expires_at and challenge.email_code_expires_at > now
    )


def _wait_seconds(db: Session, user_id: int, resend_seconds: int, now: datetime) -> int:
    """Quanto falta para poder enviar outro código a esta pessoa."""

    recent = (
        db.query(UserAuthChallenge.email_sent_at, UserAuthChallenge.email_sends)
        .filter(UserAuthChallenge.user_id == user_id, UserAuthChallenge.email_sent_at > now - timedelta(hours=1))
        .order_by(UserAuthChallenge.email_sent_at)
        .all()
    )
    if not recent:
        return 0
    wait = _seconds_until(recent[-1][0] + timedelta(seconds=resend_seconds), now)
    if sum(sends for _, sends in recent) >= MAXIMUM_SENDS_PER_HOUR:
        wait = max(wait, _seconds_until(recent[0][0] + timedelta(hours=1), now))
    return wait


def _state(db: Session, user: User, challenge: UserAuthChallenge, message: str) -> dict:
    now = datetime.utcnow()
    live = _has_live_code(challenge, now)
    return {
        "status": "email_code_required",
        "next_step": "email_code_required",
        "message": message,
        "email_hint": mask_email(user.email),
        "email_sent": live,
        "resend_in": _wait_seconds(db, user.id, _rules(db)[2], now),
        "code_expires_in": _seconds_until(challenge.email_code_expires_at, now) if live else 0,
    }


def _code_message(code: str, minutes: int, locale: str) -> dict[str, str]:
    """Assunto e texto no idioma da pessoa: o e-mail não passa pelo navegador."""

    if locale == "en":
        return {
            "subject": "SAVANNAZ access code",
            "text": (
                f"Your SAVANNAZ access code is {code}.\n\n"
                f"It is valid for {minutes} minute{'s' if minutes != 1 else ''} and can only be used once.\n"
                "If you did not try to sign in, change your password and tell the administrator.\n"
            ),
        }
    return {
        "subject": "Código de acesso do SAVANNAZ",
        "text": (
            f"Seu código de acesso ao SAVANNAZ é {code}.\n\n"
            f"Ele vale por {minutes} minuto{'s' if minutes != 1 else ''} e só pode ser usado uma vez.\n"
            "Se você não tentou entrar, troque sua senha e avise o administrador.\n"
        ),
    }


def deliver_to_user(db: Session, user: User, compose: Callable[[str], dict[str, str]]) -> str | None:
    """Envia no idioma da pessoa, sem segurar transação. Devolve o motivo controlado da falha."""

    try:
        server, address = mail_server(db), user.email
        message = compose(effective_locale(db, user))
        db.commit()
        if not address:
            return "address"
        send_mail(server, to=address, **message)
        return None
    except MailError as error:
        return error.kind
    except HTTPException as error:
        return f"settings_{error.status_code}"
    except Exception as error:
        # O acesso não pode quebrar nem mostrar detalhe por causa do e-mail.
        logger.error("E-mail de acesso: falha inesperada no envio (%s).", type(error).__name__)
        return "unexpected"


def _deliver(db: Session, user: User, code: str, minutes: int) -> str | None:
    return deliver_to_user(db, user, lambda locale: _code_message(code, minutes, locale))


def _send(db: Session, user: User, challenge: UserAuthChallenge) -> dict:
    minutes, _, resend_seconds = _rules(db)
    now = datetime.utcnow()
    wait = _wait_seconds(db, user.id, resend_seconds, now)
    if wait:
        message = (
            f"O código já enviado para {mask_email(user.email)} ainda vale."
            if _has_live_code(challenge, now)
            else "Aguarde para pedir outro código."
        )
        state = _state(db, user, challenge, message)
        db.commit()
        return state

    code = f"{secrets.randbelow(1_000_000):06d}"
    try:
        code_hash = hash_email_code(challenge.id, user.id, code)
    except IdentitySecurityError:
        db.rollback()
        raise
    # Grava antes de enviar: dois pedidos juntos não enviam dois códigos.
    challenge.email_code_hash = code_hash
    challenge.email_code_expires_at = now + timedelta(minutes=minutes)
    challenge.expires_at = now + timedelta(minutes=minutes + GRACE_MINUTES)
    challenge.email_sent_at = now
    challenge.email_sends = (challenge.email_sends or 0) + 1
    db.commit()

    failure = _deliver(db, user, code, minutes)
    if failure is None:
        registrar_codigo_email_enviado(user_id=user.id, username=user.username)
        state = _state(db, user, challenge, f"Enviamos um código para {mask_email(user.email)}.")
        db.commit()
        return state

    # Falhou: o código não chegou, então não vale nem conta no limite. A
    # espera continua, para não martelar o servidor de e-mail.
    db.query(UserAuthChallenge).filter(
        UserAuthChallenge.id == challenge.id, UserAuthChallenge.email_code_hash == code_hash
    ).update(
        {
            UserAuthChallenge.email_code_hash: None,
            UserAuthChallenge.email_code_expires_at: None,
            UserAuthChallenge.email_sends: UserAuthChallenge.email_sends - 1,
        },
        synchronize_session=False,
    )
    db.commit()
    db.refresh(challenge)
    registrar_codigo_email_nao_enviado(user_id=user.id, username=user.username, motivo=failure)
    state = _state(
        db, user, challenge, "Não foi possível enviar o código agora. Tente de novo ou fale com o administrador."
    )
    db.commit()
    return state


def start_email_code(db: Session, user: User) -> tuple[str, dict]:
    """Senha certa: devolve o desafio e o que mostrar na tela.

    Quem entra de novo com um código ainda válido continua na mesma
    linha, com as mesmas tentativas, e só troca o token do cookie.
    """

    user = _lock_user(db, user.id)
    now = datetime.utcnow()
    current = (
        db.query(UserAuthChallenge)
        .filter(
            UserAuthChallenge.user_id == user.id,
            UserAuthChallenge.phase == PHASE,
            UserAuthChallenge.consumed_at.is_(None),
            UserAuthChallenge.expires_at > now,
        )
        .order_by(UserAuthChallenge.id.desc())
        .populate_existing()
        .with_for_update()
        .first()
    )
    if current is not None and _has_live_code(current, now) and _wait_seconds(db, user.id, _rules(db)[2], now):
        token = rotate_challenge_token(current)
    else:
        token = issue_challenge(db, user.id, PHASE)
        user = _lock_user(db, user.id)
        current = resolve_challenge(db, token, expected_phases={PHASE})
    return token, _send(db, user, current)


def resend_email_code(db: Session, token: str) -> dict:
    challenge, user = _open(db, token)
    return _send(db, user, challenge)


def verify_email_code(db: Session, token: str, code: str) -> str:
    """Confere o código e abre a sessão do navegador."""

    challenge, user = _open(db, token)
    code = code.strip()
    accepted = _has_live_code(challenge, datetime.utcnow()) and email_code_matches(
        challenge.id, user.id, code, challenge.email_code_hash
    )
    if not accepted and user.mfa_recovery_codes_hashes:
        # Quem já teve autenticador guardou códigos de recuperação.
        remaining = consume_recovery_code(code, json.loads(user.mfa_recovery_codes_hashes))
        if remaining is not None:
            user.mfa_recovery_codes_hashes = json.dumps(remaining, separators=(",", ":"))
            accepted = True
            registrar_codigo_recuperacao_usado(user_id=user.id, username=user.username, restantes=len(remaining))
    if not accepted:
        if not challenge.email_code_hash:
            db.rollback()
            raise SecureAccessError("Peça um código novo para continuar.")
        maximum = _rules(db)[1]
        exhausted = record_failed_attempt(db, challenge, maximum_attempts=maximum)
        registrar_codigo_mfa_recusado(
            user_id=user.id, username=user.username, tentativa=int(challenge.attempts), maximo=maximum, etapa=PHASE,
        )
        if exhausted:
            raise SecureAccessError("Muitas tentativas. Entre novamente para continuar.")
        raise SecureAccessError("O código informado é inválido ou expirou.")

    challenge.email_code_hash = None
    consume_challenge(db, challenge)
    return create_browser_session(db, user)
