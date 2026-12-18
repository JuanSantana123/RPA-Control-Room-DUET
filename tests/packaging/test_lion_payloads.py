from importlib.util import find_spec
import json
from pathlib import Path

import pytest

from installer_tooling.windows.common.hashes import sha256_file
from installer_tooling.windows.lion.provision_payloads import provision_lion_payloads


def test_lion_payload_provisioner_is_available():
    assert find_spec("installer_tooling.windows.lion.provision_payloads") is not None


def test_offline_runtime_lock_matches_production_requirements():
    repository = Path(__file__).resolve().parents[2]
    production = (repository / "requirements.txt").read_text(encoding="utf-8").splitlines()
    offline = (
        repository / "packaging/windows/lion/runtime_requirements.lock"
    ).read_text(encoding="utf-8").splitlines()

    def normalized(lines: list[str]) -> list[str]:
        return [line.strip() for line in lines if line.strip() and not line.lstrip().startswith("#")]

    assert normalized(offline) == normalized(production)


def _fixture_sources(
    tmp_path: Path,
    *,
    include_qrcode: bool = True,
) -> tuple[Path, Path, Path, Path, Path, Path]:
    runtime = tmp_path / "runtime"
    runtime.mkdir()
    (runtime / "python.exe").write_bytes(b"python")
    (runtime / "python312.dll").write_bytes(b"python-dll")
    (runtime / "python312._pth").write_text("python312.zip\n.\n", encoding="utf-8")

    site_packages = tmp_path / "site-packages"
    for package in ("fastapi", "uvicorn"):
        package_dir = site_packages / package
        package_dir.mkdir(parents=True)
        (package_dir / "__init__.py").write_text("", encoding="utf-8")
    if include_qrcode:
        qrcode = site_packages / "qrcode"
        qrcode.mkdir()
        (qrcode / "__init__.py").write_text("", encoding="utf-8")

    postgres = tmp_path / "postgres"
    for relative in (
        "bin/postgres.exe", "bin/initdb.exe", "bin/pg_ctl.exe", "bin/createdb.exe", "bin/psql.exe",
        "lib/runtime.dll", "share/postgresql.conf.sample",
    ):
        file = postgres / relative
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(relative.encode())
    (postgres / "server_license.txt").write_text("PostgreSQL License", encoding="utf-8")

    wrapper = tmp_path / "WinSW-x64.exe"
    wrapper.write_bytes(b"winsw")
    wrapper_license = tmp_path / "WinSW-LICENSE.txt"
    wrapper_license.write_text("MIT License", encoding="utf-8")

    pgvector = tmp_path / "pgvector"
    for relative in (
        "lib/vector.dll", "share/extension/vector.control", "share/extension/vector--1.0.0.sql",
        "share/extension/vector--0.8.0--1.0.0.sql",
    ):
        file = pgvector / relative
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(relative.encode())
    (pgvector / "LICENSE").write_text("pgvector PostgreSQL License", encoding="utf-8")
    return runtime, site_packages, postgres, wrapper, wrapper_license, pgvector


PGVECTOR_SOURCE = "https://github.com/pgvector/pgvector/archive/5ffa949c3f286ec8fe3b37ec4c17dd24d2522afc.tar.gz"


def _pgvector_kwargs(pgvector: Path) -> dict:
    return {
        "pgvector_dir": pgvector,
        "pgvector_version": "1.0.0",
        "pgvector_source_url": PGVECTOR_SOURCE,
        "pgvector_sha256": "a" * 64,
    }


def test_provisioner_builds_complete_verifiable_layout(tmp_path: Path):
    runtime, site_packages, postgres, wrapper, wrapper_license, pgvector = _fixture_sources(tmp_path)
    output = provision_lion_payloads(
        tmp_path / "payloads",
        python_runtime_dir=runtime,
        site_packages_dir=site_packages,
        postgres_root=postgres,
        service_wrapper=wrapper,
        service_wrapper_license_file=wrapper_license,
        service_wrapper_sha256=sha256_file(wrapper),
        python_version="3.12.3",
        postgres_version="17",
        service_wrapper_version="2.12.0",
        **_pgvector_kwargs(pgvector),
    )

    assert (output / "runtime/python/Lib/site-packages/fastapi/__init__.py").is_file()
    assert "Lib\\site-packages" in (output / "runtime/python/python312._pth").read_text(encoding="utf-8")
    assert (output / "postgres/bin/postgres.exe").is_file()
    assert (output / "services/SavannazLion.exe").is_file()
    assert (output / "services/WinSW-LICENSE.txt").is_file()
    manifest = json.loads((output / "payload-manifest.json").read_text(encoding="utf-8"))
    assert manifest["components"][0]["version"]
    assert all(len(item["sha256"]) == 64 for item in manifest["files"])
    assert not any(str(tmp_path) in json.dumps(item) for item in manifest["components"])


