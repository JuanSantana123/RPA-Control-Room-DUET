from __future__ import annotations

import json
import re
import shutil
import subprocess
import tempfile
import uuid
import zipfile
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


def _pascal_string(value: object) -> str:
    text = "" if value is None else str(value)
    if any(ord(character) < 32 for character in text):
        raise InstallerBuildError("Valor de configuração contém caracteres de controle.")
    return text.replace("'", "''")


def _json_pascal_string(value: object) -> str:
    encoded = json.dumps("" if value is None else str(value), ensure_ascii=False)[1:-1]
    return _pascal_string(encoded)


def render_cheetah_script(
    *, source_root: Path, config_file: Path, output_dir: Path, output_base: str
) -> str:
    template = source_root / "packaging/windows/cheetah/SavannazCheetah.iss"
    assets = template.parent / "assets"
    defaults = json.loads(config_file.read_text(encoding="utf-8"))
    replacements = {
        "{{SOURCE_ROOT}}": str(source_root.resolve()).replace("/", "\\"),
        "{{OUTPUT_DIR}}": str(output_dir.resolve()).replace("/", "\\"),
        "{{OUTPUT_BASE}}": output_base,
        "{{ASSET_DIR}}": str(assets.resolve()).replace("/", "\\"),
        "{{DEFAULT_CONTROL_ROOM_URL}}": _pascal_string(defaults.get("control_room_url", "")),
        "{{DEFAULT_RUNNER_NAME}}": _pascal_string(defaults.get("runner_name", "")),
        "{{DEFAULT_PORT}}": str(int(defaults.get("port", 8000))),
        "{{DEFAULT_AGENT_ID}}": _json_pascal_string(defaults.get("agent_id", "")),
        "{{DEFAULT_RPA_DIRECTORY}}": _json_pascal_string(defaults.get("rpa_directory", "")),
        "{{DEFAULT_EXECUTION_USERNAME}}": _json_pascal_string(defaults.get("execution_username")),
        "{{DEFAULT_EXECUTION_DOMAIN}}": _json_pascal_string(defaults.get("execution_domain")),
    }
    script = template.read_text(encoding="utf-8")
    for marker, value in replacements.items():
        script = script.replace(marker, value)
    return script


def build_cheetah_installer(
    config: CheetahInstallerConfig,
    output_dir: Path,
    *,
    source_root: Path | None = None,
    compiler: Path | None = None,
    version: str = "1.0.0",
    engine: str = "native",
) -> CheetahInstallerArtifact:
    root = (source_root or Path(__file__).resolve().parents[3]).resolve()
    validate_runtime_artifacts(root)
    if engine == "native" and compiler is None:
        return build_native_cheetah_installer(
            config,
            output_dir,
            source_root=root,
            version=version,
        )
    if engine not in {"native", "inno"}:
        raise InstallerBuildError("Engine de empacotamento Cheetah desconhecido.")

    return build_cheetah_inno_installer(config, output_dir, source_root=root, compiler=compiler)


def build_cheetah_inno_installer(
    config: CheetahInstallerConfig,
    output_dir: Path,
    *,
    source_root: Path,
    compiler: Path | None = None,
) -> CheetahInstallerArtifact:
    root = source_root
    iscc = compiler or locate_inno_compiler()
    output_dir.mkdir(parents=True, exist_ok=True)
    build_id = uuid.uuid4().hex
    safe_name = _safe_filename(config.runner_name)
    output_base = f"SAVANNAZ-Cheetah-{safe_name}-unsigned-dev-{build_id[:8]}"
    friendly_name = f"SAVANNAZ-Cheetah-{safe_name}-unsigned-dev.exe"

    with tempfile.TemporaryDirectory(prefix="savannaz-cheetah-") as temporary:
        workspace = Path(temporary)
        config_file = workspace / "installer-defaults.json"
        config_file.write_text(
            json.dumps(config.to_installer_defaults(), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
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


def _write_native_payload(source_root: Path, destination: Path) -> None:
    mappings = [
        (source_root / "agent" / "RPA-Agent.exe", Path("RPA-Agent.exe")),
        (source_root / "agent" / "RPA-Agent-Service.exe", Path("RPA-Agent-Service.exe")),
        (source_root / "agent" / "RPA-Agent-Session-Broker.exe", Path("RPA-Agent-Session-Broker.exe")),
        (source_root / "agent" / "runtime" / "python", Path("runtime/python")),
        (source_root / "agent" / "sdk", Path("sdk")),
        (source_root / "agent" / "native" / "credential_provider", Path("native/credential_provider")),
        (source_root / "agent" / "runtime_bootstrap.ps1", Path("tools/runtime_bootstrap.ps1")),
    ]
    entries: list[tuple[Path, Path]] = []
    for source, target in mappings:
        if source.is_dir():
            entries.extend(
                (file, target / file.relative_to(source))
                for file in sorted(source.rglob("*"))
                if file.is_file() and "__pycache__" not in file.parts and file.suffix != ".pyc"
            )
        elif source.is_file():
            entries.append((source, target))
        else:
            raise InstallerBuildError(f"Componente Cheetah ausente: {source.name}.")

    destination.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(destination, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for source, target in sorted(entries, key=lambda item: item[1].as_posix()):
            info = zipfile.ZipInfo(target.as_posix(), date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o600 << 16
            archive.writestr(info, source.read_bytes())


def build_native_cheetah_installer(
    config: CheetahInstallerConfig,
    output_dir: Path,
    *,
    source_root: Path,
    version: str,
    dotnet: str = "dotnet",
) -> CheetahInstallerArtifact:
    project = source_root / "installers" / "src" / "Savannaz.Cheetah.Setup" / "Savannaz.Cheetah.Setup.csproj"
    embedded = project.parent / "Embedded" / "Payload.zip"
    publish_dir = output_dir / ".cheetah-native-publish"
    output_dir.mkdir(parents=True, exist_ok=True)
    if publish_dir.exists():
        shutil.rmtree(publish_dir)

    try:
        _write_native_payload(source_root, embedded)
        result = subprocess.run(
            [
                dotnet, "publish", str(project), "-c", "Release", "-r", "win-x64",
                "--self-contained", "true", "-p:PublishSingleFile=true",
                f"-p:Version={version}", "-o", str(publish_dir),
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode != 0:
            raise InstallerBuildError(f"Falha ao publicar o instalador nativo Cheetah (código {result.returncode}).")
        published = publish_dir / "SAVANNAZ-Cheetah-Setup.exe"
        if not published.is_file():
            raise InstallerBuildError("A publicação nativa não produziu o executável Cheetah esperado.")
        artifact = output_dir / f"SAVANNAZ-Cheetah-Setup-{version}-win-x64.exe"
        shutil.copy2(published, artifact)
        if config.enrollment_token.encode("utf-8") in artifact.read_bytes():
            artifact.unlink(missing_ok=True)
            raise InstallerBuildError("O token de inscrição foi encontrado no artefato e a build foi bloqueada.")
        return CheetahInstallerArtifact(
            artifact,
            artifact.name,
            sha256_file(artifact),
            "development-unsigned",
        )
    finally:
        embedded.unlink(missing_ok=True)
        if publish_dir.exists():
            shutil.rmtree(publish_dir)
