"""Monta um bundle Lion verificável sem depender do Python da máquina de destino."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from xml.etree import ElementTree

from installer_tooling.windows.common.hashes import sha256_file


APP_DIRECTORIES = (
    "agent_executions", "agent_heartbeat", "agents", "api", "auth",
    "automation_templates", "baboon", "core", "dashboard", "development", "executions",
    "installer_tooling", "libraries", "logs", "mailer", "migrations", "models", "packaging", "releases",
    "robots", "role_vault_permissions", "roles", "scheduler", "schemas", "security",
    "tools", "user_roles", "variables", "vault",
)
APP_FILES = (
    "main.py",
    "database.py",
    "permissions.py",
    "config.json",
    "alembic.ini",
    "requirements.txt",
)
REQUIRED_PAYLOAD_FILES = (
    "runtime/python/python.exe",
    "runtime/python/python312.dll",
    "runtime/python/Lib/site-packages/fastapi/__init__.py",
    "runtime/python/Lib/site-packages/qrcode/__init__.py",
    "runtime/python/Lib/site-packages/uvicorn/__init__.py",
    "services/SavannazLion.exe",
    "services/WinSW-LICENSE.txt",
    "postgres/bin/postgres.exe",
    "postgres/bin/initdb.exe",
    "postgres/bin/pg_ctl.exe",
    "postgres/bin/createdb.exe",
    "postgres/bin/psql.exe",
    "postgres/server_license.txt",
    "postgres/lib/vector.dll",
    "postgres/share/extension/vector.control",
    "postgres/pgvector_license.txt",
    "payload-manifest.json",
)


def _copy_python_tree(source: Path, target: Path) -> None:
    if not source.exists():
        return
    for file in sorted(source.rglob("*")):
        if file.is_file() and file.suffix in {".py", ".mako"}:
            relative = file.relative_to(source)
            destination = target / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(file, destination)


def _validate_payloads(payloads: Path) -> None:
    missing = [relative for relative in REQUIRED_PAYLOAD_FILES if not (payloads / relative).is_file()]
    if missing:
        raise FileNotFoundError(
            "Payloads offline incompletos: " + ", ".join(missing)
        )


def _validate_service_configs(services: Path) -> None:
    for config in sorted(services.glob("*.xml")):
        try:
            root = ElementTree.parse(config).getroot()
        except ElementTree.ParseError as error:
            raise ValueError(f"Configuração WinSW inválida em {config.name}: {error}.") from error
        log = root.find("log")
        if log is None:
            continue
        mode = (log.get("mode") or "append").strip().casefold()
        if mode in {"roll-by-time", "roll-by-size-time"}:
            pattern = log.findtext("pattern", default="").strip()
            if not pattern:
                raise ValueError(
                    f"Configuração WinSW inválida em {config.name}: "
                    f"o modo {mode} exige um pattern de rotação."
                )


def build_lion_bundle(
    version: str,
    output_dir: Path,
    *,
    source_root: Path | None = None,
    require_offline_payloads: bool = False,
    payload_dir: Path | None = None,
) -> Path:
    root = (source_root or Path(__file__).resolve().parents[3]).resolve()
    bundle = output_dir.resolve() / f"savannaz-lion-{version}"
    if bundle.exists():
        shutil.rmtree(bundle)
    (bundle / "app").mkdir(parents=True)

    for name in APP_FILES:
        source = root / name
        if source.is_file():
            shutil.copy2(source, bundle / "app" / name)
    for name in APP_DIRECTORIES:
        _copy_python_tree(root / name, bundle / "app" / name)
    (bundle / "app" / "version.json").write_text(
        json.dumps({"product": "SAVANNAZ Lion", "version": version}, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    frontend = root / "frontend" / "dist"
    if not (frontend / "index.html").is_file():
        raise FileNotFoundError("Frontend de produção ausente; execute npm run build antes do bundle.")
    shutil.copytree(frontend, bundle / "web")

    package_root = root / "packaging" / "windows" / "lion"
    shutil.copytree(package_root / "scripts", bundle / "scripts")
    for script in sorted((bundle / "scripts").glob("*.ps1")):
        script.write_text(script.read_text(encoding="utf-8-sig"), encoding="utf-8-sig")
    shutil.copytree(package_root / "services", bundle / "services")
    _validate_service_configs(bundle / "services")
    shutil.copy2(bundle / "services" / "lion-api.xml", bundle / "services" / "SavannazLion.xml")
    shutil.copy2(package_root / "runtime_requirements.lock", bundle / "runtime_requirements.lock")

    offline = (payload_dir or root / "packaging" / "windows" / "payloads").resolve()
    offline_ready = False
    if offline.is_dir():
        _validate_payloads(offline)
        shutil.copytree(offline / "runtime", bundle / "runtime")
        shutil.copytree(offline / "postgres", bundle / "postgres")
        shutil.copy2(offline / "services" / "SavannazLion.exe", bundle / "services" / "SavannazLion.exe")
        shutil.copy2(offline / "services" / "WinSW-LICENSE.txt", bundle / "services" / "WinSW-LICENSE.txt")
        shutil.copy2(offline / "payload-manifest.json", bundle / "payload-manifest.json")
        offline_ready = True
    elif require_offline_payloads:
        raise FileNotFoundError("Payloads offline de WinSW/PostgreSQL/Python não foram provisionados.")

    if require_offline_payloads:
        # O Lion instalado não depende do SDK .NET. Ele recebe um host Cheetah
        # self-contained e apenas anexa o convite efêmero a cada download.
        from installer_tooling.windows.cheetah.build_installer import (
            build_native_cheetah_template,
        )

        build_native_cheetah_template(
            bundle / "app" / "installer_templates" / "SAVANNAZ-Cheetah-Setup.exe",
            source_root=root,
            version=version,
        )

    files = []
    for file in sorted(path for path in bundle.rglob("*") if path.is_file()):
        files.append({"path": file.relative_to(bundle).as_posix(), "sha256": sha256_file(file)})
    manifest = {
        "schemaVersion": 1,
        "product": "SAVANNAZ Lion",
        "version": version,
        "offlineReady": offline_ready,
        "files": files,
    }
    (bundle / "bundle-manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return bundle
