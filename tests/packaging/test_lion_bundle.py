import json
import shutil
from inspect import signature
from pathlib import Path

import pytest

from installer_tooling.windows.lion.build_bundle import build_lion_bundle


def test_lion_bundle_is_deterministic_and_excludes_development_files(tmp_path: Path):
    root = Path(__file__).resolve().parents[2]
    first = build_lion_bundle("1.0.0", tmp_path / "first", source_root=root)
    second = build_lion_bundle("1.0.0", tmp_path / "second", source_root=root)

    one = json.loads((first / "bundle-manifest.json").read_text(encoding="utf-8"))
    two = json.loads((second / "bundle-manifest.json").read_text(encoding="utf-8"))
    assert one == two
    assert (first / "app" / "main.py").is_file()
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
