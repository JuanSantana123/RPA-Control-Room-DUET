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
        control_room_tls_sha256="ab" * 32,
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


def test_https_config_requires_and_publishes_lion_certificate_pin():
    with pytest.raises(ValueError, match="certificado HTTPS"):
        valid_config(control_room_tls_sha256="")
    with pytest.raises(ValueError, match="Impressão digital"):
        valid_config(control_room_tls_sha256="nao-e-hex")
    config = valid_config(control_room_tls_sha256=":".join(["AB"] * 32))
    assert config.control_room_tls_sha256 == "ab" * 32
    assert config.to_installer_descriptor()["control_room_tls_sha256"] == "ab" * 32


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
        timeout=60,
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


INSTALL_WORKER = "installers/src/Savannaz.Cheetah.Setup/native-install-worker.ps1"
UNINSTALL_WORKER = "installers/src/Savannaz.Cheetah.Uninstall/native-uninstall-worker.ps1"


def _read_repo_file(relative: str) -> str:
    return (Path(__file__).resolve().parents[2] / relative).read_text(encoding="utf-8")


def test_runner_config_lives_in_protected_program_data_root():
    worker = _read_repo_file(INSTALL_WORKER)
    body = worker.split("\ntry {", 1)[1]

    assert "$dataRoot = Join-Path $env:ProgramData 'Savannaz\\Cheetah'" in worker
    assert "$configPath = Join-Path $dataRoot 'config.json'" in worker
    protect_root = body.index("Protect-CheetahDataRoot $dataRoot")
    empty_write = body.index("WriteAllText($configPath, '')")
    token_write = body.index("WriteAllText($configPath, $configJson")
    service_install = body.index("& $service --startup auto install")
    assert protect_root < empty_write < token_write < service_install
    protect = worker.split("function Protect-CheetahDataRoot", 1)[1].split("function Remove-LegacyRunnerService", 1)[0]
    assert "/setowner '*S-1-5-32-544'" in protect
    assert "'*S-1-5-32-545:(OI)(CI)RX'" in protect
    assert "ReparsePoint" in worker.split("function Assert-LocalDirectory", 1)[1]
    # Somente a área de trabalho das automações recebe escrita de usuários.
    assert "@('work', 'temp')" in protect
    assert "'*S-1-5-11:(OI)(CI)M'" in protect


def test_installer_no_longer_writes_the_token_to_the_legacy_root():
    worker = _read_repo_file(INSTALL_WORKER)

    assert "Protect-LegacyRunnerRoot" not in worker
    assert "$legacySdk" not in worker
    assert "WriteAllText($legacyConfigPath" not in worker


def test_runner_service_uses_the_savannaz_cheetah_identity():
    worker = _read_repo_file(INSTALL_WORKER)

    assert "$service = Join-Path $installPath 'SAVANNAZ-Cheetah-Service.exe'" in worker
    assert "$serviceName = 'SAVANNAZCheetahService'" in worker
    assert "Win32_Service -Filter \"Name='$serviceName'\"" in worker
    assert "& $service --wait 30 start" in worker
    # pywin32 aceita "remove"; "uninstall" não é um comando válido.
    assert "& $service remove" in worker
    assert "& $service uninstall" not in worker


def test_windows_restarts_the_runner_after_a_failure():
    worker = _read_repo_file(INSTALL_WORKER)
    body = worker.split("\ntry {", 1)[1]

    recovery = "& sc.exe failure $serviceName reset= 86400 actions= restart/60000/restart/60000/restart/60000"
    # Configurado depois do registro e antes da primeira partida.
    assert body.index("--startup auto install") < body.index(recovery) < body.index("--wait 30 start")
    assert "Falha ao configurar o religamento automático do Cheetah." in body


def test_installer_waits_for_the_runner_to_finish_loading():
    worker = _read_repo_file(INSTALL_WORKER)
    body = worker.split("\ntry {", 1)[1]

    # O serviço responde ao Windows antes de abrir a porta: a conferência
    # precisa insistir até o prazo, e não tentar uma única vez.
    probe = worker.split("function Wait-CheetahPort", 1)[1].split("\n}\n", 1)[0]
    assert "while ([DateTime]::UtcNow -lt $deadline)" in probe
    assert "Start-Sleep" in probe
    assert "agent_service.log" in probe
    assert body.index("--wait 30 start") < body.index("Wait-CheetahPort -Port ([int]$options.port) -TimeoutSeconds 180")


def test_installer_migrates_legacy_service_and_token_copies():
    worker = _read_repo_file(INSTALL_WORKER)
    body = worker.split("\ntry {", 1)[1]

    assert "$legacyServiceNames = @('SAVANNAZAgentService')" in worker
    assert "IndexOf('RPA-Agent-Service.exe', [StringComparison]::OrdinalIgnoreCase)" in worker
    assert body.index("Remove-LegacyRunnerService") < body.index("\n    Copy-CheetahPayload")
    migration = worker.split("function Remove-LegacyTokenCopies", 1)[1].split("\ntry {", 1)[0]
    # Só remove a cópia do token gravada pelo próprio instalador.
    assert "$legacyProduct -eq 'SAVANNAZ Cheetah'" in migration
    assert "Remove-OwnedTree" not in migration
    assert body.index("Remove-LegacyTokenCopies") > body.index("WriteAllText($configPath, $configJson")


