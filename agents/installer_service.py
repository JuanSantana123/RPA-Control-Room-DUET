"""Geração segura e determinística do instalador SAVANNAZ Cheetah."""

from __future__ import annotations

import logging
import ipaddress
import json
import re
import socket
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

from fastapi.responses import FileResponse
from fastapi.responses import JSONResponse
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session
from starlette.background import BackgroundTask

from agents.bootstrap_service import CONTROL_ROOM_URL
from agents.enrollment_service import issue_enrollment_grant
from agents.repository import buscar_agent_por_id_para_atualizacao
from core.tls_pinning import fingerprint_certificado_lion
from installer_tooling.windows.cheetah.build_installer import build_cheetah_installer
from installer_tooling.windows.cheetah.config import CheetahInstallerConfig
from installer_tooling.windows.cheetah.config import is_trusted_private_endpoint


logger = logging.getLogger("control_room")
BASE_DIR = Path(__file__).resolve().parents[1]
NO_STORE_HEADERS = {
    "Cache-Control": "no-store, private, max-age=0",
    "Pragma": "no-cache",
    "X-Content-Type-Options": "nosniff",
}


def _installed_version() -> str:
    """Lê a versão imutável gravada no bundle; mantém fallback apenas no DEV."""
    try:
        payload = json.loads((BASE_DIR / "version.json").read_text(encoding="utf-8"))
        version = str(payload.get("version", "")).strip()
        if re.fullmatch(r"\d+\.\d+\.\d+(?:[-+][0-9A-Za-z.-]+)?", version):
            return version
    except (OSError, ValueError, TypeError):
        pass
    return "1.0.0"


def _is_loopback_host(hostname: str) -> bool:
    normalized = hostname.strip().casefold()
    if normalized == "localhost":
        return True
    try:
        return ipaddress.ip_address(normalized).is_loopback
    except ValueError:
        return False


def _normalized_endpoint_host(hostname: str) -> str:
    normalized = hostname.strip().casefold()
    try:
        address = ipaddress.ip_address(normalized)
        if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped:
            address = address.ipv4_mapped
        return address.compressed.casefold()
    except ValueError:
        return normalized


def _local_endpoint_hosts() -> frozenset[str]:
    """Descobre nomes e endereços desta máquina sem confiar no header Host."""

    endpoints = {"localhost", "127.0.0.1", "::1"}
    names: set[str] = set()
    for value in (socket.gethostname(), socket.getfqdn()):
        normalized = _normalized_endpoint_host(value)
        if normalized:
            names.add(normalized)
            names.add(normalized.split(".", 1)[0])
    endpoints.update(names)
    for name in tuple(names):
        try:
            for result in socket.getaddrinfo(name, None):
                address = _normalized_endpoint_host(result[4][0])
                if is_trusted_private_endpoint(address):
                    endpoints.add(address)
        except (OSError, UnicodeError):
            continue
    return frozenset(endpoints)


def resolver_control_room_url(request_url: str | None = None) -> str:
    """Resolve a origem alcançável que será incorporada ao Cheetah personalizado."""
    configured = CONTROL_ROOM_URL.rstrip("/")
    try:
        configured_parsed = urlsplit(configured)
        configured_is_loopback = bool(
            configured_parsed.hostname and _is_loopback_host(configured_parsed.hostname)
        )
    except ValueError:
        return configured

    # A configuração explícita é a autoridade. A origem da requisição só é
    # necessária quando o Lion está anunciado como loopback, que não é
    # alcançável a partir de outro computador da LAN.
    if not configured_is_loopback:
        return configured

    candidate = (request_url or "").strip()
    if not candidate:
        return configured

    try:
        parsed = urlsplit(candidate)
        configured_port = configured_parsed.port or (443 if configured_parsed.scheme == "https" else 80)
        candidate_port = parsed.port or (443 if parsed.scheme == "https" else 80)
        if (
            parsed.scheme not in {"http", "https"}
            or not parsed.hostname
            or parsed.username
            or parsed.password
            or not is_trusted_private_endpoint(parsed.hostname)
            or _normalized_endpoint_host(parsed.hostname) not in _local_endpoint_hosts()
            or candidate_port != configured_port
        ):
            return configured
        # A comunicação sempre aponta para a origem do Control Room, nunca para
        # a rota HTTP que disparou o download.
        return urlunsplit((parsed.scheme, parsed.netloc, "", "", "")).rstrip("/")
    except ValueError:
        return configured


