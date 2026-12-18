"""Compila o pgvector a partir do código-fonte fixado para o PostgreSQL do Lion.

O pgvector entra no pacote como extensão do mesmo PostgreSQL que o instalador
leva. O código-fonte vem de um commit fixado e só é usado depois de o SHA-256
conferir. A compilação usa o alvo padrão do ``Makefile.win`` (nunca
``install``), então o PostgreSQL usado como referência não é alterado.
"""

from __future__ import annotations

import hashlib
import os
import re
import shutil
import subprocess
import tarfile
from pathlib import Path, PurePosixPath
from typing import Callable

from installer_tooling.windows.lion.build_release import (
    PinnedDownload,
    ReleaseBuildError,
    fetch_pinned,
)

DEFAULT_VSWHERE = Path(r"C:\Program Files (x86)\Microsoft Visual Studio\Installer\vswhere.exe")
VC_TOOLS_COMPONENT = "Microsoft.VisualStudio.Component.VC.Tools.x86.x64"
VCVARS_RELATIVE = Path("VC") / "Auxiliary" / "Build" / "vcvars64.bat"
_DEFAULT_VERSION = re.compile(r"^\s*default_version\s*=\s*'([^']+)'\s*$", re.MULTILINE)

Runner = Callable[..., object]


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def extract_pgvector_source(tar_path: Path, destination: Path) -> Path:
    """Extrai o tar fixado num diretório novo e devolve a pasta única do fonte."""
    if destination.exists():
        shutil.rmtree(destination)
    destination.mkdir(parents=True)
    with tarfile.open(tar_path, "r:gz") as archive:
        members = archive.getmembers()
        tops: set[str] = set()
        for member in members:
            relative = PurePosixPath(member.name)
            if (
                relative.is_absolute()
                or ".." in relative.parts
                or ":" in member.name
                or "\\" in member.name
                or not (member.isfile() or member.isdir())
            ):
                raise ReleaseBuildError("Código-fonte do pgvector contém caminho inseguro.")
            if member.name in {"pax_global_header"}:
                continue
            tops.add(relative.parts[0])
        if len(tops) != 1:
            raise ReleaseBuildError("Código-fonte do pgvector deve ter uma única pasta de topo.")
        for member in members:
            if member.name == "pax_global_header":
                continue
            target = destination.joinpath(*PurePosixPath(member.name).parts)
            if member.isdir():
                target.mkdir(parents=True, exist_ok=True)
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            source = archive.extractfile(member)
            if source is None:
                raise ReleaseBuildError("Código-fonte do pgvector contém caminho inseguro.")
            with source, target.open("wb") as stream:
                shutil.copyfileobj(source, stream)
    return destination / tops.pop()


def find_vcvars64(*, vswhere: Path = DEFAULT_VSWHERE, explicit: Path | None = None, runner: Runner = subprocess.run) -> Path:
    """Localiza o ``vcvars64.bat`` do Visual Studio Build Tools com C++."""
    if explicit is not None:
        if not Path(explicit).is_file():
            raise ReleaseBuildError(f"vcvars64.bat não encontrado: {explicit}.")
        return Path(explicit)
    missing = (
        "Visual Studio Build Tools com C++ (x64) não encontrado. Instale o componente "
        f"{VC_TOOLS_COMPONENT} ou informe --vcvars64."
    )
    if not Path(vswhere).is_file():
        raise ReleaseBuildError(missing)
    result = runner(
        [str(vswhere), "-latest", "-products", "*", "-requires", VC_TOOLS_COMPONENT, "-property", "installationPath"],
        capture_output=True,
        text=True,
        check=False,
    )
    installation = (getattr(result, "stdout", "") or "").strip().splitlines()
    if getattr(result, "returncode", 1) != 0 or not installation:
        raise ReleaseBuildError(missing)
    candidate = Path(installation[0].strip()) / VCVARS_RELATIVE
    if not candidate.is_file():
        raise ReleaseBuildError(missing)
    return candidate


