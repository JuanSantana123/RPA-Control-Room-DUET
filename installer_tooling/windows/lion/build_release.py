"""Gera o instalador SAVANNAZ Lion de ponta a ponta com um único comando.

Uso típico, a partir da raiz do repositório:

    python -m installer_tooling.windows.lion.build_release --version 1.0.1 ^
        --postgres-root "C:\\Program Files\\PostgreSQL\\18"

Etapas: pré-requisitos, artefatos do Cheetah, downloads fixados por SHA-256,
dependências Python offline, frontend de produção, pgvector compilado a partir
do código-fonte fixado, payload offline, bundle e publicação nativa .NET. O guia completo está em
docs/installers/SAVANNAZ_LION_BUILD_GUIDE.md.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from installer_tooling.windows.common.hashes import sha256_file

REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
SOURCES_MANIFEST = Path("packaging") / "windows" / "lion" / "payload-sources.json"
RUNTIME_LOCK = Path("packaging") / "windows" / "lion" / "runtime_requirements.lock"
AGENT_RUNTIME = Path("agent") / "runtime" / "python"
DEFAULT_OUTPUT_DIR = Path("installers") / "artifacts"
DEFAULT_WORK_DIR = Path(".artifacts") / "lion-build"
VERSION_PATTERN = re.compile(r"^\d+\.\d+\.\d+$")
POSTGRES_REQUIRED_FILES = (
    "bin/postgres.exe",
    "bin/initdb.exe",
    "bin/pg_ctl.exe",
    "bin/createdb.exe",
    "bin/psql.exe",
    "server_license.txt",
)
POSTGRES_REQUIRED_DIRECTORIES = ("bin", "lib", "share")
MINIMUM_DOTNET_MAJOR = 8


class ReleaseBuildError(RuntimeError):
    """Falha controlada do pipeline; a mensagem é segura para o terminal."""


@dataclass(frozen=True, slots=True)
class PinnedDownload:
    label: str
    url: str
    sha256: str
    filename: str


def _log(message: str) -> None:
    print(f"[SAVANNAZ Lion] {message}", flush=True)


def validate_version(version: str) -> str:
    """O host .NET compara versões numéricas; upgrade exige versão maior."""
    normalized = version.strip()
    if not VERSION_PATTERN.fullmatch(normalized):
        raise ReleaseBuildError(
            "Versão inválida. Use o formato numérico MAIOR.MENOR.CORREÇÃO, por exemplo 1.0.1."
        )
    return normalized


def load_payload_sources(root: Path) -> dict:
    path = root / SOURCES_MANIFEST
    if not path.is_file():
        raise ReleaseBuildError(f"Manifesto de origens ausente: {SOURCES_MANIFEST.as_posix()}.")
    sources = json.loads(path.read_text(encoding="utf-8"))
    for key in ("python", "winsw"):
        entry = sources.get(key)
        if not isinstance(entry, dict) or not re.fullmatch(r"[0-9a-f]{64}", str(entry.get("sha256", ""))):
            raise ReleaseBuildError(f"Manifesto de origens inválido para '{key}'.")
    if not re.fullmatch(r"[0-9a-f]{64}", str(sources["winsw"].get("licenseSha256", ""))):
        raise ReleaseBuildError("Manifesto de origens sem SHA-256 da licença do WinSW.")
    pgvector = sources.get("pgvector")
    if (
        not isinstance(pgvector, dict)
        or not re.fullmatch(r"[0-9a-f]{64}", str(pgvector.get("sha256", "")))
        or not re.fullmatch(r"[0-9a-f]{64}", str(pgvector.get("licenseSha256", "")))
        or not re.fullmatch(r"[0-9a-f]{40}", str(pgvector.get("commit", "")))
        or not VERSION_PATTERN.match(str(pgvector.get("version", "")))
        or str(pgvector.get("commit", "")) not in str(pgvector.get("url", ""))
    ):
        raise ReleaseBuildError("Manifesto de origens inválido para 'pgvector' (versão, commit, SHA-256 e licença).")
    return sources


def fetch_pinned(download: PinnedDownload, cache_dir: Path) -> Path:
    """Baixa uma vez para o cache e só devolve o arquivo se o SHA-256 conferir."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    target = cache_dir / download.filename
    if target.is_file() and sha256_file(target).casefold() == download.sha256.casefold():
        _log(f"{download.label}: usando cópia verificada do cache.")
        return target
    target.unlink(missing_ok=True)
    partial = target.with_name(target.name + ".partial")
    partial.unlink(missing_ok=True)
    _log(f"{download.label}: baixando {download.url}")
    try:
        with urllib.request.urlopen(download.url, timeout=120) as response, partial.open("wb") as stream:
            shutil.copyfileobj(response, stream)
    except OSError as error:
        partial.unlink(missing_ok=True)
        raise ReleaseBuildError(
            f"{download.label}: download falhou ({type(error).__name__}). Verifique a conexão."
        ) from error
    actual = sha256_file(partial)
    if actual.casefold() != download.sha256.casefold():
        partial.unlink(missing_ok=True)
        raise ReleaseBuildError(
            f"{download.label}: SHA-256 diferente do valor fixado. O arquivo foi descartado."
        )
    partial.replace(target)
    return target