def _remover_instalador_apos_download(installer_path: str) -> None:
    """Remove somente o artefato efêmero associado à resposta concluída."""
    try:
        path = Path(installer_path).resolve()
        generated = (BASE_DIR / "generated_installers").resolve()
        if path.parent == generated and path.is_file():
            path.unlink()
    except OSError as error:
        logger.warning(
            "Não foi possível remover o instalador temporário",
            extra={"event": "agent_installer_cleanup_failed", "error_type": type(error).__name__},
        )


def gerar_instalador_agent_service(
    agent_id: str,
    db: Session,
    *,
    request_url: str | None = None,
):
    """Mantém o contrato HTTP existente e delega o build ao pipeline Cheetah."""
    try:
        # NOWAIT faz um segundo clique concorrente falhar de forma controlada,
        # em vez de invalidar silenciosamente o convite do primeiro download.
        agent = buscar_agent_por_id_para_atualizacao(db, agent_id, nowait=True)
    except OperationalError:
        db.rollback()
        return JSONResponse(
            status_code=409,
            content={
                "status": "error",
                "error_code": "installer_generation_in_progress",
                "message": "Já existe um instalador sendo gerado para este dispositivo.",
            },
            headers=NO_STORE_HEADERS,
        )
    if not agent:
        return JSONResponse(
            status_code=404,
            content={"status": "error", "message": "Dispositivo não encontrado."},
            headers=NO_STORE_HEADERS,
        )
    if agent.is_active != 1:
        return JSONResponse(
            status_code=409,
            content={"status": "error", "message": "O dispositivo não está ativo."},
            headers=NO_STORE_HEADERS,
        )

    try:
        enrollment_grant = issue_enrollment_grant(agent.agent_id, db)
        config = CheetahInstallerConfig(
            control_room_url=resolver_control_room_url(request_url),
            control_room_tls_sha256=fingerprint_certificado_lion() or "",
            enrollment_grant=enrollment_grant,
            runner_name=agent.name or agent.agent_id,
            agent_id=agent.agent_id,
            port=int(agent.port),
            rpa_directory=agent.rpa_directory,
            execution_username=agent.execution_username,
            execution_domain=agent.execution_domain,
        )
        output_dir = BASE_DIR / "generated_installers"
        artifact = build_cheetah_installer(
            config,
            output_dir,
            source_root=BASE_DIR,
            version=_installed_version(),
        )
        db.commit()
        logger.info(
            "Instalador SAVANNAZ Cheetah gerado",
            extra={
                "event": "agent_installer_generated",
                "agent_id": agent.agent_id,
                "artifact_sha256": artifact.sha256,
                "signature_status": artifact.signature_status,
            },
        )
        return FileResponse(
            path=str(artifact.path),
            media_type="application/octet-stream",
            filename=artifact.filename,
            headers=NO_STORE_HEADERS,
            background=BackgroundTask(_remover_instalador_apos_download, str(artifact.path)),
        )
    except Exception as error:
        db.rollback()
        # O token nunca é incluído na mensagem, no contexto ou na exceção pública.
        logger.exception(
            "Falha ao gerar instalador SAVANNAZ Cheetah",
            extra={
                "event": "agent_installer_generation_failed",
                "agent_id": agent_id,
                "error_type": type(error).__name__,
            },
        )
        return JSONResponse(
            status_code=500,
            content={
                "status": "error",
                "message": "Não foi possível gerar o instalador do Runner.",
            },
            headers=NO_STORE_HEADERS,
        )
