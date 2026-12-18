"""pgvector no instalador do Lion: fonte fixada, compilação e layout."""

import hashlib
import io
import json
import tarfile
from pathlib import Path

import pytest

from installer_tooling.windows.lion import pgvector
from installer_tooling.windows.lion.build_release import ReleaseBuildError, load_payload_sources
from installer_tooling.windows.lion.pgvector import (
    build_pgvector,
    collect_pgvector,
    compile_pgvector,
    extract_pgvector_source,
    find_vcvars64,
)

REPOSITORY = Path(__file__).resolve().parents[2]
COMMIT = "5ffa949c3f286ec8fe3b37ec4c17dd24d2522afc"
LICENSE_TEXT = b"Portions Copyright (c) pgvector authors\n"


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _tar(path: Path, members: dict[str, bytes], *, links: dict[str, str] | None = None) -> Path:
    with tarfile.open(path, "w:gz") as archive:
        for name, data in members.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            archive.addfile(info, io.BytesIO(data))
        for name, target in (links or {}).items():
            info = tarfile.TarInfo(name)
            info.type = tarfile.SYMTYPE
            info.linkname = target
            archive.addfile(info)
    return path


def _source_tree(root: Path, *, version: str = "1.0.0") -> Path:
    root.mkdir(parents=True)
    (root / "Makefile.win").write_text("EXTVERSION = 1.0.0\n", encoding="utf-8")
    (root / "vector.control").write_text(
        f"comment = 'vector data type'\ndefault_version = '{version}'\nmodule_pathname = '$libdir/vector'\n",
        encoding="utf-8",
    )
    (root / "LICENSE").write_bytes(LICENSE_TEXT)
    sql = root / "sql"
    sql.mkdir()
    (sql / "vector.sql").write_text("CREATE TYPE vector;\n", encoding="utf-8")
    (sql / "vector--0.8.0--1.0.0.sql").write_text("-- upgrade\n", encoding="utf-8")
    return root


def _postgres_root(root: Path, *, headers: bool = True, import_lib: bool = True) -> Path:
    (root / "bin").mkdir(parents=True)
    (root / "lib").mkdir()
    if headers:
        (root / "include" / "server").mkdir(parents=True)
    if import_lib:
        (root / "lib" / "postgres.lib").write_bytes(b"lib")
    return root


def _fake_nmake(calls: list[dict]):
    def runner(command, **kwargs):
        script = Path(command[-1]).read_text(encoding="utf-8")
        calls.append({"command": command, "script": script, **kwargs})
        source = Path(kwargs["cwd"])
        (source / "vector.dll").write_bytes(b"dll")
        (source / "sql" / "vector--1.0.0.sql").write_bytes((source / "sql" / "vector.sql").read_bytes())

        class Result:
            returncode = 0

        return Result()

    return runner


def test_payload_sources_pin_pgvector_source_and_license():
    sources = load_payload_sources(REPOSITORY)
    entry = sources["pgvector"]
    assert entry["version"] == "1.0.0"
    assert entry["commit"] == COMMIT
    assert entry["url"] == f"https://github.com/pgvector/pgvector/archive/{COMMIT}.tar.gz"
    assert entry["sha256"] == "da29e434fa3eca443878bd6f7995b1ed9479130185a83d5e8dd7214e940dc247"
    assert entry["license"] == "PostgreSQL"
    assert entry["licenseSha256"] == "6bba9ebeb73e27477463b05e5ef1bf303bccbddb3db9bbc95905d351604d6a87"


def test_payload_sources_without_pgvector_license_hash_are_refused(tmp_path: Path):
    manifest = json.loads((REPOSITORY / "packaging/windows/lion/payload-sources.json").read_text(encoding="utf-8"))
    del manifest["pgvector"]["licenseSha256"]
    target = tmp_path / "packaging/windows/lion/payload-sources.json"
    target.parent.mkdir(parents=True)
    target.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(ReleaseBuildError, match="pgvector"):
        load_payload_sources(tmp_path)


