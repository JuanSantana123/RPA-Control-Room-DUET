"""Senha inicial do usuário: o Lion gera, entrega e vence em minutos.

``users.initial_password_expires_at`` é o único marcador de "aguardando
primeiro acesso": preenchido ao emitir, vazio quando a pessoa cria a
própria senha. A senha em si só existe no e-mail ou na resposta única.
"""

from __future__ import annotations

import logging
import secrets
import string
from datetime import datetime, timedelta

from fastapi import HTTPException
from sqlalchemy.orm import Session

from auth.email_code_service import deliver_to_user, mask_email
from auth.rbac_safety import obter_permission_ids_usuario
from auth.security import gerar_hash_senha, validar_politica_senha
from core.event_logger import log_event
from mailer.service import is_ready
from models import User, UserAuthChallenge, UserSession
from schemas.auth import InitialPasswordRequest

VALID_MINUTES = 15
RESEND_SECONDS = 60
# Sem 0/O, 1/l/I: a pessoa pode ter de digitar a senha.
_ALPHABET = "".join(c for c in string.ascii_letters + string.digits if c not in "0O1lI")


def generate_initial_password() -> str:
    while True:
        password = "-".join("".join(secrets.choice(_ALPHABET) for _ in range(4)) for _ in range(4))
        if validar_politica_senha(password)[0]:
            return password


def first_access_state(user: User, now: datetime) -> str | None:
    if user.initial_password_expires_at is None:
        return None
    return "pending" if user.initial_password_expires_at > now else "expired"


def initial_password_expired(user: User) -> bool:
    return first_access_state(user, datetime.utcnow()) == "expired"


def start_initial_password(user: User, password: str) -> None:
    """Marca a senha como provisória. Quem chama confirma a transação."""

    user.password_hash = gerar_hash_senha(password)
    user.must_change_password = 1
    user.initial_password_expires_at = datetime.utcnow() + timedelta(minutes=VALID_MINUTES)


def _message(username: str, password: str, locale: str) -> dict[str, str]:
    if locale == "en":
        return {
            "subject": "Your SAVANNAZ access",
            "text": (
                "A SAVANNAZ user was created for you.\n\n"
                f"Username: {username}\n"
                f"Initial password: {password}\n\n"
                f"The password is valid for {VALID_MINUTES} minutes. On your first sign-in you create your own.\n"
                "If it expires, ask the administrator to send another one.\n"
            ),
        }
    return {
        "subject": "Seu acesso ao SAVANNAZ",
        "text": (
            "Um usuário do SAVANNAZ foi criado para você.\n\n"
            f"Usuário: {username}\n"
            f"Senha inicial: {password}\n\n"
            f"A senha vale por {VALID_MINUTES} minutos. No primeiro acesso você cria a sua própria.\n"
            "Se ela vencer, peça ao administrador para enviar outra.\n"
        ),
    }


def _audit(actor: User | None, user: User, message: str, *, delivered: bool) -> None:
    log_event(
        message,
        event="user.initial_password.issued" if delivered else "user.initial_password.send_failed",
        category="SECURITY",
        component="users",
        status="success" if delivered else "failed",
        actor_user_id=actor.id if actor else None,
        actor_username=actor.username if actor else None,
        action="initial_password",
        resource_type="user",
        resource_id=user.id,
        resource_name=user.username,
        ui_visible=True,
        level=logging.INFO if delivered else logging.WARNING,
    )


def deliver_initial_password(db: Session, user: User, password: str, actor: User | None, *, by_email: bool) -> dict:
    """Entrega uma senha já gravada e confirmada no banco."""

    if not by_email:
        _audit(actor, user, "Senha inicial criada e mostrada ao administrador", delivered=True)
        return {"delivery": "shown", "password": password, "expires_in_minutes": VALID_MINUTES}

    issued_hash, username = user.password_hash, user.username
    failure = deliver_to_user(db, user, lambda locale: _message(username, password, locale))
    if failure is not None:
        # Não chegou: a senha deixa de valer e dá para enviar outra na hora.
        # A condição no hash preserva uma senha emitida nesse meio-tempo.
        db.query(User).filter(User.id == user.id, User.password_hash == issued_hash).update(
            {User.initial_password_expires_at: datetime.utcnow()}, synchronize_session=False)
        db.commit()
        _audit(actor, user, f"Senha inicial não enviada por e-mail (motivo: {failure})", delivered=False)
    else:
        _audit(actor, user, "Senha inicial enviada por e-mail", delivered=True)
    return {
        "delivery": "email_failed" if failure else "email_sent",
        "email_hint": mask_email(user.email),
        "expires_in_minutes": VALID_MINUTES,
    }


def reissue_initial_password(db: Session, user_id: int, request: InitialPasswordRequest, actor: User) -> dict:
    """Cria outra senha inicial; a anterior deixa de valer."""

    user = db.query(User).filter(User.id == user_id).populate_existing().with_for_update().one_or_none()
    if user is None:
        raise HTTPException(status_code=404, detail="Usuário não encontrado.")
    # Ver ou redirecionar a senha de quem pode mais seria tomar a conta.
    if not obter_permission_ids_usuario(user, db) <= obter_permission_ids_usuario(actor, db):
        raise HTTPException(
            status_code=403, detail="Você não pode alterar o acesso de quem tem mais permissões que você.")
    if user.is_active != 1:
        raise HTTPException(status_code=409, detail="Ative o usuário antes de criar outra senha inicial.")
    if user.initial_password_expires_at is None:
        raise HTTPException(status_code=409, detail="Este usuário já fez o primeiro acesso.")

    by_email = request.delivery == "email"
    if by_email:
        if not user.email:
            raise HTTPException(status_code=409, detail="Este usuário não tem e-mail cadastrado.")
        if not is_ready(db):
            raise HTTPException(
                status_code=409, detail="O envio de e-mail não está configurado e testado em Administração > Configurações.")
        issued_at = user.initial_password_expires_at - timedelta(minutes=VALID_MINUTES)
        if datetime.utcnow() < issued_at + timedelta(seconds=RESEND_SECONDS):
            raise HTTPException(status_code=429, detail="Aguarde um minuto para enviar outra senha inicial.")

    password = generate_initial_password()
    start_initial_password(user, password)
    db.query(UserSession).filter(UserSession.user_id == user.id, UserSession.revoked == 0).update(
        {UserSession.revoked: 1}, synchronize_session=False)
    db.query(UserAuthChallenge).filter(
        UserAuthChallenge.user_id == user.id, UserAuthChallenge.consumed_at.is_(None)
    ).update({UserAuthChallenge.consumed_at: datetime.utcnow()}, synchronize_session=False)
    db.commit()
    return {"status": "success",
            "initial_password": deliver_initial_password(db, user, password, actor, by_email=by_email)}
