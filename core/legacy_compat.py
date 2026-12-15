"""Temporary compatibility boundary for pre-SAVANNAZ configuration.

New code must depend on canonical ``SAVANNAZ_*`` names. The old names are
accepted only here so an existing on-premises installation can upgrade without
an abrupt outage. This adapter is intentionally small and removable.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Literal, Mapping


CompatibilitySource = Literal["canonical", "legacy", "default", "missing"]

LEGACY_PROTOCOL_SCHEME = "duet"
LEGACY_RELEASE_MANIFEST = "duet-release.json"
LEGACY_RUNTIME_MANIFEST = "duet-runtime.json"
LEGACY_LOCAL_ROOT_NAME = "DUET"
LEGACY_WORKSPACE_METADATA_NAME = ".duet"
# Prefixo das variáveis de ambiente anteriores ao SAVANNAZ: reservado
# para que uma variável global nunca colida com configuração legada.
LEGACY_ENV_PREFIX = "DUET_"

LEGACY_ENV_NAMES: dict[str, tuple[str, ...]] = {
    "SAVANNAZ_TIMEZONE": ("DUET_TIMEZONE",),
    "SAVANNAZ_AGENT_TOKEN_KEY": ("DUET_AGENT_TOKEN_KEY",),
    "SAVANNAZ_AGENT_SCHEME": ("DUET_AGENT_SCHEME",),
    "SAVANNAZ_AGENT_HEARTBEAT_TIMEOUT_SECONDS": ("DUET_AGENT_HEARTBEAT_TIMEOUT_SECONDS",),
    "SAVANNAZ_QUEUE_WARNING_SECONDS": ("DUET_QUEUE_WARNING_SECONDS",),
    "SAVANNAZ_WORKSPACE_ASSET_MAX_BYTES": ("DUET_WORKSPACE_ASSET_MAX_BYTES",),
    "SAVANNAZ_DEVELOPER_PYTHON": ("DUET_DEVELOPER_PYTHON",),
    "SAVANNAZ_DEVELOPER_SDK": ("DUET_DEVELOPER_SDK",),
}


@dataclass(frozen=True)
class CompatibleValue:
    value: str | None
    source: CompatibilitySource
    source_name: str | None = None


def read_compatible_env(
    canonical_name: str,
    *,
    legacy_names: tuple[str, ...] = (),
    default: str | None = None,
    environ: Mapping[str, str] | None = None,
) -> CompatibleValue:
    """Read a canonical setting with deterministic, observable fallback."""

    source = os.environ if environ is None else environ
    canonical_value = source.get(canonical_name)
    if canonical_value is not None and canonical_value.strip():
        return CompatibleValue(canonical_value.strip(), "canonical", canonical_name)

    resolved_legacy_names = legacy_names or LEGACY_ENV_NAMES.get(canonical_name, ())
    for legacy_name in resolved_legacy_names:
        legacy_value = source.get(legacy_name)
        if legacy_value is not None and legacy_value.strip():
            return CompatibleValue(legacy_value.strip(), "legacy", legacy_name)

    if default is not None:
        return CompatibleValue(default, "default")

    return CompatibleValue(None, "missing")


def compatible_mapping_key(
    mapping: Mapping[str, object],
    canonical_name: str,
    *,
    legacy_names: tuple[str, ...] = (),
) -> str | None:
    """Return the preferred key without leaking legacy naming into consumers."""

    if canonical_name in mapping:
        return canonical_name
    return next((name for name in legacy_names if name in mapping), None)
