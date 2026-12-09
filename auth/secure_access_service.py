"""Fluxos de primeiro acesso e segundo fator antes da sessão normal."""

from __future__ import annotations

import io
import json
import secrets
from datetime import datetime, timedelta

import qrcode
import qrcode.image.svg
from sqlalchemy.orm import Session

from auth.mfa_security import (
    consume_recovery_code,
    decrypt_identity_secret,
    encrypt_identity_secret,
    generate_recovery_codes,
    generate_totp_secret,
    hash_recovery_code,
    provisioning_uri,
    verify_totp,
)
from auth.preauth_service import (
    ChallengeError,
    advance_challenge,
    consume_challenge,
    record_failed_attempt,
    resolve_challenge,
)
from auth.security import gerar_hash_senha, validar_politica_senha, verificar_senha
from models import User, UserAuthChallenge, UserSession


class SecureAccessError(RuntimeError):
    """Erro de negócio seguro para o fluxo anterior à sessão."""


def _user_for_challenge(db: Session, challenge: UserAuthChallenge) -> User:
    user = (
        db.query(User)
        .filter(User.id == challenge.user_id, User.is_active == 1)
        .populate_existing()
        .with_for_update()
        .one_or_none()
    )
    if user is None:
        consume_challenge(db, challenge)
        raise SecureAccessError("Não foi possível continuar o acesso.")
    return user


def create_browser_session(db: Session, user: User) -> str:
    session_id = secrets.token_urlsafe(32)
    db.add(
        UserSession(
            session_id=session_id,
            user_id=user.id,
            expires_at=datetime.utcnow() + timedelta(hours=8),
            revoked=0,
        )
    )
    db.commit()
    return session_id


def change_initial_password(
    db: Session,
    challenge_token: str,
    new_password: str,
    confirmation: str,
) -> tuple[str, str | None]:
    challenge = resolve_challenge(db, challenge_token, expected_phases={"password_change"})
    user = _user_for_challenge(db, challenge)
    if new_password != confirmation:
        raise SecureAccessError("As senhas informadas não conferem.")
    valid, message = validar_politica_senha(new_password)
    if not valid:
        raise SecureAccessError(message or "A senha não atende à política de segurança.")
    if verificar_senha(new_password, user.password_hash):
        raise SecureAccessError("Escolha uma senha diferente da senha temporária.")

    user.password_hash = gerar_hash_senha(new_password)
    user.must_change_password = 0
    user.password_changed_at = datetime.utcnow()
    db.query(UserSession).filter(
        UserSession.user_id == user.id,
        UserSession.revoked == 0,
    ).update({UserSession.revoked: 1}, synchronize_session=False)

    next_phase = "mfa_enrollment" if user.mfa_required and not user.mfa_enabled else "mfa_verify" if user.mfa_enabled else "complete"
    if next_phase == "complete":
        consume_challenge(db, challenge)
        return next_phase, create_browser_session(db, user)
    else:
        advance_challenge(db, challenge, next_phase)
    return next_phase, None


def _qr_svg(uri: str) -> str:
    image = qrcode.make(uri, image_factory=qrcode.image.svg.SvgPathImage, box_size=7, border=2)
    stream = io.BytesIO()
    image.save(stream)
    return stream.getvalue().decode("utf-8")


def begin_mfa_enrollment(db: Session, challenge_token: str) -> dict[str, str]:
    challenge = resolve_challenge(db, challenge_token, expected_phases={"mfa_enrollment"})
    user = _user_for_challenge(db, challenge)
    if challenge.pending_secret_encrypted:
        secret = decrypt_identity_secret(challenge.pending_secret_encrypted)
    else:
        secret = generate_totp_secret()
        challenge.pending_secret_encrypted = encrypt_identity_secret(secret)
        db.commit()
    uri = provisioning_uri(secret, user.username)
    return {"secret": secret, "provisioning_uri": uri, "qr_svg": _qr_svg(uri)}


def confirm_mfa_enrollment(
    db: Session,
    challenge_token: str,
    code: str,
) -> list[str]:
    challenge = resolve_challenge(db, challenge_token, expected_phases={"mfa_enrollment"})
    user = _user_for_challenge(db, challenge)
    if not challenge.pending_secret_encrypted:
        raise SecureAccessError("Inicie novamente a configuração do autenticador.")
    secret = decrypt_identity_secret(challenge.pending_secret_encrypted)
    if not verify_totp(secret, code):
        exhausted = record_failed_attempt(db, challenge)
        if exhausted:
            raise SecureAccessError("Muitas tentativas. Entre novamente para continuar.")
        raise SecureAccessError("O código informado é inválido ou expirou.")

    recovery_codes = generate_recovery_codes()
    user.mfa_secret_encrypted = encrypt_identity_secret(secret)
    user.mfa_recovery_codes_hashes = json.dumps(
        [hash_recovery_code(value) for value in recovery_codes], separators=(",", ":")
    )
    user.mfa_enabled = 1
    user.mfa_required = 1
    user.mfa_enrolled_at = datetime.utcnow()
    challenge.pending_secret_encrypted = None
    advance_challenge(db, challenge, "recovery_ack")
    return recovery_codes


def acknowledge_recovery_codes(
    db: Session,
    challenge_token: str,
    acknowledged: bool,
) -> str:
    challenge = resolve_challenge(db, challenge_token, expected_phases={"recovery_ack"})
    if not acknowledged:
        raise SecureAccessError("Confirme que os códigos de recuperação foram salvos.")
    user = _user_for_challenge(db, challenge)
    consume_challenge(db, challenge)
    return create_browser_session(db, user)


def verify_second_factor(
    db: Session,
    challenge_token: str,
    code: str,
) -> str:
    challenge = resolve_challenge(db, challenge_token, expected_phases={"mfa_verify"})
    user = _user_for_challenge(db, challenge)
    if not user.mfa_enabled or not user.mfa_secret_encrypted:
        consume_challenge(db, challenge)
        raise SecureAccessError("A autenticação em dois fatores precisa ser configurada novamente.")

    secret = decrypt_identity_secret(user.mfa_secret_encrypted)
    accepted = verify_totp(secret, code)
    if not accepted:
        hashes = json.loads(user.mfa_recovery_codes_hashes or "[]")
        remaining = consume_recovery_code(code, hashes)
        if remaining is not None:
            user.mfa_recovery_codes_hashes = json.dumps(remaining, separators=(",", ":"))
            accepted = True
    if not accepted:
        exhausted = record_failed_attempt(db, challenge)
        if exhausted:
            raise SecureAccessError("Muitas tentativas. Entre novamente para continuar.")
        raise SecureAccessError("O código informado é inválido ou expirou.")

    consume_challenge(db, challenge)
    return create_browser_session(db, user)
