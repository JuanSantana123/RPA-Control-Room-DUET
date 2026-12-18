import hashlib
import json
import zipfile
from pathlib import Path

import pytest

from installer_tooling.windows.lion import build_release
from installer_tooling.windows.lion.build_release import (
    PinnedDownload,
    ReleaseBuildError,
    fetch_pinned,
    load_payload_sources,
    restore_agent_runtime,
    validate_postgres_root,
    validate_version,
)

REPOSITORY = Path(__file__).resolve().parents[2]


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def test_payload_sources_pin_every_download_by_sha256():
    sources = load_payload_sources(REPOSITORY)
    assert sources["python"]["version"] == "3.12.3"
    assert sources["python"]["url"].startswith("https://www.python.org/")
    assert sources["winsw"]["url"].startswith("https://github.com/winsw/winsw/")
    assert sources["winsw"]["licenseUrl"].startswith("https://")


def test_python_pin_matches_cheetah_runtime_manifest_version():
    dependencies = json.loads(
        (REPOSITORY / "packaging/windows/manifests/dependencies.json").read_text(encoding="utf-8")
    )
    python_entry = next(item for item in dependencies["artifacts"] if item["name"] == "python-embedded-x64")
    sources = load_payload_sources(REPOSITORY)
    assert sources["python"]["version"] == python_entry["version"]


@pytest.mark.parametrize("value", ["1.0", "v1.0.0", "1.0.0-beta", "", "1.0.0.0"])
def test_version_must_be_numeric_semver(value):
    with pytest.raises(ReleaseBuildError):
        validate_version(value)


def test_version_accepts_numeric_semver():
    assert validate_version(" 1.2.3 ") == "1.2.3"


def test_cached_download_with_wrong_hash_is_discarded_before_use(tmp_path, monkeypatch):
    cache = tmp_path / "cache"
    cache.mkdir()
    (cache / "WinSW.exe").write_bytes(b"adulterado")

    def fake_urlopen(url, timeout):
        class Response:
            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

            def read(self, size=-1):
                data, self._data = getattr(self, "_data", b"outro-binario"), b""
                return data

        return Response()

    monkeypatch.setattr(build_release.urllib.request, "urlopen", fake_urlopen)
    download = PinnedDownload("WinSW", "https://example.invalid/WinSW.exe", _sha(b"oficial"), "WinSW.exe")

    with pytest.raises(ReleaseBuildError, match="SHA-256 diferente"):
        fetch_pinned(download, cache)
    assert list(cache.iterdir()) == []


def test_cached_download_with_matching_hash_is_reused_without_network(tmp_path, monkeypatch):
    cache = tmp_path / "cache"
    cache.mkdir()
    (cache / "WinSW.exe").write_bytes(b"oficial")

    def forbidden(*args, **kwargs):
        raise AssertionError("não deveria acessar a rede")

    monkeypatch.setattr(build_release.urllib.request, "urlopen", forbidden)
    download = PinnedDownload("WinSW", "https://example.invalid/WinSW.exe", _sha(b"oficial"), "WinSW.exe")
    assert fetch_pinned(download, cache) == cache / "WinSW.exe"


def test_incomplete_postgres_root_is_refused(tmp_path):
    (tmp_path / "bin").mkdir()
    (tmp_path / "bin" / "postgres.exe").write_bytes(b"pg")
    with pytest.raises(ReleaseBuildError) as error:
        validate_postgres_root(tmp_path)
    message = str(error.value)
    assert "lib" in message and "share" in message and "server_license.txt" in message


def _python_zip(path: Path, files: dict[str, bytes]) -> Path:
    with zipfile.ZipFile(path, "w") as archive:
        for name, data in files.items():
            archive.writestr(name, data)
    return path


def test_agent_runtime_restores_git_ignored_extension_modules(tmp_path):
    archive = _python_zip(tmp_path / "py.zip", {"python.exe": b"exe", "_socket.pyd": b"socket"})
    runtime = tmp_path / "runtime"
    runtime.mkdir()
    (runtime / "python.exe").write_bytes(b"exe")

    assert restore_agent_runtime(archive, runtime) == ["_socket.pyd"]
    assert (runtime / "_socket.pyd").read_bytes() == b"socket"


def test_agent_runtime_divergent_file_blocks_build(tmp_path):
    archive = _python_zip(tmp_path / "py.zip", {"python.exe": b"exe"})
    runtime = tmp_path / "runtime"
    runtime.mkdir()
    (runtime / "python.exe").write_bytes(b"adulterado")

    with pytest.raises(ReleaseBuildError, match="divergente"):
        restore_agent_runtime(archive, runtime)