def _safe_members(archive: zipfile.ZipFile) -> list[zipfile.ZipInfo]:
    members = []
    for info in archive.infolist():
        relative = PurePosixPath(info.filename)
        if relative.is_absolute() or ".." in relative.parts or ":" in info.filename:
            raise ReleaseBuildError("Zip do Python contém caminho inseguro.")
        members.append(info)
    return members


def extract_embedded_python(zip_path: Path, destination: Path) -> Path:
    if destination.exists():
        shutil.rmtree(destination)
    destination.mkdir(parents=True)
    with zipfile.ZipFile(zip_path) as archive:
        for info in _safe_members(archive):
            if info.is_dir():
                continue
            target = destination.joinpath(*PurePosixPath(info.filename).parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(archive.read(info))
    return destination


def restore_agent_runtime(zip_path: Path, runtime_dir: Path) -> list[str]:
    """Repõe arquivos do Python embutido do Cheetah que o Git não versiona.

    O padrão `*.py[cod]` do .gitignore também ignora `.pyd`; um clone novo
    recebe o runtime sem `_socket.pyd`, `_ssl.pyd` e afins. Arquivos ausentes
    vêm do zip oficial verificado; um arquivo presente e diferente bloqueia o
    build, pois indica runtime adulterado.
    """
    runtime_dir.mkdir(parents=True, exist_ok=True)
    restored: list[str] = []
    with zipfile.ZipFile(zip_path) as archive:
        for info in _safe_members(archive):
            if info.is_dir():
                continue
            target = runtime_dir.joinpath(*PurePosixPath(info.filename).parts)
            payload = archive.read(info)
            if target.is_file():
                # core.autocrlf pode converter arquivos de texto no checkout;
                # só a diferença de fim de linha é tolerada.
                current = target.read_bytes()
                if current != payload and current.replace(b"\r\n", b"\n") != payload.replace(b"\r\n", b"\n"):
                    raise ReleaseBuildError(
                        f"Runtime Python do Cheetah divergente do oficial: {info.filename}."
                    )
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(payload)
            restored.append(info.filename)
    return restored


def validate_postgres_root(postgres_root: Path) -> Path:
    root = postgres_root.resolve()
    missing = [item for item in POSTGRES_REQUIRED_DIRECTORIES if not (root / item).is_dir()]
    missing += [item for item in POSTGRES_REQUIRED_FILES if not (root / item).is_file()]
    if missing:
        raise ReleaseBuildError(
            "Instalação do PostgreSQL incompleta em --postgres-root; faltam: " + ", ".join(missing)
        )
    return root


def detect_postgres_version(postgres_root: Path) -> str:
    result = subprocess.run(
        [str(postgres_root / "bin" / "postgres.exe"), "--version"],
        capture_output=True,
        text=True,
        check=False,
    )
    match = re.search(r"(\d+(?:\.\d+)+)", result.stdout)
    if result.returncode != 0 or not match:
        raise ReleaseBuildError("Não foi possível ler a versão do PostgreSQL informado.")
    return match.group(1)


def check_dotnet(dotnet: str) -> None:
    executable = shutil.which(dotnet)
    if executable is None:
        raise ReleaseBuildError(
            f".NET SDK {MINIMUM_DOTNET_MAJOR}+ não encontrado. Instale-o e abra um terminal novo."
        )
    result = subprocess.run([executable, "--list-sdks"], capture_output=True, text=True, check=False)
    majors = [int(match) for match in re.findall(r"^(\d+)\.", result.stdout, re.MULTILINE)]
    if not any(major >= MINIMUM_DOTNET_MAJOR for major in majors):
        raise ReleaseBuildError(
            f".NET SDK {MINIMUM_DOTNET_MAJOR}+ não encontrado (apenas runtime não basta)."
        )


def _run(command: list[str], *, cwd: Path, label: str) -> None:
    _log(label)
    result = subprocess.run(command, cwd=cwd, check=False)
    if result.returncode != 0:
        raise ReleaseBuildError(f"{label} falhou (código {result.returncode}).")


def build_frontend(root: Path) -> None:
    npm = shutil.which("npm")
    if npm is None:
        raise ReleaseBuildError("npm não encontrado. Instale o Node.js LTS.")
    frontend = root / "frontend"
    _run([npm, "ci"], cwd=frontend, label="Frontend: npm ci")
    _run([npm, "run", "build"], cwd=frontend, label="Frontend: npm run build")


def install_site_packages(root: Path, destination: Path, python_version: str) -> Path:
    if destination.exists():
        shutil.rmtree(destination)
    major_minor = ".".join(python_version.split(".")[:2])
    _run(
        [
            sys.executable, "-m", "pip", "install", "--disable-pip-version-check",
            "--no-compile", "--target", str(destination),
            "-r", str(root / RUNTIME_LOCK),
            "--only-binary=:all:", "--platform", "win_amd64",
            "--python-version", major_minor, "--implementation", "cp",
        ],
        cwd=root,
        label="Dependências Python offline (pip --target)",
    )
    return destination


def _parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="python -m installer_tooling.windows.lion.build_release",
        description="Gera o instalador offline SAVANNAZ-Lion-Setup-<versão>-win-x64.exe.",
    )
    parser.add_argument("--version", required=True, help="Versão MAIOR.MENOR.CORREÇÃO; suba a cada build.")
    parser.add_argument(
        "--postgres-root",
        required=True,
        type=Path,
        help="Pasta do PostgreSQL x64 instalado, por exemplo C:\\Program Files\\PostgreSQL\\18.",
    )
    parser.add_argument("--output-dir", type=Path, default=None, help="Destino do .exe (padrão: installers/artifacts).")
    parser.add_argument("--work-dir", type=Path, default=None, help="Área de trabalho e cache (padrão: .artifacts/lion-build).")
    parser.add_argument(
        "--vcvars64",
        type=Path,
        default=None,
        help="vcvars64.bat do Visual Studio Build Tools (padrão: localizado pelo vswhere).",
    )
    parser.add_argument("--skip-frontend-build", action="store_true", help="Reaproveita frontend/dist existente.")
    parser.add_argument(
        "--payloads-only",
        action="store_true",
        help="Para após montar o payload offline; não exige .NET SDK.",
    )
    return parser.parse_args(argv)


