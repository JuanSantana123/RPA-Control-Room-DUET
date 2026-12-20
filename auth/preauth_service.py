"""Desafios curtos e de uso único para concluir o acesso antes da sessão."""

from __future__ import annotations

import hashlib
import secrets
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from models import UserAuthChallenge


DEFAULT_LIFETIME_MINUTES = 10


class ChallengeError(RuntimeError):
    """Desafio ausente, expirado, consumido ou incompatível com a etapa."""


def _token_hash(token: str) -> str:
    if not isinstance(token, str) or len(token) < 32 or not token.isascii():
        raise ChallengeError("Desafio de acesso inválido.")
    return hashlib.sha256(token.encode("ascii")).hexdigest()


def issue_challenge(
    db: Session,
    user_id: int,
    phase: str,
    *,
    lifetime_minutes: int = DEFAULT_LIFETIME_MINUTES,
) -> str:
    now = datetime.utcnow()
    db.query(UserAuthChallenge).filter(
        UserAuthChallenge.user_id == user_id,
        UserAuthChallenge.consumed_at.is_(None),
    ).update({UserAuthChallenge.consumed_at: now}, synchronize_session=False)

    token = secrets.token_urlsafe(32)
    db.add(
        UserAuthChallenge(
            token_hash=_token_hash(token),
            user_id=user_id,
            phase=phase,
            expires_at=now + timedelta(minutes=lifetime_minutes),
            attempts=0,
        )
    )
    db.commit()
    return token


def resolve_challenge(
    db: Session,
    token: str,
    *,
    expected_phases: set[str] | None = None,
) -> UserAuthChallenge:
    challenge = (
        db.query(UserAuthChallenge)
        .filter(UserAuthChallenge.token_hash == _token_hash(token))
        .populate_existing()
        .with_for_update()
        .one_or_none()
    )
    if challenge is None or challenge.consumed_at is not None:
        raise ChallengeError("Desafio de acesso inválido ou já utilizado.")
    if challenge.expires_at <= datetime.utcnow():
        challenge.consumed_at = datetime.utcnow()
        db.commit()
        raise ChallengeError("O desafio de acesso expirou.")
    if expected_phases is not None and challenge.phase not in expected_phases:
        raise ChallengeError("O desafio não pertence a esta etapa de acesso.")
    return challenge


def find_challenge_user(db: Session, token: str) -> int:
    """Dono do desafio, sem travar: quem chama trava a pessoa primeiro."""

    user_id = (
        db.query(UserAuthChallenge.user_id).filter(UserAuthChallenge.token_hash == _token_hash(token)).scalar()
    )
    if user_id is None:
        raise ChallengeError("Desafio de acesso inválido ou já utilizado.")
    return user_id


def rotate_challenge_token(challenge: UserAuthChallenge) -> str:
    """Troca só o token do desafio; quem chama confirma a transação."""

    token = secrets.token_urlsafe(32)
    challenge.token_hash = _token_hash(token)
    return token


def advance_challenge(db: Session, challenge: UserAuthChallenge, phase: str) -> None:
    challenge.phase = phase
    challenge.attempts = 0
    challenge.expires_at = datetime.utcnow() + timedelta(minutes=DEFAULT_LIFETIME_MINUTES)
    db.commit()


def record_failed_attempt(
    db: Session,
    challenge: UserAuthChallenge,
    *,
    maximum_attempts: int = 5,
) -> bool:
    challenge.attempts += 1
    exhausted = challenge.attempts >= maximum_attempts
    if exhausted:
        challenge.consumed_at = datetime.utcnow()
    db.commit()
    return exhausted


def consume_challenge(db: Session, challenge: UserAuthChallenge) -> None:
    challenge.consumed_at = datetime.utcnow()
    db.commit()
