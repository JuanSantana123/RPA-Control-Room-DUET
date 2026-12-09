"""Compilador determinístico do instalador nativo SAVANNAZ Lion."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import zipfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from installer_tooling.windows.common.hashes import sha256_file


class InstallerBuildError(RuntimeError):
    pass


@dataclass(frozen=True, slots=True)
class InstallerArtifact:
    path: Path
    sha256: str
    version: str
    signature_status: str


def validate_lion_bundle_for_release(bundle: Path, *, expected_version: str) -> None:
    manifest_path = bundle / "bundle-manifest.json"
    if not manifest_path.is_file():
        raise InstallerBuildError("Bundle Lion sem manifesto de integridade.")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("version") != expected_version:
        raise InstallerBuildError(
            "A versão do bundle Lion não corresponde à versão do instalador."
        )
    manifest_files = manifest.get("files")
    if not isinstance(manifest_files, list):
        raise InstallerBuildError("Manifesto de integridade do bundle Lion inválido.")
    expected_paths: set[str] = set()
    for item in manifest_files:
        relative = PurePosixPath(str(item.get("path", ""))) if isinstance(item, dict) else PurePosixPath("")
        normalized = relative.as_posix()
        if not relative.parts or relative.is_absolute() or ".." in relative.parts or normalized in expected_paths:
            raise InstallerBuildError("Manifesto de integridade do bundle Lion inválido.")
        expected_paths.add(normalized)
        target = bundle.joinpath(*relative.parts)
        if not target.is_file() or sha256_file(target).casefold() != str(item.get("sha256", "")).casefold():
            raise InstallerBuildError("Falha de integridade no conteúdo do bundle Lion.")
    actual_paths = {
        path.relative_to(bundle).as_posix()
        for path in bundle.rglob("*")
        if path.is_file() and path.name != "bundle-manifest.json"
    }
    if actual_paths != expected_paths:
        raise InstallerBuildError("Falha de integridade no inventário do bundle Lion.")
    cheetah_template = bundle / "app" / "installer_templates" / "SAVANNAZ-Cheetah-Setup.exe"
    if not cheetah_template.is_file():
        raise InstallerBuildError("O bundle Lion não contém o template nativo do Cheetah.")
    with cheetah_template.open("rb") as stream:
        if stream.read(2) != b"MZ":
            raise InstallerBuildError("O template nativo do Cheetah é inválido.")
    health_script = bundle / "scripts" / "health.ps1"
    if not health_script.is_file() or "/health/ready" not in health_script.read_text(
        encoding="utf-8-sig"
    ):
        raise InstallerBuildError(
            "O bundle Lion não contém o probe de readiness público esperado."
        )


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
    engine: str = "native",
) -> InstallerArtifact:
    if engine == "native" and compiler is None:
        return build_native_lion_installer(bundle, output_dir, version=version, signing=signing)
    if engine not in {"native", "inno"}:
        raise InstallerBuildError("Engine de empacotamento Lion desconhecido.")

    return build_lion_inno_installer(
        bundle,
        output_dir,
        version=version,
        signing=signing,
        compiler=compiler,
    )


def build_lion_inno_installer(
    bundle: Path,
    output_dir: Path,
    *,
    version: str,
    signing: bool = False,
    compiler: Path | None = None,
) -> InstallerArtifact:
    validate_lion_bundle_for_release(bundle, expected_version=version)
    iscc = compiler or locate_inno_compiler()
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


def _write_deterministic_payload(bundle: Path, destination: Path) -> None:
    forbidden = {"settings.json", ".postgres-password", "initial-superadmin.json"}
    files = sorted(path for path in bundle.rglob("*") if path.is_file())
    if not files or not (bundle / "bundle-manifest.json").is_file():
        raise InstallerBuildError("Bundle Lion sem manifesto de integridade.")
    unsafe = [path for path in files if path.name.casefold() in forbidden]
    if unsafe:
        raise InstallerBuildError("O bundle contém configuração ou credencial operacional.")

    destination.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(destination, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for source in files:
            relative = source.relative_to(bundle).as_posix()
            info = zipfile.ZipInfo(relative, date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o600 << 16
            archive.writestr(info, source.read_bytes())


def build_native_lion_installer(
    bundle: Path,
    output_dir: Path,
    *,
    version: str,
    signing: bool = False,
    dotnet: str = "dotnet",
) -> InstallerArtifact:
    validate_lion_bundle_for_release(bundle, expected_version=version)
    root = Path(__file__).resolve().parents[3]
    project = root / "installers" / "src" / "Savannaz.Lion.Setup" / "Savannaz.Lion.Setup.csproj"
    embedded = project.parent / "Embedded" / "Payload.zip"
    publish_dir = output_dir / ".lion-native-publish"
    output_dir.mkdir(parents=True, exist_ok=True)
    if publish_dir.exists():
        shutil.rmtree(publish_dir)

    try:
        _write_deterministic_payload(bundle.resolve(), embedded)
        command = [
            dotnet, "publish", str(project), "-c", "Release", "-r", "win-x64",
            "--self-contained", "true", "-p:PublishSingleFile=true",
            f"-p:Version={version}", "-m:1", "-o", str(publish_dir),
        ]
        result = subprocess.run(command, capture_output=True, text=True, check=False)
        if result.returncode != 0:
            raise InstallerBuildError(f"Falha ao publicar o instalador nativo Lion (código {result.returncode}).")
        published = publish_dir / "SAVANNAZ-Lion-Setup.exe"
        if not published.is_file():
            raise InstallerBuildError("A publicação nativa não produziu o executável Lion esperado.")
        artifact = output_dir / f"SAVANNAZ-Lion-Setup-{version}-win-x64.exe"
        shutil.copy2(published, artifact)
        status = "signature-requested-unverified" if signing else "development-unsigned"
        return InstallerArtifact(artifact, sha256_file(artifact), version, status)
    finally:
        embedded.unlink(missing_ok=True)
        if publish_dir.exists():
            shutil.rmtree(publish_dir)