def run(argv: list[str] | None = None, *, root: Path = REPOSITORY_ROOT) -> Path:
    args = _parse_args(argv)
    version = validate_version(args.version)
    output_dir = (args.output_dir or root / DEFAULT_OUTPUT_DIR).resolve()
    work_dir = (args.work_dir or root / DEFAULT_WORK_DIR).resolve()

    _log("1/9 Pré-requisitos")
    sources = load_payload_sources(root)
    postgres_root = validate_postgres_root(args.postgres_root)
    postgres_version = detect_postgres_version(postgres_root)
    if not args.payloads_only:
        check_dotnet("dotnet")
    from installer_tooling.windows.lion import pgvector as pgvector_build

    vcvars = pgvector_build.find_vcvars64(explicit=args.vcvars64)
    _log(f"PostgreSQL {postgres_version} em {postgres_root}")

    _log("2/9 Downloads fixados por SHA-256")
    cache = work_dir / "cache"
    python_source = sources["python"]
    winsw_source = sources["winsw"]
    python_zip = fetch_pinned(
        PinnedDownload("Python embutido", python_source["url"], python_source["sha256"],
                       f"python-{python_source['version']}-embeddable-amd64.zip"),
        cache,
    )
    winsw_exe = fetch_pinned(
        PinnedDownload("WinSW", winsw_source["url"], winsw_source["sha256"],
                       f"WinSW-{winsw_source['version']}-x64.exe"),
        cache,
    )
    winsw_license = fetch_pinned(
        PinnedDownload("Licença WinSW", winsw_source["licenseUrl"], winsw_source["licenseSha256"],
                       f"WinSW-{winsw_source['version']}-LICENSE.txt"),
        cache,
    )

    _log("3/9 Runtime Python do Cheetah e artefatos do agente")
    restored = restore_agent_runtime(python_zip, root / AGENT_RUNTIME)
    if restored:
        _log(f"{len(restored)} arquivo(s) do Python embutido restaurado(s) a partir do zip oficial.")
    from installer_tooling.windows.cheetah.build_installer import (
        InstallerBuildError,
        validate_runtime_artifacts,
    )

    try:
        validate_runtime_artifacts(root)
    except InstallerBuildError as error:
        raise ReleaseBuildError(str(error)) from error

    _log("4/9 Dependências Python do Lion")
    runtime_dir = extract_embedded_python(python_zip, work_dir / "python-runtime")
    site_packages = install_site_packages(root, work_dir / "site-packages", python_source["version"])

    if args.skip_frontend_build:
        _log("5/9 Frontend: reaproveitando frontend/dist")
        if not (root / "frontend" / "dist" / "index.html").is_file():
            raise ReleaseBuildError("frontend/dist ausente; remova --skip-frontend-build.")
    else:
        _log("5/9 Frontend de produção")
        build_frontend(root)

    _log("6/9 pgvector a partir do código-fonte fixado")
    pgvector_source = sources["pgvector"]
    pgvector_dir = pgvector_build.build_pgvector(
        pgvector_source,
        postgres_root,
        work_dir=work_dir,
        cache_dir=cache,
        vcvars=vcvars,
    )

    _log("7/9 Payload offline")
    from installer_tooling.windows.lion import provision_payloads as provisioning

    provision_lion_payloads = provisioning.provision_lion_payloads

    payloads = provision_lion_payloads(
        work_dir / "payloads",
        python_runtime_dir=runtime_dir,
        site_packages_dir=site_packages,
        postgres_root=postgres_root,
        service_wrapper=winsw_exe,
        service_wrapper_license_file=winsw_license,
        service_wrapper_sha256=winsw_source["sha256"],
        python_version=python_source["version"],
        postgres_version=postgres_version,
        service_wrapper_version=winsw_source["version"],
        pgvector_dir=pgvector_dir,
        pgvector_version=pgvector_source["version"],
        pgvector_source_url=pgvector_source["url"],
        pgvector_sha256=pgvector_source["sha256"],
    )
    if args.payloads_only:
        _log(f"Payload offline pronto em {payloads}. Parado por --payloads-only.")
        return payloads

    _log("8/9 Bundle Lion e template Cheetah (.NET)")
    from installer_tooling.windows.lion.build_bundle import build_lion_bundle
    from installer_tooling.windows.lion.build_installer import build_native_lion_installer

    bundle = build_lion_bundle(
        version,
        work_dir / "bundle",
        source_root=root,
        require_offline_payloads=True,
        payload_dir=payloads,
    )

    _log("9/9 Instalador nativo Lion (.NET publish)")
    artifact = build_native_lion_installer(bundle, output_dir, version=version)
    checksum_file = artifact.path.with_name(artifact.path.name + ".sha256")
    checksum_file.write_text(f"{artifact.sha256}  {artifact.path.name}\n", encoding="utf-8")
    size_mb = artifact.path.stat().st_size / (1024 * 1024)
    _log("Concluído.")
    _log(f"Instalador: {artifact.path}")
    _log(f"Tamanho: {size_mb:.1f} MB")
    _log(f"SHA-256: {artifact.sha256}")
    _log(f"Assinatura: {artifact.signature_status} (não é release de produção sem Authenticode)")
    return artifact.path


def main(argv: list[str] | None = None) -> int:
    try:
        run(argv)
    except ReleaseBuildError as error:
        _log(f"ERRO: {error}")
        return 1
    except Exception as error:  # noqa: BLE001 - falha final controlada do CLI
        _log(f"ERRO: {type(error).__name__}: {error}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
