from inspect import signature
from pathlib import Path

import pytest

from installer_tooling.windows.lion.build_installer import (
    InstallerBuildError,
    build_lion_installer,
    build_native_lion_installer,
    locate_inno_compiler,
    render_lion_script,
)


def test_lion_template_covers_native_installation_contract(tmp_path: Path):
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    script = render_lion_script(bundle, tmp_path, version="1.2.3")

    assert "SAVANNAZ Lion" in script
    assert "Instalação expressa" in script
    assert "Instalação personalizada" in script
    assert "DatabasePage.Add('Senha:', True)" in script
    assert "Banco local gerenciado" in script
    assert "PostgreSQL externo" in script
    assert "preflight.ps1" in script
    assert "rollback.ps1" in script
    assert "uninstall.ps1" in script
    assert "[UninstallRun]" in script
    assert "procedure CurPageChanged" in script
    assert "health-input.json" in script
    assert "config\\installer-input.json" not in script
    assert "preservados por padrão" in script
    assert "OutputBaseFilename=SAVANNAZ-Lion-1.2.3-x64-unsigned-dev" in script
    assert "{{BUNDLE_DIR}}" not in script


def test_render_never_accepts_or_embeds_database_password(tmp_path: Path):
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    with pytest.raises(TypeError):
        render_lion_script(bundle, tmp_path, version="1.0.0", database_password="secret")


def test_inno_7_is_a_release_gate(monkeypatch):
    monkeypatch.setenv("SAVANNAZ_ISCC", r"C:\missing\ISCC.exe")
    with pytest.raises(InstallerBuildError, match="Inno Setup 7"):
        locate_inno_compiler()


def test_development_build_can_receive_an_explicit_compiler():
    assert "compiler" in signature(build_lion_installer).parameters
    assert signature(build_lion_installer).parameters["engine"].default == "native"
    assert "dotnet" in signature(build_native_lion_installer).parameters


def test_native_host_is_single_file_branded_and_elevated():
    root = Path(__file__).resolve().parents[2]
    project = (root / "installers/src/Savannaz.Lion.Setup/Savannaz.Lion.Setup.csproj").read_text(encoding="utf-8")
    manifest = (root / "installers/src/Savannaz.Lion.Setup/app.manifest").read_text(encoding="utf-8")
    worker = (root / "installers/src/Savannaz.Lion.Setup/native-install-worker.ps1").read_text(encoding="utf-8")

    assert "<PublishSingleFile>true</PublishSingleFile>" in project
    assert "<SelfContained>true</SelfContained>" in project
    assert 'level="requireAdministrator"' in manifest
    assert "[Console]::In.ReadToEnd()" in worker
    assert "databasePassword" not in worker.split("param(", 1)[1].split(")", 1)[0]


def test_lion_service_bootstrap_uses_protected_runtime_configuration():
    root = Path(__file__).resolve().parents[2]
    install_services = (root / "packaging/windows/lion/scripts/install-services.ps1").read_text(encoding="utf-8")
    configure = (root / "packaging/windows/lion/scripts/configure-database.ps1").read_text(encoding="utf-8")
    service = (root / "packaging/windows/lion/services/lion-api.xml").read_text(encoding="utf-8")
    rollback = (root / "packaging/windows/lion/scripts/rollback.ps1").read_text(encoding="utf-8")
    uninstall = (root / "packaging/windows/lion/scripts/uninstall.ps1").read_text(encoding="utf-8")
    launcher = root / "packaging/windows/lion/scripts/run-lion.ps1"

    assert "pg_ctl.exe" in install_services
    assert "initdb.exe" in install_services
    assert "createdb.exe" in install_services
    assert "SavannazPostgreSQL.exe" not in install_services
    assert "$installedServices += 'SavannazPostgreSQL'" in install_services
    assert "services = $installedServices" in install_services
    assert "RandomNumberGenerator" in configure
    assert launcher.is_file()
    launcher_text = launcher.read_text(encoding="utf-8")
    assert "$env:DATABASE_URL" in launcher_text
    assert "$env:SAVANNAZ_AGENT_TOKEN_KEY" in launcher_text
    assert "$env:CONTROL_ROOM_ENABLE_BACKGROUND_WORKERS" in launcher_text
    assert "run-lion.ps1" in service
    assert "pg_ctl.exe" in rollback
    assert "unregister" in rollback
    assert "pg_ctl.exe" in uninstall
    assert "unregister" in uninstall


def test_native_installer_assets_follow_horizon_teal_contract():
    root = Path(__file__).resolve().parents[2]
    generators = [
        root / "packaging/windows/lion/assets/generate-assets.ps1",
        root / "packaging/windows/cheetah/assets/generate-assets.ps1",
    ]

    for generator in generators:
        contents = generator.read_text(encoding="utf-8")
        assert "$ErrorActionPreference = 'Stop'" in contents
        assert "13, 111, 115" in contents
        assert "92, 82, 240" not in contents
        assert "violet" not in contents.casefold()
