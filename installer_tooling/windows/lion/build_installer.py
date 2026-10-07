"""Compilador determinístico do instalador nativo SAVANNAZ Lion."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

from installer_tooling.windows.common.hashes import sha256_file


class InstallerBuildError(RuntimeError):
    pass


@dataclass(frozen=True, slots=True)
class InstallerArtifact:
    path: Path
    sha256: str
    version: str
    signature_status: str


def locate_inno_compiler() -> Path:
    configured = os.getenv("SAVANNAZ_ISCC", "").strip()
    candidates = [Path(configured)] if configured else [
        Path(os.getenv("ProgramFiles(x86)", "C:/Program Files (x86)")) / "Inno Setup 7" / "ISCC.exe",
        Path(os.getenv("ProgramFiles", "C:/Program Files")) / "Inno Setup 7" / "ISCC.exe",
    ]
    compiler = next((item for item in candidates if item.is_file()), None)
    if compiler is None:
        raise InstallerBuildError("Inno Setup 7 não encontrado; a compilação de release foi bloqueada.")
    result = subprocess.run([str(compiler), "/?"], capture_output=True, text=True, check=False)
    version_text = f"{result.stdout}\n{result.stderr}"
    match = re.search(r"Inno Setup.*?([0-9]+)\.", version_text, re.IGNORECASE | re.DOTALL)
    if match and int(match.group(1)) < 7:
        raise InstallerBuildError("Inno Setup 7 é obrigatório para artefatos SAVANNAZ.")
    return compiler


def render_lion_script(
    bundle: Path,
    output_dir: Path,
    *,
    version: str,
    signing: bool = False,
) -> str:
    template = Path(__file__).resolve().parents[3] / "packaging" / "windows" / "lion" / "SavannazLion.iss"
    if not template.is_file():
        # source checkout: installer_tooling/windows/lion -> repository root
        template = Path(__file__).resolve().parents[3] / "packaging" / "windows" / "lion" / "SavannazLion.iss"
    values = {
        "{{BUNDLE_DIR}}": str(bundle.resolve()).replace("/", "\\"),
        "{{OUTPUT_DIR}}": str(output_dir.resolve()).replace("/", "\\"),
        "{{ASSET_DIR}}": str((template.parent / "assets").resolve()).replace("/", "\\"),
        "{{VERSION}}": version,
        "{{OUTPUT_BASE}}": (
            f"SAVANNAZ-Lion-{version}-x64"
            if signing
            else f"SAVANNAZ-Lion-{version}-x64-unsigned-dev"
        ),
    }
    rendered = template.read_text(encoding="utf-8")
    for marker, value in values.items():
        rendered = rendered.replace(marker, value)
    return rendered


def build_lion_installer(
    bundle: Path,
    output_dir: Path,
    *,
    version: str,
    signing: bool = False,
    compiler: Path | None = None,
) -> InstallerArtifact:
    iscc = compiler or locate_inno_compiler()
    if not (bundle / "bundle-manifest.json").is_file():
        raise InstallerBuildError("Bundle Lion sem manifesto de integridade.")
    output_dir.mkdir(parents=True, exist_ok=True)
    workspace = output_dir / ".lion-build"
    if workspace.exists():
        shutil.rmtree(workspace)
    workspace.mkdir()
    script_path = workspace / "SavannazLion.generated.iss"
    output_base = (
        f"SAVANNAZ-Lion-{version}-x64"
        if signing
        else f"SAVANNAZ-Lion-{version}-x64-unsigned-dev"
    )
    script_path.write_text(
        render_lion_script(bundle, output_dir, version=version, signing=signing),
        encoding="utf-8",
    )
    result = subprocess.run([str(iscc), str(script_path)], capture_output=True, text=True, check=False)
    if result.returncode != 0:
        raise InstallerBuildError(f"Falha ao compilar Lion (código {result.returncode}).")
    artifact = output_dir / f"{output_base}.exe"
    if not artifact.is_file():
        raise InstallerBuildError("O compilador não produziu o executável esperado.")
    status = "signature-requested-unverified" if signing else "development-unsigned"
    shutil.rmtree(workspace)
    return InstallerArtifact(artifact, sha256_file(artifact), version, status)
