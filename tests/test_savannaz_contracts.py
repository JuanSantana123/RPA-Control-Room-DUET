import json
from pathlib import Path

from developer_bridge.config import resolve_local_root
from developer_bridge.protocol import parse_open_project_uri
from packaging.project_packager import RUNTIME_MANIFEST
from releases.service import MANIFEST
from robots.import_package import read_import_source_manifest


def test_canonical_protocol_is_accepted() -> None:
    request = parse_open_project_uri(
        "savannaz://open?server=https%3A%2F%2Flion.example&project_id=42&project_name=Financeiro&code=abc"
    )

    assert request.project_id == 42
    assert request.server == "https://lion.example"


def test_legacy_protocol_remains_accepted_during_transition() -> None:
    request = parse_open_project_uri(
        "duet://open?server=https%3A%2F%2Flion.example&project_id=7&project_name=Legado&code=abc"
    )

    assert request.project_id == 7


def test_package_manifests_use_savannaz_names() -> None:
    assert MANIFEST == "savannaz-release.json"
    assert RUNTIME_MANIFEST == "savannaz-runtime.json"


def test_legacy_release_manifest_is_consumed_as_compatibility_input() -> None:
    contents = {
        "duet-release.json": json.dumps({"schema_version": 1}).encode(),
        "main.py": b"print('ok')",
    }

    manifest = read_import_source_manifest(contents, consume=True)

    assert manifest == {"schema_version": 1}
    assert "duet-release.json" not in contents


def test_local_root_is_migrated_once(tmp_path: Path) -> None:
    legacy = tmp_path / "DUET"
    legacy.mkdir()
    (legacy / "bridge.log").write_text("kept", encoding="utf-8")

    resolved = resolve_local_root(tmp_path)

    assert resolved == tmp_path / "SAVANNAZ"
    assert (resolved / "bridge.log").read_text(encoding="utf-8") == "kept"
    assert not legacy.exists()