def test_agent_runtime_tolerates_only_git_line_ending_conversion(tmp_path):
    archive = _python_zip(tmp_path / "py.zip", {"LICENSE.txt": b"linha 1\nlinha 2\n"})
    runtime = tmp_path / "runtime"
    runtime.mkdir()
    (runtime / "LICENSE.txt").write_bytes(b"linha 1\r\nlinha 2\r\n")

    assert restore_agent_runtime(archive, runtime) == []


def test_python_zip_with_path_traversal_is_refused(tmp_path):
    archive = _python_zip(tmp_path / "py.zip", {"../fora.txt": b"x"})
    with pytest.raises(ReleaseBuildError, match="inseguro"):
        restore_agent_runtime(archive, tmp_path / "runtime")


def test_build_outputs_stay_out_of_version_control():
    gitignore = (REPOSITORY / ".gitignore").read_text(encoding="utf-8").splitlines()
    assert "installers/artifacts/" in gitignore
    assert ".artifacts/" in gitignore
    assert build_release.DEFAULT_OUTPUT_DIR.as_posix() == "installers/artifacts"
    assert build_release.DEFAULT_WORK_DIR.as_posix() == ".artifacts/lion-build"


def test_payloads_only_build_compiles_pgvector_against_the_bundled_postgres(tmp_path, monkeypatch):
    from installer_tooling.windows.cheetah import build_installer as cheetah_build
    from installer_tooling.windows.lion import pgvector as pgvector_module
    from installer_tooling.windows.lion import provision_payloads as provision_module

    root = tmp_path / "repo"
    manifest = root / "packaging/windows/lion/payload-sources.json"
    manifest.parent.mkdir(parents=True)
    manifest.write_bytes((REPOSITORY / "packaging/windows/lion/payload-sources.json").read_bytes())
    (root / "frontend/dist").mkdir(parents=True)
    (root / "frontend/dist/index.html").write_text("<html></html>", encoding="utf-8")
    postgres = tmp_path / "pg"
    calls: dict = {}

    monkeypatch.setattr(build_release, "validate_postgres_root", lambda path: postgres)
    monkeypatch.setattr(build_release, "detect_postgres_version", lambda path: "18.1")
    monkeypatch.setattr(build_release, "fetch_pinned", lambda download, cache: tmp_path / download.filename)
    monkeypatch.setattr(build_release, "restore_agent_runtime", lambda *a, **k: [])
    monkeypatch.setattr(cheetah_build, "validate_runtime_artifacts", lambda root: None)
    monkeypatch.setattr(build_release, "extract_embedded_python", lambda *a, **k: tmp_path / "runtime")
    monkeypatch.setattr(build_release, "install_site_packages", lambda *a, **k: tmp_path / "site")
    monkeypatch.setattr(
        pgvector_module, "find_vcvars64", lambda **kwargs: calls.setdefault("vcvars", kwargs) and tmp_path / "v.bat"
    )

    def fake_build_pgvector(entry, postgres_root, **kwargs):
        calls["pgvector"] = (entry, postgres_root, kwargs)
        return tmp_path / "pgvector-out"

    def fake_provision(output_dir, **kwargs):
        calls["provision"] = kwargs
        return output_dir

    monkeypatch.setattr(pgvector_module, "build_pgvector", fake_build_pgvector)
    monkeypatch.setattr(provision_module, "provision_lion_payloads", fake_provision)

    build_release.run(
        ["--version", "1.0.1", "--postgres-root", str(postgres), "--payloads-only", "--skip-frontend-build",
         "--work-dir", str(tmp_path / "work"), "--vcvars64", str(tmp_path / "v.bat")],
        root=root,
    )

    entry, compiled_against, kwargs = calls["pgvector"]
    assert compiled_against == postgres
    assert entry["commit"] == "5ffa949c3f286ec8fe3b37ec4c17dd24d2522afc"
    assert kwargs["cache_dir"] == (tmp_path / "work" / "cache").resolve()
    assert calls["vcvars"]["explicit"] == tmp_path / "v.bat"
    provision = calls["provision"]
    assert provision["postgres_root"] == postgres
    assert provision["pgvector_dir"] == tmp_path / "pgvector-out"
    assert provision["pgvector_version"] == "1.0.0"
    assert provision["pgvector_source_url"] == entry["url"]
    assert provision["pgvector_sha256"] == entry["sha256"]
