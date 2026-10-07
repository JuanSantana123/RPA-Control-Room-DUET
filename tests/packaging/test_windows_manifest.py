import json
from pathlib import Path

import pytest

from installer_tooling.windows.common.manifest import ArtifactSpec, BundleManifest, verify_artifact


def _artifact(**overrides):
    value = {
        "name": "runtime",
        "version": "1.2.3",
        "source": "https://example.invalid/runtime.zip",
        "license": "MIT",
        "sha256": "0" * 64,
        "path": "runtime.zip",
    }
    value.update(overrides)
    return value


def test_manifest_rejects_duplicate_names_and_unsafe_metadata():
    with pytest.raises(ValueError, match="duplicados"):
        BundleManifest.from_dict({"product": "Lion", "version": "1.0.0", "artifacts": [_artifact(), _artifact()]})
    with pytest.raises(ValueError, match="HTTPS"):
        ArtifactSpec.from_dict(_artifact(source="http://example.invalid/runtime.zip"))
    with pytest.raises(ValueError, match="Licença"):
        ArtifactSpec.from_dict(_artifact(license=""))
    with pytest.raises(ValueError, match="Versão"):
        ArtifactSpec.from_dict(_artifact(version="latest"))


def test_verify_artifact_reports_missing_and_wrong_hash(tmp_path: Path):
    spec = ArtifactSpec.from_dict(_artifact())
    assert verify_artifact(spec, tmp_path).code == "artifact_missing"
    (tmp_path / "runtime.zip").write_bytes(b"runtime")
    assert verify_artifact(spec, tmp_path).code == "hash_mismatch"


def test_repository_manifest_is_valid_and_current():
    root = Path(__file__).resolve().parents[2]
    manifest = BundleManifest.load(root / "packaging/windows/manifests/dependencies.json")
    assert manifest.product.startswith("SAVANNAZ")
    assert len(manifest.artifacts) >= 6
    failures = [verify_artifact(spec, root) for spec in manifest.artifacts]
    assert all(result.ok for result in failures), failures