def test_provisioner_rejects_unverified_service_wrapper(tmp_path: Path):
    runtime, site_packages, postgres, wrapper, wrapper_license, pgvector = _fixture_sources(tmp_path)
    with pytest.raises(ValueError, match="WinSW"):
        provision_lion_payloads(
            tmp_path / "payloads",
            python_runtime_dir=runtime,
            site_packages_dir=site_packages,
            postgres_root=postgres,
            service_wrapper=wrapper,
            service_wrapper_license_file=wrapper_license,
            service_wrapper_sha256="0" * 64,
            python_version="3.12.3",
            postgres_version="17",
            service_wrapper_version="2.12.0",
            **_pgvector_kwargs(pgvector),
        )


def test_provisioner_rejects_runtime_without_qrcode(tmp_path: Path):
    runtime, site_packages, postgres, wrapper, wrapper_license, pgvector = _fixture_sources(
        tmp_path,
        include_qrcode=False,
    )

    with pytest.raises(FileNotFoundError, match="qrcode"):
        provision_lion_payloads(
            tmp_path / "payloads",
            python_runtime_dir=runtime,
            site_packages_dir=site_packages,
            postgres_root=postgres,
            service_wrapper=wrapper,
            service_wrapper_license_file=wrapper_license,
            service_wrapper_sha256=sha256_file(wrapper),
            python_version="3.12.3",
            postgres_version="17",
            service_wrapper_version="2.12.0",
            **_pgvector_kwargs(pgvector),
        )


def test_provisioner_adds_pgvector_to_the_bundled_postgres(tmp_path: Path):
    runtime, site_packages, postgres, wrapper, wrapper_license, pgvector = _fixture_sources(tmp_path)
    output = provision_lion_payloads(
        tmp_path / "payloads",
        python_runtime_dir=runtime,
        site_packages_dir=site_packages,
        postgres_root=postgres,
        service_wrapper=wrapper,
        service_wrapper_license_file=wrapper_license,
        service_wrapper_sha256=sha256_file(wrapper),
        python_version="3.12.3",
        postgres_version="17",
        service_wrapper_version="2.12.0",
        **_pgvector_kwargs(pgvector),
    )

    assert (output / "postgres/lib/vector.dll").read_bytes() == b"lib/vector.dll"
    assert (output / "postgres/share/extension/vector.control").is_file()
    assert (output / "postgres/share/extension/vector--1.0.0.sql").is_file()
    assert (output / "postgres/share/extension/vector--0.8.0--1.0.0.sql").is_file()
    assert (output / "postgres/pgvector_license.txt").read_text(encoding="utf-8") == "pgvector PostgreSQL License"
    manifest = json.loads((output / "payload-manifest.json").read_text(encoding="utf-8"))
    component = next(item for item in manifest["components"] if item["name"] == "pgvector")
    assert component == {
        "name": "pgvector",
        "version": "1.0.0",
        "source": PGVECTOR_SOURCE,
        "license": "PostgreSQL",
        "sha256": "a" * 64,
    }
    paths = {item["path"] for item in manifest["files"]}
    assert "postgres/lib/vector.dll" in paths


def test_provisioner_rejects_a_missing_pgvector_build(tmp_path: Path):
    runtime, site_packages, postgres, wrapper, wrapper_license, pgvector = _fixture_sources(tmp_path)
    (pgvector / "lib/vector.dll").unlink()
    with pytest.raises(FileNotFoundError, match="pgvector"):
        provision_lion_payloads(
            tmp_path / "payloads",
            python_runtime_dir=runtime,
            site_packages_dir=site_packages,
            postgres_root=postgres,
            service_wrapper=wrapper,
            service_wrapper_license_file=wrapper_license,
            service_wrapper_sha256=sha256_file(wrapper),
            python_version="3.12.3",
            postgres_version="17",
            service_wrapper_version="2.12.0",
            **_pgvector_kwargs(pgvector),
        )
