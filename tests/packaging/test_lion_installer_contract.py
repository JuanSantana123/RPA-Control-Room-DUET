from pathlib import Path

import pytest

from installer_tooling.windows.lion.build_installer import (
    InstallerBuildError,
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
    assert "preservados por padrão" in script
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
