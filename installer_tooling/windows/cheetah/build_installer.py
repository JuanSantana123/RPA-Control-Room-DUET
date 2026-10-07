from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
import uuid
from dataclasses import dataclass
from pathlib import Path

from installer_tooling.windows.cheetah.config import CheetahInstallerConfig
from installer_tooling.windows.common.hashes import sha256_file
from installer_tooling.windows.common.manifest import BundleManifest, verify_artifact
from installer_tooling.windows.lion.build_installer import InstallerBuildError, locate_inno_compiler


@dataclass(frozen=True, slots=True)
class CheetahInstallerArtifact:
    path: Path
    filename: str
    sha256: str
    signature_status: str


def validate_runtime_artifacts(source_root: Path) -> None:
    manifest = BundleManifest.load(source_root / "packaging/windows/manifests/dependencies.json")
    failures = [result for spec in manifest.artifacts for result in [verify_artifact(spec, source_root)] if not result.ok]
    if failures:
        raise InstallerBuildError(f"Artefato Cheetah inválido: {failures[0].code}.")


def _safe_filename(value: str) -> str:
    normalized = re.sub(r"[^0-9A-Za-zÀ-ÿ._-]+", "-", value.strip()).strip(".-")
    return normalized[:80] or "runner"


def render_cheetah_script(
    *, source_root: Path, config_file: Path, output_dir: Path, output_base: str
) -> str:
    template = source_root / "packaging/windows/cheetah/SavannazCheetah.iss"
    assets = template.parent / "assets"
    replacements = {
        "{{SOURCE_ROOT}}": str(source_root.resolve()).replace("/", "\\"),
        "{{CONFIG_FILE}}": str(config_file.resolve()).replace("/", "\\"),
        "{{OUTPUT_DIR}}": str(output_dir.resolve()).replace("/", "\\"),
        "{{OUTPUT_BASE}}": output_base,
        "{{ASSET_DIR}}": str(assets.resolve()).replace("/", "\\"),
    }
    script = template.read_text(encoding="utf-8")
    for marker, value in replacements.items():
        script = script.replace(marker, value)
    return script


def _protect_secret_file(path: Path) -> None:
    if os.name != "nt":
        os.chmod(path, 0o600)
        return
    result = subprocess.run(
        ["icacls.exe", str(path), "/inheritance:r", "/grant:r", "*S-1-5-18:F", "*S-1-5-32-544:F"],
        capture_output=True, text=True, check=False,
    )
    if result.returncode != 0:
        raise InstallerBuildError("Não foi possível proteger o token temporário do Runner.")


def build_cheetah_installer(
    config: CheetahInstallerConfig,
    output_dir: Path,
    *,
    source_root: Path | None = None,
    compiler: Path | None = None,
) -> CheetahInstallerArtifact:
    root = (source_root or Path(__file__).resolve().parents[3]).resolve()
    validate_runtime_artifacts(root)
    iscc = compiler or locate_inno_compiler()
    output_dir.mkdir(parents=True, exist_ok=True)
    build_id = uuid.uuid4().hex
    output_base = f"SAVANNAZ-Cheetah-{build_id}"
    friendly_name = f"SAVANNAZ-Cheetah-{_safe_filename(config.runner_name)}.exe"

    with tempfile.TemporaryDirectory(prefix="savannaz-cheetah-") as temporary:
        workspace = Path(temporary)
        config_file = workspace / "enrollment.json"
        config_file.write_text(json.dumps(config.to_payload(), ensure_ascii=False, indent=2), encoding="utf-8")
        _protect_secret_file(config_file)
        script = render_cheetah_script(
            source_root=root, config_file=config_file, output_dir=output_dir, output_base=output_base
        )
        if config.enrollment_token in script:
            raise InstallerBuildError("O token não pode fazer parte do script do instalador.")
        script_file = workspace / "SavannazCheetah.generated.iss"
        script_file.write_text(script, encoding="utf-8")
        result = subprocess.run([str(iscc), str(script_file)], capture_output=True, text=True, check=False)
        if result.returncode != 0:
            raise InstallerBuildError(f"Falha ao compilar o Runner (código {result.returncode}).")

    artifact = output_dir / f"{output_base}.exe"
    if not artifact.is_file():
        raise InstallerBuildError("O instalador Cheetah esperado não foi gerado.")
    return CheetahInstallerArtifact(artifact, friendly_name, sha256_file(artifact), "development-unsigned")
