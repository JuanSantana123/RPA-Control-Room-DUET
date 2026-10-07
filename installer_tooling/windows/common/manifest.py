from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

from .hashes import sha256_file


_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_VERSION = re.compile(r"^[0-9]+(?:\.[0-9A-Za-z-]+)+$")


@dataclass(frozen=True, slots=True)
class ArtifactSpec:
    name: str
    version: str
    source: str
    license: str
    sha256: str
    path: str

    @classmethod
    def from_dict(cls, value: dict[str, object]) -> "ArtifactSpec":
        spec = cls(**{field: str(value.get(field, "")).strip() for field in cls.__dataclass_fields__})
        if not spec.name or not spec.path:
            raise ValueError("Todo artefato precisa de nome e caminho.")
        if not _VERSION.fullmatch(spec.version):
            raise ValueError(f"Versão não suportada para {spec.name}: {spec.version}")
        parsed = urlparse(spec.source)
        if parsed.scheme not in {"https", "repository"}:
            raise ValueError(f"Fonte não confiável para {spec.name}; use HTTPS ou repository://.")
        if not spec.license:
            raise ValueError(f"Licença ausente para {spec.name}.")
        if not _SHA256.fullmatch(spec.sha256.lower()):
            raise ValueError(f"SHA-256 inválido para {spec.name}.")
        return cls(spec.name, spec.version, spec.source, spec.license, spec.sha256.lower(), spec.path)


@dataclass(frozen=True, slots=True)
class BundleManifest:
    product: str
    version: str
    artifacts: tuple[ArtifactSpec, ...]

    @classmethod
    def from_dict(cls, value: dict[str, object]) -> "BundleManifest":
        product = str(value.get("product", "")).strip()
        version = str(value.get("version", "")).strip()
        if not product or not _VERSION.fullmatch(version):
            raise ValueError("Manifesto precisa de produto e versão semântica.")
        raw_artifacts = value.get("artifacts")
        if not isinstance(raw_artifacts, list):
            raise ValueError("A lista de artefatos é obrigatória.")
        artifacts = tuple(ArtifactSpec.from_dict(item) for item in raw_artifacts if isinstance(item, dict))
        names = [artifact.name.casefold() for artifact in artifacts]
        if len(names) != len(set(names)):
            raise ValueError("O manifesto contém nomes de artefatos duplicados.")
        return cls(product=product, version=version, artifacts=artifacts)

    @classmethod
    def load(cls, path: Path) -> "BundleManifest":
        return cls.from_dict(json.loads(path.read_text(encoding="utf-8")))


@dataclass(frozen=True, slots=True)
class VerificationResult:
    ok: bool
    code: str
    message: str
    actual_sha256: str | None = None


def verify_artifact(spec: ArtifactSpec, root: Path = Path(".")) -> VerificationResult:
    path = (root / spec.path).resolve()
    if not path.is_file():
        return VerificationResult(False, "artifact_missing", f"Artefato ausente: {spec.name}")
    actual = sha256_file(path)
    if actual.lower() != spec.sha256.lower():
        return VerificationResult(False, "hash_mismatch", f"Integridade inválida: {spec.name}", actual)
    return VerificationResult(True, "verified", f"Artefato verificado: {spec.name}", actual)
