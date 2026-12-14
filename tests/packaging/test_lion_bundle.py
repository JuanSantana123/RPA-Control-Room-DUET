import ast
import json
import shutil
from inspect import signature
from pathlib import Path

import pytest

from installer_tooling.windows.lion.build_bundle import (
    APP_DIRECTORIES,
    APP_FILES,
    REQUIRED_PAYLOAD_FILES,
    build_lion_bundle,
)


def test_lion_bundle_is_deterministic_and_excludes_development_files(tmp_path: Path):
    root = Path(__file__).resolve().parents[2]
    first = build_lion_bundle("1.0.0", tmp_path / "first", source_root=root)
    second = build_lion_bundle("1.0.0", tmp_path / "second", source_root=root)

    one = json.loads((first / "bundle-manifest.json").read_text(encoding="utf-8"))
    two = json.loads((second / "bundle-manifest.json").read_text(encoding="utf-8"))
    assert one == two
    assert (first / "app" / "main.py").is_file()
    assert json.loads((first / "app" / "version.json").read_text(encoding="utf-8"))["version"] == "1.0.0"
    assert (first / "web" / "index.html").is_file()
    assert (first / "scripts" / "preflight.ps1").is_file()
    assert (first / "scripts" / "prepare-install.ps1").is_file()
    paths = {item["path"] for item in one["files"]}
    assert not any(".git" in path or "node_modules" in path or "tests/" in path for path in paths)
    assert all(len(item["sha256"]) == 64 for item in one["files"])


def test_lion_bundle_scripts_are_utf8_bom_for_windows_powershell(tmp_path: Path):
    root = Path(__file__).resolve().parents[2]

    bundle = build_lion_bundle("1.0.0", tmp_path / "bundle", source_root=root)

    scripts = sorted((bundle / "scripts").glob("*.ps1"))
    assert scripts
    assert all(script.read_bytes().startswith(b"\xef\xbb\xbf") for script in scripts)


def test_lion_bundle_contains_the_control_room_runtime_surface(tmp_path: Path):
    root = Path(__file__).resolve().parents[2]

    bundle = build_lion_bundle("1.0.0", tmp_path / "bundle", source_root=root)

    required = (
        "app/config.json",
        "app/permissions.py",
        "app/agent_executions/service.py",
        "app/agent_heartbeat/service.py",
        "app/automation_templates/service.py",
        "app/baboon/mcp_server.py",
        "app/baboon/mcp_execute_tools.py",
        "app/dashboard/service.py",
        "app/executions/service.py",
        "app/executions/cancellation.py",
        "app/installer_tooling/windows/cheetah/build_installer.py",
        "app/libraries/catalog_service.py",
        "app/packaging/project_packager.py",
        "app/releases/service.py",
        "app/role_vault_permissions/service.py",
        "app/roles/service.py",
        "app/scheduler/engine.py",
        "app/schemas/auth.py",
        "app/tools/create_superadmin.py",
        "app/user_roles/service.py",
    )
    missing = [relative for relative in required if not (bundle / relative).is_file()]
    assert missing == []


def _first_party_imports(path: Path, packages: set[str]) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    found: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            names = [node.module]
        else:
            continue
        found.update(name.split(".")[0] for name in names if name.split(".")[0] in packages)
    return found


def test_every_first_party_package_used_by_the_lion_is_bundled():
    """
    O instalador copia só as pastas de APP_DIRECTORIES. Uma pasta nova
    importada pelo Lion e esquecida nessa lista só falhava na VM, com o
    serviço parando ao iniciar (aconteceu com baboon no 1.0.26).
    """

    root = Path(__file__).resolve().parents[2]
    # api e auth não têm __init__.py: vale qualquer pasta com .py.
    packages = {
        child.name
        for child in root.iterdir()
        if child.is_dir() and any(child.glob("*.py"))
    }
    sources = [root / name for name in APP_FILES if name.endswith(".py")]
    for directory in APP_DIRECTORIES:
        sources.extend(
            path
            for path in (root / directory).rglob("*.py")
            if "__pycache__" not in path.parts
        )

    used: dict[str, str] = {}
    for source in sources:
        for package in _first_party_imports(source, packages):
            used.setdefault(package, source.relative_to(root).as_posix())

    missing = {
        package: where
        for package, where in used.items()
        if package not in APP_DIRECTORIES
    }
    assert missing == {}


def _minimal_source(tmp_path: Path) -> Path:
    repository = Path(__file__).resolve().parents[2]
    source = tmp_path / "source"
    (source / "frontend/dist").mkdir(parents=True)
    (source / "frontend/dist/index.html").write_text("<html></html>", encoding="utf-8")
    target = source / "packaging/windows/lion"
    target.mkdir(parents=True)
    shutil.copytree(repository / "packaging/windows/lion/scripts", target / "scripts")
    shutil.copytree(repository / "packaging/windows/lion/services", target / "services")
    shutil.copy2(repository / "packaging/windows/lion/runtime_requirements.lock", target)
    return source


def test_release_bundle_rejects_incomplete_offline_payloads(tmp_path: Path):
    source = _minimal_source(tmp_path)
    (source / "packaging/windows/payloads").mkdir(parents=True)

    with pytest.raises(FileNotFoundError, match="incompletos"):
        build_lion_bundle(
            "1.0.0",
            tmp_path / "output",
            source_root=source,
            require_offline_payloads=True,
        )


def test_bundle_accepts_an_explicit_verified_payload_directory():
    assert "payload_dir" in signature(build_lion_bundle).parameters


def test_offline_bundle_includes_the_winsw_license(tmp_path: Path):
    source = _minimal_source(tmp_path)
    payload = tmp_path / "offline"
    for relative in REQUIRED_PAYLOAD_FILES:
        path = payload / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.touch()
    license_file = Path("services/WinSW-LICENSE.txt")
    (payload / license_file).write_bytes(b"WinSW MIT license fixture\n")

    bundle = build_lion_bundle("1.0.0", tmp_path / "output", source_root=source, payload_dir=payload)

    assert (bundle / license_file).is_file()
    assert (bundle / license_file).read_bytes() == b"WinSW MIT license fixture\n"
    manifest = json.loads((bundle / "bundle-manifest.json").read_text(encoding="utf-8"))
    assert license_file.as_posix() in {item["path"] for item in manifest["files"]}


def test_lion_bundle_rejects_size_time_logging_without_a_rotation_pattern(tmp_path: Path):
    source = _minimal_source(tmp_path)
    service = source / "packaging/windows/lion/services/lion-api.xml"
    service.write_text(
        """<service>
  <id>SavannazLion</id>
  <name>SAVANNAZ Lion</name>
  <executable>cmd.exe</executable>
  <log mode="roll-by-size-time">
    <sizeThreshold>10240</sizeThreshold>
    <keepFiles>8</keepFiles>
  </log>
</service>
""",
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="pattern"):
        build_lion_bundle("1.0.0", tmp_path / "output", source_root=source)