def test_extract_returns_the_single_source_folder(tmp_path: Path):
    archive = _tar(tmp_path / "src.tar.gz", {f"pgvector-{COMMIT}/Makefile.win": b"x", f"pgvector-{COMMIT}/src/a.c": b"y"})
    source = extract_pgvector_source(archive, tmp_path / "out")
    assert source.name == f"pgvector-{COMMIT}"
    assert (source / "src" / "a.c").read_bytes() == b"y"


@pytest.mark.parametrize(
    "members, links",
    [
        ({"../evil.txt": b"x"}, None),
        ({"/abs/evil.txt": b"x"}, None),
        ({"pgvector/C:evil.txt": b"x"}, None),
        ({"pgvector/Makefile.win": b"x"}, {"pgvector/link": "../../outside"}),
    ],
)
def test_extract_refuses_unsafe_members(tmp_path: Path, members, links):
    archive = _tar(tmp_path / "src.tar.gz", members, links=links)
    with pytest.raises(ReleaseBuildError, match="inseguro"):
        extract_pgvector_source(archive, tmp_path / "out")
    assert not (tmp_path / "evil.txt").exists()


def test_compile_runs_only_the_default_target_against_the_bundled_postgres(tmp_path: Path):
    source = _source_tree(tmp_path / "src")
    postgres = _postgres_root(tmp_path / "pg root")
    vcvars = tmp_path / "vcvars64.bat"
    vcvars.write_text("@echo off\n", encoding="utf-8")
    calls: list[dict] = []

    compile_pgvector(source, postgres, vcvars=vcvars, work_dir=tmp_path / "work", runner=_fake_nmake(calls))

    assert len(calls) == 1
    script = calls[0]["script"]
    assert f'call "{vcvars}"' in script
    assert "nmake /nologo /F Makefile.win" in script
    assert "install" not in script.casefold()
    assert calls[0]["env"]["PGROOT"] == str(postgres.resolve())
    assert Path(calls[0]["cwd"]) == source.resolve()


def test_compile_failure_is_reported(tmp_path: Path):
    source = _source_tree(tmp_path / "src")
    postgres = _postgres_root(tmp_path / "pg")
    vcvars = tmp_path / "vcvars64.bat"
    vcvars.write_text("", encoding="utf-8")

    class Failed:
        returncode = 2

    with pytest.raises(ReleaseBuildError, match="pgvector"):
        compile_pgvector(source, postgres, vcvars=vcvars, work_dir=tmp_path / "w", runner=lambda *a, **k: Failed())


@pytest.mark.parametrize("headers, import_lib", [(False, True), (True, False)])
def test_compile_refuses_postgres_without_development_files(tmp_path: Path, headers, import_lib):
    source = _source_tree(tmp_path / "src")
    postgres = _postgres_root(tmp_path / "pg", headers=headers, import_lib=import_lib)
    vcvars = tmp_path / "vcvars64.bat"
    vcvars.write_text("", encoding="utf-8")
    with pytest.raises(ReleaseBuildError, match="PostgreSQL"):
        compile_pgvector(source, postgres, vcvars=vcvars, work_dir=tmp_path / "w", runner=_fake_nmake([]))


def test_missing_build_tools_are_reported_clearly(tmp_path: Path):
    with pytest.raises(ReleaseBuildError, match="Build Tools"):
        find_vcvars64(vswhere=tmp_path / "missing" / "vswhere.exe")


def test_explicit_vcvars_must_exist(tmp_path: Path):
    with pytest.raises(ReleaseBuildError, match="vcvars64"):
        find_vcvars64(explicit=tmp_path / "vcvars64.bat")


def test_collect_builds_the_postgres_extension_layout(tmp_path: Path):
    source = _source_tree(tmp_path / "src")
    (source / "vector.dll").write_bytes(b"dll")
    (source / "sql" / "vector--1.0.0.sql").write_text("CREATE TYPE vector;\n", encoding="utf-8")

    output = collect_pgvector(source, tmp_path / "out", version="1.0.0", license_sha256=_sha(LICENSE_TEXT))

    assert (output / "lib/vector.dll").read_bytes() == b"dll"
    assert (output / "share/extension/vector.control").is_file()
    assert (output / "share/extension/vector--1.0.0.sql").is_file()
    assert (output / "share/extension/vector--0.8.0--1.0.0.sql").is_file()
    assert not (output / "share/extension/vector.sql").exists()
    assert (output / "LICENSE").read_bytes() == LICENSE_TEXT


