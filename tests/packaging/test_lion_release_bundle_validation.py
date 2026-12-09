import json
from pathlib import Path

import pytest

from installer_tooling.windows.common.hashes import sha256_file
from installer_tooling.windows.lion import build_installer


def _bundle(tmp_path: Path, *, version: str, health_path: str = "/health/ready") -> Path:
    bundle = tmp_path / "bundle"
    health = bundle / "scripts" / "health.ps1"
    health.parent.mkdir(parents=True)
    health.write_text(
        f'$uri = "http://127.0.0.1:9000{health_path}"\n',
        encoding="utf-8",
    )
    template = bundle / "app" / "installer_templates" / "SAVANNAZ-Cheetah-Setup.exe"
    template.parent.mkdir(parents=True)
    template.write_bytes(b"MZ-native-cheetah-template")
    files = [
        {
            "path": "scripts/health.ps1",
            "sha256": sha256_file(health),
        },
        {
            "path": "app/installer_templates/SAVANNAZ-Cheetah-Setup.exe",
            "sha256": sha256_file(template),
        },
    ]
    (bundle / "bundle-manifest.json").write_text(
        json.dumps(
            {
                "schemaVersion": 1,
                "product": "SAVANNAZ Lion",
                "version": version,
                "offlineReady": True,
                "files": files,
            }
        ),
        encoding="utf-8",
    )
    return bundle


def test_release_rejects_a_bundle_from_a_different_version(tmp_path: Path) -> None:
    bundle = _bundle(tmp_path, version="1.0.2")
    validator = getattr(build_installer, "validate_lion_bundle_for_release", None)

    assert validator is not None, "O empacotador ainda não possui um gate de versão do bundle."
    with pytest.raises(build_installer.InstallerBuildError, match="versão"):
        validator(bundle, expected_version="1.0.4")


def test_inno_release_rejects_a_bundle_from_a_different_version(tmp_path: Path) -> None:
    bundle = _bundle(tmp_path, version="1.0.2")

    with pytest.raises(build_installer.InstallerBuildError, match="versão"):
        build_installer.build_lion_inno_installer(
            bundle,
            tmp_path / "output",
            version="1.0.4",
            compiler=tmp_path / "iscc.exe",
        )


def test_release_rejects_the_legacy_authenticated_health_probe(tmp_path: Path) -> None:
    bundle = _bundle(tmp_path, version="1.0.4", health_path="/health")

    with pytest.raises(build_installer.InstallerBuildError, match="readiness"):
        build_installer.validate_lion_bundle_for_release(
            bundle,
            expected_version="1.0.4",
        )


def test_release_rejects_payload_content_changed_after_manifesting(tmp_path: Path) -> None:
    bundle = _bundle(tmp_path, version="1.0.4")
    (bundle / "scripts" / "health.ps1").write_text(
        '$uri = "http://127.0.0.1:9000/health/ready"\n# altered\n',
        encoding="utf-8",
    )

    with pytest.raises(build_installer.InstallerBuildError, match="integridade"):
        build_installer.validate_lion_bundle_for_release(
            bundle,
            expected_version="1.0.4",
        )
