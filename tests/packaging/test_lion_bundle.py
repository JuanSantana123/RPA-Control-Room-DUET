import json
from pathlib import Path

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
    paths = {item["path"] for item in one["files"]}
    assert not any(".git" in path or "node_modules" in path or "tests/" in path for path in paths)
    assert all(len(item["sha256"]) == 64 for item in one["files"])
