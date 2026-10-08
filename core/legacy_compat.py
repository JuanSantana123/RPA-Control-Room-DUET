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

    for legacy_name in legacy_names:
        legacy_value = source.get(legacy_name)
        if legacy_value is not None and legacy_value.strip():
            return CompatibleValue(legacy_value.strip(), "legacy", legacy_name)

    if default is not None:
        return CompatibleValue(default, "default")

    return CompatibleValue(None, "missing")
