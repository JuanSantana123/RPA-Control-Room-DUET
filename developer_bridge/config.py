from __future__ import annotations

import os
from pathlib import Path

from core.legacy_compat import LEGACY_LOCAL_ROOT_NAME, LEGACY_WORKSPACE_METADATA_NAME


WORKSPACE_METADATA_NAME = ".savannaz"


def _local_app_data() -> Path:
    value = os.environ.get("LOCALAPPDATA")

    if value:
        return Path(value)

    return Path.home() / ".savannaz"


def resolve_local_root(base: Path) -> Path:
    canonical = base / "SAVANNAZ"
    legacy = base / LEGACY_LOCAL_ROOT_NAME
    if not canonical.exists() and legacy.exists():
        legacy.replace(canonical)
    return canonical


def resolve_workspace_metadata_root(workspace: Path) -> Path:
    canonical = workspace / WORKSPACE_METADATA_NAME
    legacy = workspace / LEGACY_WORKSPACE_METADATA_NAME
    if not canonical.exists() and legacy.exists():
        legacy.replace(canonical)
    return canonical


SAVANNAZ_LOCAL_ROOT = resolve_local_root(_local_app_data())
WORKSPACES_ROOT = SAVANNAZ_LOCAL_ROOT / "Workspaces"
DEVELOPER_TOOLS_ROOT = SAVANNAZ_LOCAL_ROOT / "DeveloperTools"
LOG_FILE = DEVELOPER_TOOLS_ROOT / "bridge.log"


def workspace_root(project_id: int) -> Path:
    """Workspace físico local de um AutomationProject."""

    return WORKSPACES_ROOT / str(project_id)