def test_runner_config_is_rolled_back_on_install_failure():
    failure = _read_repo_file(INSTALL_WORKER).split("} catch {", 1)[1]

    assert "WriteAllBytes($configPath, $configBackup)" in failure
    assert "Remove-Item -LiteralPath $configPath" in failure


def test_uninstall_uses_new_service_and_preserves_data_by_default():
    worker = _read_repo_file(UNINSTALL_WORKER)

    assert "Join-Path $canonical 'SAVANNAZ-Cheetah-Service.exe'" in worker
    assert "sc.exe delete 'SAVANNAZCheetahService'" in worker
    assert "& $serviceHost remove" in worker
    removal = worker.split("$legacyConfigPath = Join-Path $legacyRunnerRoot 'config.json'", 1)[1]
    removal = removal.split("$stage = 'remover o registro do aplicativo'", 1)[0]
    assert "[string]$legacyConfig.product -eq 'SAVANNAZ Cheetah'" in removal
    preserved = worker.split("if ($RemoveData -eq 'true') {", 1)[0]
    assert "Savannaz\\Cheetah')" not in preserved.split("$stage = 'remover os arquivos do aplicativo'", 1)[1]
    # C:\\RPA-Agent pode conter dados de outra instalação: nunca é apagado.
    assert "Remove-OwnedTreeWithRetry $legacyRunnerRoot" not in worker


def test_native_payload_ships_cheetah_binaries_and_uv():
    source = _read_repo_file("installer_tooling/windows/cheetah/build_installer.py")

    for name in ("SAVANNAZ-Cheetah.exe", "SAVANNAZ-Cheetah-Service.exe", "SAVANNAZ-Cheetah-Session-Broker.exe"):
        assert f'Path("{name}")' in source
    assert 'Path("tools/uv.exe")' in source
    assert "RPA-Agent" not in source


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
    assert "new { grant = descriptor.EnrollmentGrant, port, tls_cert_sha256 = deviceCertificateSha256 }" in client
    assert "payload.Bootstrap.Port != port" in client
    assert app.count("EnsureAvailablePort(") == 1


def test_cheetah_enrollment_is_pinned_and_device_certificate_precedes_redemption():
    root = Path(__file__).resolve().parents[2]
    app = (root / "installers/src/Savannaz.Cheetah.Setup/App.xaml.cs").read_text(encoding="utf-8")
    client = (root / "installers/src/Savannaz.Cheetah.Setup/EnrollmentClient.cs").read_text(encoding="utf-8")
    worker = (root / "installers/src/Savannaz.Cheetah.Setup/native-install-worker.ps1").read_text(encoding="utf-8")

    # O certificado do Device nasce antes do resgate, cuja resposta grava o pin.
    assert app.index("CheetahTlsMaterial.Prepare()") < app.index("EnrollmentClient.RedeemAsync(")
    assert "ServerCertificateCustomValidationCallback" in client
    assert "UseProxy = false" in client
    assert "AllowAutoRedirect = false" in client
    # A chave fica protegida antes do conteúdo e o pin do Lion vai ao config.json.
    assert "function Write-CheetahProtectedText" in worker
    assert "control_room_tls_sha256 = ([string]$options.controlRoomTlsSha256).ToLowerInvariant()" in worker
    assert worker.index("Install-CheetahTls\n") < worker.index("$configJson = $config | ConvertTo-Json") or \
        worker.index("Install-CheetahTls\r\n") < worker.index("$configJson = $config | ConvertTo-Json")
    assert "if ($tlsWritten)" in worker


def test_cheetah_install_over_existing_runner_is_idempotent():
    """
    Instalar por cima de um Cheetah existente não pode falhar porque o
    Credential Provider já está registrado, nem apagar o serviço ou a
    entrada de desinstalação que já funcionavam quando a atualização falha.
    """
    worker = (
        Path(__file__).resolve().parents[2]
        / "installers/src/Savannaz.Cheetah.Setup/native-install-worker.ps1"
    ).read_text(encoding="utf-8")

    assert "function Test-ProviderAlreadyCurrent" in worker
    assert "if (Test-ProviderAlreadyCurrent $providerDll)" in worker
    assert worker.index("Stop-ExistingCheetahService\n") < worker.index(
        "\n    Copy-CheetahPayload"
    ) or worker.index("Stop-ExistingCheetahService\r\n") < worker.index(
        "\n    Copy-CheetahPayload"
    )
    assert "-not $existingServicePresent" in worker
    assert "if (-not $uninstallKeyExisted)" in worker
    assert "Start-Service -Name $serviceName" in worker


def test_upgrade_waits_for_runner_processes_and_renames_locked_files():
    """
    Na atualização o serviço pode constar parado enquanto o executável
    ainda sai. A cópia espera os processos do Cheetah e, se um arquivo
    continuar em uso, renomeia o antigo em vez de falhar. Nenhum processo
    é encerrado à força.
    """
    worker = _read_repo_file(INSTALL_WORKER)
    body = worker.split("\ntry {", 1)[1]
    copy = worker.split("function Copy-CheetahPayload", 1)[1].split("\ntry {", 1)[0]

    assert body.index("Stop-ExistingCheetahService") < body.index("Wait-CheetahProcessesExit")
    assert body.index("Wait-CheetahProcessesExit") < body.index("\n    Copy-CheetahPayload")
    assert "catch [IO.IOException]" in copy
    assert "Rename-Item -LiteralPath $target" in copy
    assert "Stop-Process" not in worker
