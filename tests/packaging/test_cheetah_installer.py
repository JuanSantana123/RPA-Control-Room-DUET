import json
import struct
import subprocess
from pathlib import Path

import pytest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from sqlalchemy.exc import OperationalError

from installer_tooling.windows.cheetah.build_installer import (
    InstallerBuildError,
    _safe_filename,
    build_cheetah_installer,
    build_native_cheetah_installer,
    personalize_native_cheetah_template,
    render_cheetah_script,
    validate_runtime_artifacts,
)
from inspect import signature
from installer_tooling.windows.cheetah.config import CheetahInstallerConfig
from agents.installer_service import _installed_version, gerar_instalador_agent_service


def valid_config(**changes) -> CheetahInstallerConfig:
    values = dict(
        control_room_url="https://control.example.test",
        enrollment_grant="ceg_one-time-grant-with-enough-entropy",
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


def test_one_time_grant_is_redacted_and_descriptor_has_no_permanent_token():
    config = valid_config()
    assert config.enrollment_grant not in repr(config)
    descriptor = config.to_installer_descriptor()
    encoded = json.dumps(descriptor, ensure_ascii=False)
    assert json.loads(encoded)["runner_name"] == config.runner_name.strip()
    assert descriptor["enrollment_grant"] == config.enrollment_grant
    assert "agent_token" not in descriptor
    assert "\\" not in _safe_filename(config.runner_name)
    assert '"' not in _safe_filename(config.runner_name)


def test_precompiled_native_host_is_personalized_without_dotnet_sdk(tmp_path: Path):
    template = tmp_path / "installer_templates" / "SAVANNAZ-Cheetah-Setup.exe"
    template.parent.mkdir(parents=True)
    template.write_bytes(b"MZ-precompiled-self-contained-host")
    config = valid_config(agent_id="AGENT-OVERLAY")

    artifact = build_cheetah_installer(
        config,
        tmp_path / "generated",
        source_root=tmp_path,
        version="1.0.13",
    )

    contents = artifact.path.read_bytes()
    magic = b"SAVANNAZ-CHEETAH-BOOTSTRAP-V1"
    assert contents.endswith(magic)
    descriptor_size = struct.unpack("<I", contents[-len(magic) - 4 : -len(magic)])[0]
    descriptor = json.loads(contents[-len(magic) - 4 - descriptor_size : -len(magic) - 4])
    assert descriptor["agent_id"] == "AGENT-OVERLAY"
    assert descriptor["enrollment_grant"] == config.enrollment_grant
    assert "agent_token" not in descriptor


def test_published_personalized_installer_verifies_without_opening_ui(tmp_path: Path):
    root = Path(__file__).resolve().parents[2]
    project = root / "installers/src/Savannaz.Cheetah.Setup/Savannaz.Cheetah.Setup.csproj"
    publish_dir = tmp_path / "publish"
    published = subprocess.run(
        [
            "dotnet", "publish", str(project), "-c", "Release", "-r", "win-x64",
            "--self-contained", "true", "-p:PublishSingleFile=true", "-m:1", "-o", str(publish_dir),
        ],
        capture_output=True,
        text=True,
        check=False,
        timeout=240,
    )
    assert published.returncode == 0, published.stderr[-4000:]
    template = publish_dir / "SAVANNAZ-Cheetah-Setup.exe"
    artifact = personalize_native_cheetah_template(
        valid_config(agent_id="AGENT-VERIFY"),
        tmp_path / "personalized",
        template=template,
        version="1.0.0",
    )

    verifier = next(
        project.parent.glob("bin/Release/net8.0-windows/win-x64/SAVANNAZ-Cheetah-Setup.dll")
    )
    verified = subprocess.run(
        ["dotnet", str(verifier), "--verify-personalization", str(artifact.path)],
        capture_output=True,
        text=True,
        check=False,
        timeout=20,
    )

    assert verified.returncode == 0
    assert "personalization-valid" in verified.stdout
    assert valid_config().enrollment_grant not in verified.stdout
    assert valid_config().enrollment_grant not in verified.stderr


def test_static_template_never_embeds_token(tmp_path: Path):
    root = Path(__file__).resolve().parents[2]
    secret = tmp_path / "token.json"
    secret.write_text(json.dumps(valid_config().to_installer_defaults()), encoding="utf-8")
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


def test_installer_service_uses_http_errors_and_no_store():
    inactive = SimpleNamespace(is_active=0)
    with patch("agents.installer_service.buscar_agent_por_id_para_atualizacao", return_value=None):
        response = gerar_instalador_agent_service("missing", object())
        assert response.status_code == 404
        assert response.headers["cache-control"].startswith("no-store")
        assert json.loads(response.body)["status"] == "error"
    with patch("agents.installer_service.buscar_agent_por_id_para_atualizacao", return_value=inactive):
        response = gerar_instalador_agent_service("inactive", object())
        assert response.status_code == 409
        assert response.headers["cache-control"].startswith("no-store")


def test_concurrent_installer_generation_returns_controlled_conflict():
    db = SimpleNamespace(rollback=Mock())
    locked = OperationalError("SELECT", {}, RuntimeError("row locked"))
    with patch(
        "agents.installer_service.buscar_agent_por_id_para_atualizacao",
        side_effect=locked,
    ):
        response = gerar_instalador_agent_service("AGENT-ONE", db)

    assert response.status_code == 409
    assert json.loads(response.body)["error_code"] == "installer_generation_in_progress"
    db.rollback.assert_called_once_with()


def test_installed_bundle_version_names_generated_cheetah(tmp_path: Path):
    (tmp_path / "version.json").write_text(
        json.dumps({"product": "SAVANNAZ Lion", "version": "1.0.14"}),
        encoding="utf-8",
    )
    with patch("agents.installer_service.BASE_DIR", tmp_path):
        assert _installed_version() == "1.0.14"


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
    assert "Embedded\\Bootstrap.json" in project
    assert "[Console]::In.ReadToEnd()" in worker
    assert "enrollmentToken" not in worker.split("param(", 1)[1].split(")", 1)[0]
    assert "agentToken" in worker
    assert "enrollmentToken" not in worker
    assert "New-NetFirewallRule" in worker
    assert "TcpClient" in worker


def test_runner_config_acl_is_applied_before_the_permanent_token_is_written():
    root = Path(__file__).resolve().parents[2]
    worker = (root / "installers/src/Savannaz.Cheetah.Setup/native-install-worker.ps1").read_text(encoding="utf-8")
    acl_position = worker.index("icacls.exe $configPath")
    protected_write_position = worker.index("WriteAllText($configPath, $configJson")

    assert "WriteAllText($configPath, '')" in worker[:acl_position]
    assert acl_position < protected_write_position
    assert "Set-Content -LiteralPath $configPath" not in worker


def test_native_engine_does_not_fall_back_when_a_compiler_is_supplied(tmp_path: Path):
    expected = SimpleNamespace(filename="native.exe")
    with patch(
        "installer_tooling.windows.cheetah.build_installer.validate_runtime_artifacts"
    ), patch(
        "installer_tooling.windows.cheetah.build_installer.build_native_cheetah_installer",
        return_value=expected,
    ) as native, patch(
        "installer_tooling.windows.cheetah.build_installer.build_cheetah_inno_installer"
    ) as legacy:
        result = build_cheetah_installer(
            valid_config(), tmp_path, source_root=tmp_path, compiler=tmp_path / "ISCC.exe"
        )

    assert result is expected
    native.assert_called_once()
    legacy.assert_not_called()


def test_personalized_build_uses_an_interprocess_guard():
    source = Path(__file__).resolve().parents[2] / "installer_tooling/windows/cheetah/build_installer.py"
    contents = source.read_text(encoding="utf-8")
    assert "_native_build_guard" in contents
    assert "msvcrt.locking" in contents
    assert "fcntl.flock" in contents


def test_cheetah_uses_shared_progress_and_completion_lifecycle():
    root = Path(__file__).resolve().parents[2]
    app = (root / "installers/src/Savannaz.Cheetah.Setup/App.xaml.cs").read_text(encoding="utf-8")
    shell = (root / "installers/src/Savannaz.Installer.UI/InstallerShell.xaml").read_text(encoding="utf-8")
    assert "BeginInstallation" in app
    assert "ApplyInstallationOutcome" in app
    assert "if (result.Succeeded) shell.Close()" not in app
    assert "{Binding CompletionTitle}" in shell
    assert "{Binding OpenApplicationLabel}" in shell


def test_selected_local_port_is_atomically_confirmed_by_control_room():
    root = Path(__file__).resolve().parents[2]
    app = (root / "installers/src/Savannaz.Cheetah.Setup/App.xaml.cs").read_text(encoding="utf-8")
    client = (root / "installers/src/Savannaz.Cheetah.Setup/EnrollmentClient.cs").read_text(encoding="utf-8")
    assert "RedeemAsync(descriptor, selectedPort" in app
    assert "new { grant = descriptor.EnrollmentGrant, port }" in client
    assert "payload.Bootstrap.Port != port" in client
    assert app.count("EnsureAvailablePort(") == 1
