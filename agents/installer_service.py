"""Geração segura e determinística do instalador SAVANNAZ Cheetah."""

from __future__ import annotations

import logging
from pathlib import Path

from fastapi.responses import FileResponse
from sqlalchemy.orm import Session
from starlette.background import BackgroundTask

from agents.bootstrap_service import CONTROL_ROOM_URL
from agents.repository import buscar_agent_por_id
from agents.token_security import descriptografar_agent_token
from installer_tooling.windows.cheetah.build_installer import build_cheetah_installer
from installer_tooling.windows.cheetah.config import CheetahInstallerConfig


logger = logging.getLogger("control_room")
BASE_DIR = Path(__file__).resolve().parents[1]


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


def gerar_instalador_agent_service(agent_id: str, db: Session):
    """Mantém o contrato HTTP existente e delega o build ao pipeline Cheetah."""
    agent = buscar_agent_por_id(db, agent_id)
    if not agent:
        return {"status": "error", "message": "Agent não encontrado."}
    if agent.is_active != 1:
        return {"status": "error", "message": "Agent não está ativo."}

    try:
        token = descriptografar_agent_token(agent.agent_token_encrypted)
        config = CheetahInstallerConfig(
            control_room_url=CONTROL_ROOM_URL,
            enrollment_token=token,
            runner_name=agent.name or agent.agent_id,
            agent_id=agent.agent_id,
            port=int(agent.port),
            rpa_directory=agent.rpa_directory,
            execution_username=agent.execution_username,
            execution_domain=agent.execution_domain,
        )
        output_dir = BASE_DIR / "generated_installers"
        artifact = build_cheetah_installer(config, output_dir, source_root=BASE_DIR)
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
            background=BackgroundTask(_remover_instalador_apos_download, str(artifact.path)),
        )
    except Exception as error:
        # O token nunca é incluído na mensagem, no contexto ou na exceção pública.
        logger.exception(
            "Falha ao gerar instalador SAVANNAZ Cheetah",
            extra={
                "event": "agent_installer_generation_failed",
                "agent_id": agent_id,
                "error_type": type(error).__name__,
            },
        )
        return {
            "status": "error",
            "message": "Não foi possível gerar o instalador do Runner.",
        }
