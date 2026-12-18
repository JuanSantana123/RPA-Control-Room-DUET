"""Provision reproducible offline payloads for the SAVANNAZ Lion installer."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

from installer_tooling.windows.common.hashes import sha256_file
from installer_tooling.windows.lion.build_bundle import _validate_payloads


def _require_file(path: Path, label: str) -> Path:
    resolved = path.resolve()
    if not resolved.is_file():
        raise FileNotFoundError(f"{label} não encontrado: {resolved.name}")
    return resolved


def _require_directory(path: Path, label: str) -> Path:
    resolved = path.resolve()
    if not resolved.is_dir():
        raise FileNotFoundError(f"{label} não encontrado.")
    return resolved


def _configure_embedded_python(runtime: Path) -> None:
    path_files = sorted(runtime.glob("python*._pth"))
    if not path_files:
        raise FileNotFoundError("Configuração do Python embutido não encontrada.")
    lines = [line.strip() for line in path_files[0].read_text(encoding="utf-8").splitlines() if line.strip()]
    for required in (r"Lib\site-packages", "import site"):
        if required not in lines:
            lines.append(required)
    path_files[0].write_text("\n".join(lines) + "\n", encoding="utf-8")


def provision_lion_payloads(
    output_dir: Path,
    *,
    python_runtime_dir: Path,
    site_packages_dir: Path,
    postgres_root: Path,
    service_wrapper: Path,
    service_wrapper_license_file: Path,
    service_wrapper_sha256: str,
    python_version: str,
    postgres_version: str,
    service_wrapper_version: str,
    pgvector_dir: Path,
    pgvector_version: str,
    pgvector_source_url: str,
    pgvector_sha256: str,
) -> Path:
    runtime_source = _require_directory(python_runtime_dir, "Runtime Python")
    packages_source = _require_directory(site_packages_dir, "Dependências Python")
    postgres_source = _require_directory(postgres_root, "PostgreSQL")
    wrapper_source = _require_file(service_wrapper, "WinSW")
    wrapper_license = _require_file(service_wrapper_license_file, "Licença WinSW")
    pgvector_source = _require_directory(pgvector_dir, "pgvector")
    pgvector_library = _require_file(pgvector_source / "lib" / "vector.dll", "pgvector vector.dll")
    pgvector_control = _require_file(
        pgvector_source / "share" / "extension" / "vector.control", "pgvector vector.control"
    )
    pgvector_scripts = sorted((pgvector_source / "share" / "extension").glob("vector--*.sql"))
    if not pgvector_scripts:
        raise FileNotFoundError("pgvector sem scripts SQL da extensão.")
    pgvector_license = _require_file(pgvector_source / "LICENSE", "Licença pgvector")
    actual_wrapper_hash = sha256_file(wrapper_source)
    if actual_wrapper_hash.casefold() != service_wrapper_sha256.casefold():
        raise ValueError("WinSW rejeitado: SHA-256 diferente do valor fixado.")

    output = output_dir.resolve()
    staging = output.parent / f".{output.name}.staging"
    if staging.exists():
        shutil.rmtree(staging)
    (staging / "runtime").mkdir(parents=True)
    shutil.copytree(runtime_source, staging / "runtime" / "python")
    shutil.copytree(packages_source, staging / "runtime" / "python" / "Lib" / "site-packages")
    _configure_embedded_python(staging / "runtime" / "python")

    postgres_target = staging / "postgres"
    postgres_target.mkdir()
    for directory in ("bin", "lib", "share"):
        source = _require_directory(postgres_source / directory, f"PostgreSQL {directory}")
        shutil.copytree(source, postgres_target / directory)
    shutil.copy2(
        _require_file(postgres_source / "server_license.txt", "Licença PostgreSQL"),
        postgres_target / "server_license.txt",
    )
    extension_target = postgres_target / "share" / "extension"
    extension_target.mkdir(parents=True, exist_ok=True)
    shutil.copy2(pgvector_library, postgres_target / "lib" / "vector.dll")
    shutil.copy2(pgvector_control, extension_target / "vector.control")
    for script in pgvector_scripts:
        shutil.copy2(script, extension_target / script.name)
    shutil.copy2(pgvector_license, postgres_target / "pgvector_license.txt")

    services = staging / "services"
    services.mkdir()
    shutil.copy2(wrapper_source, services / "SavannazLion.exe")
    shutil.copy2(wrapper_license, services / "WinSW-LICENSE.txt")

    components = [
        {
            "name": "Python embedded x64",
            "version": python_version,
            "source": f"https://www.python.org/ftp/python/{python_version}/python-{python_version}-embeddable-amd64.zip",
            "license": "PSF-2.0",
        },
        {
            "name": "PostgreSQL x64",
            "version": postgres_version,
            "source": f"installed-package://postgresql/{postgres_version}",
            "license": "PostgreSQL",
        },
        {
            "name": "pgvector",
            "version": pgvector_version,
            "source": pgvector_source_url,
            "license": "PostgreSQL",
            "sha256": pgvector_sha256,
        },
        {
            "name": "WinSW x64",
            "version": service_wrapper_version,
            "source": f"https://github.com/winsw/winsw/releases/download/v{service_wrapper_version}/WinSW-x64.exe",
            "license": "MIT",
            "sha256": actual_wrapper_hash,
        },
    ]
    files = [
        {"path": file.relative_to(staging).as_posix(), "sha256": sha256_file(file)}
        for file in sorted(path for path in staging.rglob("*") if path.is_file())
    ]
    (staging / "payload-manifest.json").write_text(
        json.dumps(
            {"schemaVersion": 1, "product": "SAVANNAZ Lion offline payload", "components": components, "files": files},
            ensure_ascii=False,
            indent=2,
        ) + "\n",
        encoding="utf-8",
    )
    _validate_payloads(staging)

    if output.exists():
        shutil.rmtree(output)
    staging.replace(output)
    return output