def compile_pgvector(
    source_dir: Path,
    postgres_root: Path,
    *,
    vcvars: Path,
    work_dir: Path,
    runner: Runner = subprocess.run,
) -> None:
    """Roda ``nmake /F Makefile.win`` (alvo padrão) com PGROOT no PostgreSQL empacotado."""
    postgres_root = Path(postgres_root).resolve()
    source_dir = Path(source_dir).resolve()
    if not (postgres_root / "include" / "server").is_dir() or not (postgres_root / "lib" / "postgres.lib").is_file():
        raise ReleaseBuildError(
            "PostgreSQL de referência sem arquivos de desenvolvimento (include\\server e lib\\postgres.lib); "
            "não é possível compilar o pgvector."
        )
    work_dir = Path(work_dir)
    work_dir.mkdir(parents=True, exist_ok=True)
    script = work_dir / "compile-pgvector.bat"
    script.write_text(
        "@echo off\r\n"
        f'call "{vcvars}" >nul\r\n'
        "if errorlevel 1 exit /b 1\r\n"
        f'cd /d "{source_dir}"\r\n'
        "nmake /nologo /F Makefile.win\r\n"
        "exit /b %errorlevel%\r\n",
        encoding="utf-8",
    )
    environment = dict(os.environ)
    environment["PGROOT"] = str(postgres_root)
    comspec = environment.get("COMSPEC") or r"C:\Windows\System32\cmd.exe"
    result = runner([comspec, "/d", "/c", str(script)], cwd=str(source_dir), env=environment, check=False)
    if getattr(result, "returncode", 1) != 0:
        raise ReleaseBuildError("Compilação do pgvector falhou. Veja a saída do nmake acima.")


def collect_pgvector(source_dir: Path, output_dir: Path, *, version: str, license_sha256: str) -> Path:
    """Monta o layout da extensão: lib/, share/extension/ e LICENSE, conferindo versão e licença."""
    source_dir = Path(source_dir)
    library = source_dir / "vector.dll"
    control = source_dir / "vector.control"
    license_file = source_dir / "LICENSE"
    if not library.is_file():
        raise ReleaseBuildError("Compilação do pgvector não gerou vector.dll.")
    if not control.is_file():
        raise ReleaseBuildError("Código-fonte do pgvector sem vector.control.")
    match = _DEFAULT_VERSION.search(control.read_text(encoding="utf-8"))
    if match is None or match.group(1) != version:
        raise ReleaseBuildError(f"vector.control não declara a versão fixada {version}.")
    if not (source_dir / "sql" / f"vector--{version}.sql").is_file():
        raise ReleaseBuildError(f"Compilação do pgvector não gerou sql/vector--{version}.sql.")
    if not license_file.is_file() or _sha256(license_file).casefold() != license_sha256.casefold():
        raise ReleaseBuildError("Licença do pgvector diferente do SHA-256 fixado.")

    output_dir = Path(output_dir)
    if output_dir.exists():
        shutil.rmtree(output_dir)
    (output_dir / "lib").mkdir(parents=True)
    extension = output_dir / "share" / "extension"
    extension.mkdir(parents=True)
    shutil.copy2(library, output_dir / "lib" / "vector.dll")
    shutil.copy2(control, extension / "vector.control")
    for script in sorted((source_dir / "sql").glob("vector--*.sql")):
        shutil.copy2(script, extension / script.name)
    shutil.copy2(license_file, output_dir / "LICENSE")
    return output_dir


def build_pgvector(
    entry: dict,
    postgres_root: Path,
    *,
    work_dir: Path,
    cache_dir: Path,
    vcvars: Path,
    runner: Runner = subprocess.run,
) -> Path:
    """Baixa (com SHA-256), extrai, compila e monta o pgvector fixado."""
    commit = str(entry["commit"])
    archive = fetch_pinned(
        PinnedDownload(
            label=f"pgvector {entry['version']}",
            url=str(entry["url"]),
            sha256=str(entry["sha256"]),
            filename=f"pgvector-{commit}.tar.gz",
        ),
        Path(cache_dir),
    )
    work_dir = Path(work_dir)
    source = extract_pgvector_source(archive, work_dir / "pgvector-src")
    compile_pgvector(source, postgres_root, vcvars=vcvars, work_dir=work_dir / "pgvector-tmp", runner=runner)
    return collect_pgvector(
        source, work_dir / "pgvector", version=str(entry["version"]), license_sha256=str(entry["licenseSha256"])
    )