def test_collect_refuses_a_control_file_with_another_version(tmp_path: Path):
    source = _source_tree(tmp_path / "src", version="0.8.0")
    (source / "vector.dll").write_bytes(b"dll")
    (source / "sql" / "vector--1.0.0.sql").write_text("x", encoding="utf-8")
    with pytest.raises(ReleaseBuildError, match="1.0.0"):
        collect_pgvector(source, tmp_path / "out", version="1.0.0", license_sha256=_sha(LICENSE_TEXT))


def test_collect_refuses_a_license_that_is_not_the_pinned_one(tmp_path: Path):
    source = _source_tree(tmp_path / "src")
    (source / "vector.dll").write_bytes(b"dll")
    (source / "sql" / "vector--1.0.0.sql").write_text("x", encoding="utf-8")
    with pytest.raises(ReleaseBuildError, match="Licença"):
        collect_pgvector(source, tmp_path / "out", version="1.0.0", license_sha256="0" * 64)


def test_collect_refuses_a_build_without_the_library(tmp_path: Path):
    source = _source_tree(tmp_path / "src")
    (source / "sql" / "vector--1.0.0.sql").write_text("x", encoding="utf-8")
    with pytest.raises(ReleaseBuildError, match="vector.dll"):
        collect_pgvector(source, tmp_path / "out", version="1.0.0", license_sha256=_sha(LICENSE_TEXT))


def test_build_pgvector_uses_the_verified_download_and_returns_the_layout(tmp_path: Path):
    tree = _source_tree(tmp_path / "tree" / f"pgvector-{COMMIT}")
    members = {
        f"pgvector-{COMMIT}/{file.relative_to(tree).as_posix()}": file.read_bytes()
        for file in tree.rglob("*")
        if file.is_file()
    }
    cache = tmp_path / "work" / "cache"
    cache.mkdir(parents=True)
    archive = _tar(cache / f"pgvector-{COMMIT}.tar.gz", members)
    entry = {
        "name": "pgvector",
        "version": "1.0.0",
        "commit": COMMIT,
        "url": f"https://github.com/pgvector/pgvector/archive/{COMMIT}.tar.gz",
        "sha256": _sha(archive.read_bytes()),
        "license": "PostgreSQL",
        "licenseSha256": _sha(LICENSE_TEXT),
    }
    postgres = _postgres_root(tmp_path / "pg")
    vcvars = tmp_path / "vcvars64.bat"
    vcvars.write_text("", encoding="utf-8")

    output = build_pgvector(
        entry, postgres, work_dir=tmp_path / "work", cache_dir=cache, vcvars=vcvars, runner=_fake_nmake([])
    )

    assert (output / "lib/vector.dll").is_file()
    assert (output / "share/extension/vector--1.0.0.sql").is_file()


def test_build_pgvector_discards_a_tampered_download(tmp_path: Path, monkeypatch):
    cache = tmp_path / "cache"
    cache.mkdir()
    _tar(cache / f"pgvector-{COMMIT}.tar.gz", {"x/Makefile.win": b"tampered"})
    monkeypatch.setattr(
        pgvector, "fetch_pinned", lambda *a, **k: (_ for _ in ()).throw(ReleaseBuildError("SHA-256 diferente"))
    )
    entry = {"version": "1.0.0", "commit": COMMIT, "url": "https://example.invalid/x.tar.gz", "sha256": "0" * 64,
             "licenseSha256": "0" * 64}
    with pytest.raises(ReleaseBuildError, match="SHA-256"):
        build_pgvector(entry, tmp_path / "pg", work_dir=tmp_path / "w", cache_dir=cache,
                       vcvars=tmp_path / "v.bat", runner=_fake_nmake([]))
