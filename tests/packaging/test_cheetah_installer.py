import json
from pathlib import Path

import pytest
from types import SimpleNamespace
from unittest.mock import patch

from installer_tooling.windows.cheetah.build_installer import (
    InstallerBuildError,
    _safe_filename,
    build_cheetah_installer,
    build_native_cheetah_installer,
    render_cheetah_script,
    validate_runtime_artifacts,
)
from inspect import signature
from installer_tooling.windows.cheetah.config import CheetahInstallerConfig
from agents.installer_service import gerar_instalador_agent_service


def valid_config(**changes) -> CheetahInstallerConfig:
    values = dict(
        control_room_url="https://control.example.test",
        enrollment_token="token-with-enough-entropy",
        runner_name='Financeiro \\ "SP"',
    )
    values.update(changes)
    return CheetahInstallerConfig(**values)


def test_config_requires_tls_outside_loopback_and_pinned_runtime():
    with pytest.raises(ValueError, match="HTTPS"):
        valid_config(control_room_url="http://control.example.test")
    assert valid_config(control_room_url="http://127.0.0.1:9000")
    with pytest.raises(ValueError, match="3.12.3"):
        valid_config(runtime_version="3.14")


def test_config_rejects_unsafe_port_and_agent_identifier():
    with pytest.raises(ValueError, match="Porta"):
        valid_config(port=80)
    with pytest.raises(ValueError, match="identificador"):
        valid_config(agent_id="runner\nforged")


def test_token_is_redacted_and_json_escapes_runner_name():
    config = valid_config()
    assert config.enrollment_token not in repr(config)
    encoded = json.dumps(config.to_payload(), ensure_ascii=False)
    assert json.loads(encoded)["runner_name"] == config.runner_name.strip()
    assert hasattr(config, "to_installer_defaults")
    assert "agent_token" not in config.to_installer_defaults()
    assert "\\" not in _safe_filename(config.runner_name)
    assert '"' not in _safe_filename(config.runner_name)


def test_static_template_never_embeds_token(tmp_path: Path):
    root = Path(__file__).resolve().parents[2]
    secret = tmp_path / "token.json"
    secret.write_text(json.dumps(valid_config().to_payload()), encoding="utf-8")
    script = render_cheetah_script(
        source_root=root, config_file=secret, output_dir=tmp_path / "path with spaces", output_base="runner"
    )
    assert "token-with-enough-entropy" not in script
    assert str(secret.resolve()).replace("/", "\\") not in script
    assert "SecretConfig" not in script
    assert "EnrollmentPage.Add('Token de inscrição:', True)" in script
    assert "ConnectionPage.Add('URL do Control Room:', False)" in script
    assert "SaveStringToFile(ConfigPath" in script
    assert "SAVANNAZ Cheetah" in script


def test_existing_service_error_envelope_is_preserved():
    inactive = SimpleNamespace(is_active=0)
    with patch("agents.installer_service.buscar_agent_por_id", return_value=None):
        assert gerar_instalador_agent_service("missing", object()) == {
            "status": "error", "message": "Agent não encontrado."
        }
    with patch("agents.installer_service.buscar_agent_por_id", return_value=inactive):
        assert gerar_instalador_agent_service("inactive", object()) == {
            "status": "error", "message": "Agent não está ativo."
        }


def test_invalid_runtime_hash_blocks_compilation(tmp_path: Path):
    manifest_dir = tmp_path / "packaging/windows/manifests"
    manifest_dir.mkdir(parents=True)
    artifact = tmp_path / "runner.exe"
    artifact.write_bytes(b"tampered")
    (manifest_dir / "dependencies.json").write_text(json.dumps({
        "product": "SAVANNAZ test", "version": "1.0.0", "artifacts": [{
            "name": "runner", "version": "1.0.0", "source": "repository://runner.exe",
            "license": "Proprietary", "sha256": "0" * 64, "path": "runner.exe"
        }]
    }), encoding="utf-8")
    with pytest.raises(InstallerBuildError, match="hash_mismatch"):
        validate_runtime_artifacts(tmp_path)


def test_native_wpf_host_is_the_default_and_never_receives_token_as_build_input():
    assert signature(build_cheetah_installer).parameters["engine"].default == "native"
    assert "config" in signature(build_native_cheetah_installer).parameters
    root = Path(__file__).resolve().parents[2]
    project = (root / "installers/src/Savannaz.Cheetah.Setup/Savannaz.Cheetah.Setup.csproj").read_text(encoding="utf-8")
    worker = (root / "installers/src/Savannaz.Cheetah.Setup/native-install-worker.ps1").read_text(encoding="utf-8")
    assert "<PublishSingleFile>true</PublishSingleFile>" in project
    assert "[Console]::In.ReadToEnd()" in worker
    assert "enrollmentToken" not in worker.split("param(", 1)[1].split(")", 1)[0]
