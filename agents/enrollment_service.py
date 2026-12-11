"""Emissão e consumo seguro do vínculo inicial de um SAVANNAZ Cheetah."""

from __future__ import annotations

import hashlib
import secrets
from datetime import timedelta

from sqlalchemy import text
from sqlalchemy.orm import Session

from agents.bootstrap_service import montar_bootstrap_agent
from agents.repository import buscar_agent_por_id_para_atualizacao
from core.timezone import local_now_naive
from core.tls_pinning import TlsPinningError, normalizar_fingerprint
from models import AgentEnrollmentGrant


ENROLLMENT_GRANT_TTL = timedelta(hours=24)
PUBLIC_ENROLLMENT_ERROR = "Convite de instalação inválido ou expirado."


class AgentEnrollmentError(ValueError):
    """Falha pública e deliberadamente indistinguível no vínculo inicial."""


def _hash_grant(grant: str) -> str:
    normalized = grant.strip() if isinstance(grant, str) else ""
    if len(normalized) < 32:
        raise AgentEnrollmentError(PUBLIC_ENROLLMENT_ERROR)
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def latest_enrollment_grant(agent_id: str, db: Session):
    """Retorna o convite mais recente sem expor seu valor em plaintext."""

    return (
        db.query(AgentEnrollmentGrant)
        .filter(AgentEnrollmentGrant.agent_id == agent_id)
        .order_by(
            AgentEnrollmentGrant.created_at.desc(),
            AgentEnrollmentGrant.id.desc(),
        )
        .first()
    )


def invalidate_enrollment_grants(
    agent_id: str,
    db: Session,
    *,
    now=None,
) -> int:
    """Inutiliza convites ativos na transação atual, sem realizar commit."""

    invalidated_at = now or local_now_naive()
    return (
        db.query(AgentEnrollmentGrant)
        .filter(
            AgentEnrollmentGrant.agent_id == agent_id,
            AgentEnrollmentGrant.consumed_at.is_(None),
        )
        .update(
            {AgentEnrollmentGrant.consumed_at: invalidated_at},
            synchronize_session="fetch",
        )
    )


def issue_enrollment_grant(agent_id: str, db: Session) -> str:
    """Cria um convite de alta entropia e persiste somente sua impressão digital."""
    now = local_now_naive()
    if db.get_bind().dialect.name == "postgresql":
        # Serializa emissões do mesmo Device entre processos e servidores.
        db.execute(
            text("SELECT pg_advisory_xact_lock(hashtext(:agent_id))"),
            {"agent_id": agent_id},
        )
    invalidate_enrollment_grants(agent_id, db, now=now)

    plaintext = f"ceg_{secrets.token_urlsafe(32)}"
    db.add(AgentEnrollmentGrant(
        grant_hash=_hash_grant(plaintext),
        agent_id=agent_id,
        expires_at=now + ENROLLMENT_GRANT_TTL,
        created_at=now,
    ))
    db.flush()
    return plaintext


def redeem_enrollment_grant(
    grant: str,
    port: int,
    db: Session,
    *,
    tls_cert_sha256: str | None = None,
) -> dict[str, object]:
    """Consome atomicamente um convite e entrega o bootstrap uma única vez."""
    if isinstance(port, bool) or not isinstance(port, int) or not 1024 <= port <= 65535:
        raise AgentEnrollmentError(PUBLIC_ENROLLMENT_ERROR)
    certificado_device = None
    if tls_cert_sha256 is not None:
        try:
            certificado_device = normalizar_fingerprint(tls_cert_sha256)
        except TlsPinningError as error:
            raise AgentEnrollmentError(PUBLIC_ENROLLMENT_ERROR) from error

    grant_hash = _hash_grant(grant)
    grant_query = db.query(AgentEnrollmentGrant).filter(
        AgentEnrollmentGrant.grant_hash == grant_hash,
    )
    agent_id = grant_query.with_entities(AgentEnrollmentGrant.agent_id).scalar()
    if agent_id is None:
        raise AgentEnrollmentError(PUBLIC_ENROLLMENT_ERROR)

    # Emissão e cancelamento travam o dispositivo antes de alterar o convite.
    agent = buscar_agent_por_id_para_atualizacao(db, agent_id)
    if agent is None or agent.is_active != 1:
        raise AgentEnrollmentError(PUBLIC_ENROLLMENT_ERROR)

    record = grant_query.populate_existing().with_for_update().one_or_none()
    now = local_now_naive()
    if record is None or record.consumed_at is not None or record.expires_at <= now:
        raise AgentEnrollmentError(PUBLIC_ENROLLMENT_ERROR)

    # A porta local é descoberta pelo próprio instalador. Persisti-la na mesma
    # transação que consome o convite impede divergência entre Lion e Cheetah.
    agent.port = port
    # Cada instalação gera um certificado novo; o anterior deixa de valer.
    agent.tls_cert_sha256 = certificado_device
    record.consumed_at = now
    bootstrap = montar_bootstrap_agent(agent)
    db.commit()
    return bootstrap
