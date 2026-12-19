from inspect import signature
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import ssl
from datetime import datetime, timedelta, timezone
from pathlib import Path
import shutil
import subprocess
import sys
import threading
import uuid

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


def test_native_installer_has_allowlisted_structured_completion_report():
    root = Path(__file__).resolve().parents[2]
    project = (root / "installers/src/Savannaz.Lion.Setup/Savannaz.Lion.Setup.csproj").read_text(encoding="utf-8")
    summary = (root / "installers/src/Savannaz.Lion.Setup/LionInstallationSummary.cs").read_text(encoding="utf-8")
    writer = (root / "installers/src/Savannaz.Lion.Setup/LionInstallationSummaryPdfWriter.cs").read_text(encoding="utf-8")
    worker_result = (root / "installers/src/Savannaz.Lion.Setup/LionWorkerResult.cs").read_text(encoding="utf-8")

    assert 'PackageReference Include="PDFsharp-MigraDoc-GDI" Version="6.2.4"' in project
    assert 'FileName = "SAVANNAZ-Lion-Installation-Summary.pdf"' in writer
    assert "LionInstallationFacts" in worker_result
    assert "LionInstallationSummaryFactory" in summary
    prohibited = ("password", "token", "secret", "connectionstring")
    record_contract = summary.split("public sealed record LionInstallationSummary(", 1)[1].split(");", 1)[0].casefold()
    assert all(name not in record_contract for name in prohibited)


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
    assert "Set-SavannazRuntimeKeys -Settings $settings" in launcher_text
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


@pytest.mark.skipif(sys.platform != "win32", reason="ACL contract is Windows-specific")
def test_ephemeral_postgres_secret_is_current_user_readable_without_utf8_bom():
    root = Path(__file__).resolve().parents[2]
    common = root / "packaging/windows/lion/scripts/Common.ps1"
    powershell = shutil.which("powershell.exe") or shutil.which("powershell")
    assert powershell is not None
    common_literal = str(common).replace("'", "''")
    script = f"""
. '{common_literal}'
$secretPath = New-SavannazEphemeralSecretFile -Value 'synthetic-secret'
try {{
    $bytes = [IO.File]::ReadAllBytes($secretPath)
    if ($bytes.Length -ne 16) {{ exit 11 }}
    if ($bytes.Length -ge 3 -and $bytes[0] -eq 0xEF -and $bytes[1] -eq 0xBB -and $bytes[2] -eq 0xBF) {{ exit 12 }}
    if ([IO.File]::ReadAllText($secretPath) -ne 'synthetic-secret') {{ exit 13 }}
}} finally {{
    $currentSid = [Security.Principal.WindowsIdentity]::GetCurrent().User.Value
    & icacls.exe $secretPath /grant:r "*${{currentSid}}:F" | Out-Null
    Remove-Item -LiteralPath $secretPath -Force -ErrorAction SilentlyContinue
}}
"""

    result = subprocess.run(
        [powershell, "-NoProfile", "-NonInteractive", "-Command", script],
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr or result.stdout


@pytest.mark.skipif(sys.platform != "win32", reason="ACL contract is Windows-specific")
def test_postgres_data_access_is_granted_and_revoked_for_the_installer_user(tmp_path: Path):
    root = Path(__file__).resolve().parents[2]
    common = root / "packaging/windows/lion/scripts/Common.ps1"
    data_root = tmp_path / "postgres-data"
    data_root.mkdir()
    powershell = shutil.which("powershell.exe") or shutil.which("powershell")
    assert powershell is not None
    common_literal = str(common).replace("'", "''")
    data_literal = str(data_root).replace("'", "''")
    script = f"""
. '{common_literal}'
$dataRoot = '{data_literal}'
$currentSid = [Security.Principal.WindowsIdentity]::GetCurrent().User.Value
function Test-CurrentUserAce([Security.AccessControl.DirectorySecurity]$Acl) {{
    foreach ($entry in $Acl.Access) {{
        try {{
            $entrySid = $entry.IdentityReference.Translate([Security.Principal.SecurityIdentifier]).Value
            if ($entrySid -eq $currentSid -and $entry.AccessControlType -eq 'Allow') {{ return $true }}
        }} catch {{ }}
    }}
    return $false
}}
try {{
    & icacls.exe $dataRoot /inheritance:r /grant:r '*S-1-5-18:F' '*S-1-5-32-544:F' | Out-Null
    Grant-SavannazCurrentUserDirectoryAccess $dataRoot
    if (-not (Test-CurrentUserAce (Get-Acl -LiteralPath $dataRoot))) {{ exit 21 }}
    Revoke-SavannazCurrentUserDirectoryAccess $dataRoot
    if (Test-CurrentUserAce (Get-Acl -LiteralPath $dataRoot)) {{ exit 22 }}
}} finally {{
    & icacls.exe $dataRoot /grant:r "*${{currentSid}}:F" | Out-Null
}}
"""

    result = subprocess.run(
        [powershell, "-NoProfile", "-NonInteractive", "-Command", script],
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr or result.stdout


@pytest.mark.skipif(sys.platform != "win32", reason="PowerShell contract is Windows-specific")
def test_optional_installer_input_property_uses_the_requested_default():
    root = Path(__file__).resolve().parents[2]
    common = root / "packaging/windows/lion/scripts/Common.ps1"
    powershell = shutil.which("powershell.exe") or shutil.which("powershell")
    assert powershell is not None
    common_literal = str(common).replace("'", "''")
    script = f"""
. '{common_literal}'
$inputObject = [pscustomobject]@{{ installPath = 'C:\\Savannaz' }}
$value = Get-SavannazOptionalProperty -InputObject $inputObject -Name 'snapshotPath' -DefaultValue 'missing'
if ($value -ne 'missing') {{ exit 31 }}
"""

    result = subprocess.run(
        [powershell, "-NoProfile", "-NonInteractive", "-Command", script],
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr or result.stdout


@pytest.mark.skipif(sys.platform != "win32", reason="PowerShell contract is Windows-specific")
def test_busy_port_filter_allows_only_explicitly_managed_ports():
    root = Path(__file__).resolve().parents[2]
    common = root / "packaging/windows/lion/scripts/Common.ps1"
    powershell = shutil.which("powershell.exe") or shutil.which("powershell")
    assert powershell is not None
    common_literal = str(common).replace("'", "''")
    script = f"""
. '{common_literal}'
function Test-TcpPortFree {{ param([int]$Port) return $Port -eq 9000 }}
$allowed = @(Get-SavannazBusyPorts -Ports @(9000, 5437) -AllowedBusyPorts @(5437))
$blocked = @(Get-SavannazBusyPorts -Ports @(9000, 5437) -AllowedBusyPorts @())
if ($allowed.Count -ne 0) {{ exit 41 }}
if ($blocked.Count -ne 1 -or $blocked[0] -ne 5437) {{ exit 42 }}
"""

    result = subprocess.run(
        [powershell, "-NoProfile", "-NonInteractive", "-Command", script],
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr or result.stdout


@pytest.mark.skipif(sys.platform != "win32", reason="PowerShell contract is Windows-specific")
def test_repair_keeps_the_existing_database_secret_when_no_replacement_is_requested():
    root = Path(__file__).resolve().parents[2]
    common = root / "packaging/windows/lion/scripts/Common.ps1"
    powershell = shutil.which("powershell.exe") or shutil.which("powershell")
    assert powershell is not None
    common_literal = str(common).replace("'", "''")
    script = f"""
. '{common_literal}'
$preserved = Select-SavannazSecret -RequestedValue '' -ExistingValue 'existing-secret'
$replaced = Select-SavannazSecret -RequestedValue 'requested-secret' -ExistingValue 'existing-secret'
if ($preserved -ne 'existing-secret') {{ exit 51 }}
if ($replaced -ne 'requested-secret') {{ exit 52 }}
"""

    result = subprocess.run(
        [powershell, "-NoProfile", "-NonInteractive", "-Command", script],
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr or result.stdout


@pytest.mark.skipif(sys.platform != "win32", reason="PowerShell service lifecycle is Windows-specific")
def test_service_stop_is_idempotent_when_the_service_disappears_during_repair():
    root = Path(__file__).resolve().parents[2]
    common = root / "packaging/windows/lion/scripts/Common.ps1"
    powershell = shutil.which("powershell.exe") or shutil.which("powershell")
    assert powershell is not None
    common_literal = str(common).replace("'", "''")
    script = f"""
$script:serviceExists = $true
function Get-Service {{
    param([string]$Name, [object]$ErrorAction)
    if ($script:serviceExists) {{ return [pscustomobject]@{{ Name = $Name; Status = 'Running' }} }}
    return $null
}}
function Stop-Service {{
    param([string]$Name, [switch]$Force, [object]$ErrorAction)
    $script:serviceExists = $false
    throw [InvalidOperationException]::new("Service disappeared during stop")
}}
. '{common_literal}'
$changed = Stop-SavannazServiceIfPresent -Name 'SavannazPostgreSQL' -TimeoutSeconds 1
if ($changed -ne $false) {{ exit 61 }}
"""

    result = subprocess.run(
        [powershell, "-NoProfile", "-NonInteractive", "-Command", script],
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr or result.stdout


@pytest.mark.skipif(sys.platform != "win32", reason="PowerShell service lifecycle is Windows-specific")
def test_service_start_waits_until_a_new_registration_is_visible():
    root = Path(__file__).resolve().parents[2]
    common = root / "packaging/windows/lion/scripts/Common.ps1"
    powershell = shutil.which("powershell.exe") or shutil.which("powershell")
    assert powershell is not None
    common_literal = str(common).replace("'", "''")
    script = f"""
$script:queries = 0
$script:status = 'Stopped'
function Get-Service {{
    param([string]$Name, [object]$ErrorAction)
    $script:queries++
    if ($script:queries -lt 3) {{ return $null }}
    return [pscustomobject]@{{ Name = $Name; Status = $script:status }}
}}
function Start-Service {{
    param([string]$Name, [object]$ErrorAction)
    $script:status = 'Running'
}}
. '{common_literal}'
Start-SavannazServiceWhenAvailable -Name 'SavannazPostgreSQL' -TimeoutSeconds 2
if ($script:queries -lt 3 -or $script:status -ne 'Running') {{ exit 62 }}
"""

    result = subprocess.run(
        [powershell, "-NoProfile", "-NonInteractive", "-Command", script],
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr or result.stdout


def _write_self_signed_certificate(directory: Path, common_name: str = "SAVANNAZ Lion (teste)") -> None:
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import NameOID

    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, common_name)])
    now = datetime.now(timezone.utc)
    certificate = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(days=1))
        .not_valid_after(now + timedelta(days=1))
        .add_extension(x509.SubjectAlternativeName([x509.DNSName("outro-nome.invalid")]), critical=False)
        .sign(key, hashes.SHA256())
    )
    (directory / "lion.crt").write_bytes(certificate.public_bytes(serialization.Encoding.PEM))
    (directory / "lion.key").write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )


@pytest.mark.skipif(sys.platform != "win32", reason="PowerShell health probe is Windows-specific")
def test_lion_health_probe_rejects_a_certificate_that_is_not_the_installed_one(tmp_path: Path):
    root = Path(__file__).resolve().parents[2]
    health_script = root / "packaging/windows/lion/scripts/health.ps1"
    powershell = shutil.which("powershell.exe") or shutil.which("powershell")
    assert powershell is not None
    served = tmp_path / "served"
    expected = tmp_path / "expected"
    served.mkdir()
    expected.mkdir()
    _write_self_signed_certificate(served)
    _write_self_signed_certificate(expected)
    requested_paths: list[str] = []

    class HealthHandler(BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802 - BaseHTTPRequestHandler contract
            requested_paths.append(self.path)
            self.send_response(200)
            self.end_headers()

        def log_message(self, format, *args):  # noqa: A002 - BaseHTTPRequestHandler contract
            return

    server = ThreadingHTTPServer(("127.0.0.1", 0), HealthHandler)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(served / "lion.crt", served / "lion.key")
    server.socket = context.wrap_socket(server.socket, server_side=True)
    server_thread = threading.Thread(target=server.serve_forever, daemon=True)
    server_thread.start()
    input_file = tmp_path / "health-input.json"
    input_file.write_text(
        json.dumps({"httpPort": server.server_address[1], "tlsDirectory": str(expected), "healthTimeoutSeconds": 3}),
        encoding="utf-8",
    )
    try:
        result = subprocess.run(
            [powershell, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
             "-File", str(health_script), "-InputFile", str(input_file)],
            capture_output=True,
            text=True,
            check=False,
            timeout=30,
        )
    finally:
        server.shutdown()
        server.server_close()
        server_thread.join(timeout=5)

    assert result.returncode != 0
    assert requested_paths == []


@pytest.mark.skipif(sys.platform != "win32", reason="PowerShell health probe is Windows-specific")
def test_lion_health_probe_uses_the_unauthenticated_readiness_endpoint(tmp_path: Path):
    root = Path(__file__).resolve().parents[2]
    health_script = root / "packaging/windows/lion/scripts/health.ps1"
    powershell = shutil.which("powershell.exe") or shutil.which("powershell")
    assert powershell is not None

    requested_paths: list[str] = []

    class HealthHandler(BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802 - BaseHTTPRequestHandler contract
            requested_paths.append(self.path)
            body = b'{"status":"ready","service":"rpa-control-room"}'
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format, *args):  # noqa: A002 - BaseHTTPRequestHandler contract
            return

    tls_directory = tmp_path / "tls"
    tls_directory.mkdir()
    _write_self_signed_certificate(tls_directory)
    server = ThreadingHTTPServer(("127.0.0.1", 0), HealthHandler)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(tls_directory / "lion.crt", tls_directory / "lion.key")
    server.socket = context.wrap_socket(server.socket, server_side=True)
    server_thread = threading.Thread(target=server.serve_forever, daemon=True)
    server_thread.start()
    input_file = tmp_path / "health-input.json"
    input_file.write_text(
        json.dumps({"httpPort": server.server_address[1], "tlsDirectory": str(tls_directory)}),
        encoding="utf-8",
    )

    try:
        result = subprocess.run(
            [
                powershell,
                "-NoProfile",
                "-NonInteractive",
                "-ExecutionPolicy",
                "Bypass",
                "-File",
                str(health_script),
                "-InputFile",
                str(input_file),
            ],
            capture_output=True,
            text=True,
            check=False,
            timeout=15,
        )
    finally:
        server.shutdown()
        server.server_close()
        server_thread.join(timeout=5)

    assert result.returncode == 0, result.stderr or result.stdout
    assert requested_paths == ["/health/ready"]


@pytest.mark.skipif(sys.platform != "win32", reason="PowerShell JSON writer is Windows-specific")
def test_lion_json_writer_emits_bom_free_utf8_consumable_by_python(tmp_path: Path):
    root = Path(__file__).resolve().parents[2]
    common = root / "packaging/windows/lion/scripts/Common.ps1"
    powershell = shutil.which("powershell.exe") or shutil.which("powershell")
    assert powershell is not None
    common_literal = str(common).replace("'", "''")
    output = tmp_path / "config.json"
    output_literal = str(output).replace("'", "''")
    script = f"""
. '{common_literal}'
Write-SavannazJsonFile -Path '{output_literal}' -Value ([ordered]@{{
    control_room_url = 'http://lion.local:9001'
    port = 9001
}}) -Depth 4
"""

    result = subprocess.run(
        [powershell, "-NoProfile", "-NonInteractive", "-Command", script],
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr or result.stdout
    raw = output.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf")
    assert json.loads(raw.decode("utf-8")) == {
        "control_room_url": "http://lion.local:9001",
        "port": 9001,
    }


@pytest.mark.skipif(sys.platform != "win32", reason="Windows registry contract is Windows-specific")
def test_lion_registration_helper_materializes_installed_apps_metadata(tmp_path: Path):
    root = Path(__file__).resolve().parents[2]
    common = root / "packaging/windows/lion/scripts/Common.ps1"
    powershell = shutil.which("powershell.exe") or shutil.which("powershell")
    assert powershell is not None
    common_literal = str(common).replace("'", "''")
    install_root = tmp_path / "Lion"
    install_root.mkdir()
    uninstaller = install_root / "SAVANNAZ-Lion-Uninstall.exe"
    uninstaller.write_bytes(b"MZ-test")
    registry_path = rf"HKCU:\Software\SAVANNAZ\InstallerTests\{uuid.uuid4().hex}"
    install_literal = str(install_root).replace("'", "''")
    uninstaller_literal = str(uninstaller).replace("'", "''")
    registry_literal = registry_path.replace("'", "''")
    script = f"""
. '{common_literal}'
try {{
    Register-SavannazInstalledApplication -RegistryPath '{registry_literal}' -InstallPath '{install_literal}' -UninstallerPath '{uninstaller_literal}' -DisplayVersion '9.8.7' -EstimatedSize 123
    Get-ItemProperty -LiteralPath '{registry_literal}' |
        Select-Object DisplayName,DisplayVersion,Publisher,InstallLocation,UninstallString,EstimatedSize,NoModify,NoRepair |
        ConvertTo-Json -Compress
}} finally {{
    Remove-Item -LiteralPath '{registry_literal}' -Recurse -Force -ErrorAction SilentlyContinue
}}
"""

    result = subprocess.run(
        [powershell, "-NoProfile", "-NonInteractive", "-Command", script],
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr or result.stdout
    metadata = json.loads(result.stdout.strip().splitlines()[-1])
    assert metadata["DisplayName"] == "SAVANNAZ Lion"
    assert metadata["DisplayVersion"] == "9.8.7"
    assert metadata["Publisher"] == "SAVANNAZ"
    assert Path(metadata["InstallLocation"]) == install_root
    assert str(uninstaller) in metadata["UninstallString"]
    assert metadata["EstimatedSize"] == 123
    assert metadata["NoModify"] == 1
    assert metadata["NoRepair"] == 1


@pytest.mark.skipif(sys.platform != "win32", reason="PowerShell environment parsing is Windows-specific")
def test_lion_environment_value_helper_preserves_existing_identity_key():
    root = Path(__file__).resolve().parents[2]
    common = root / "packaging/windows/lion/scripts/Common.ps1"
    powershell = shutil.which("powershell.exe") or shutil.which("powershell")
    assert powershell is not None
    common_literal = str(common).replace("'", "''")
    script = f"""
. '{common_literal}'
$environment = @('SAFE=value', 'SAVANNAZ_IDENTITY_KEY=preserved-value=with-padding')
$value = Get-SavannazEnvironmentValue -Environment $environment -Name 'SAVANNAZ_IDENTITY_KEY'
if ($value -ne 'preserved-value=with-padding') {{ exit 71 }}
"""

    result = subprocess.run(
        [powershell, "-NoProfile", "-NonInteractive", "-Command", script],
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr or result.stdout


@pytest.mark.skipif(sys.platform != "win32", reason="PowerShell protected settings are Windows-specific")
def test_lion_database_configuration_preserves_runtime_keys_without_bom(tmp_path: Path):
    root = Path(__file__).resolve().parents[2]
    configure = root / "packaging/windows/lion/scripts/configure-database.ps1"
    powershell = shutil.which("powershell.exe") or shutil.which("powershell")
    assert powershell is not None
    program_data = tmp_path / "ProgramData"
    input_file = tmp_path / "installer-input.json"
    payload = {
        "databaseMode": "local",
        "databaseHost": "127.0.0.1",
        "databasePort": 5435,
        "databaseName": "savannaz",
        "databaseUser": "savannaz",
        "databasePassword": "database-test-value",
        "databaseSslMode": "disable",
        "httpPort": 9001,
        "agentTokenKey": "agent-key-first",
        "identityKey": "identity-key-first",
    }
    input_file.write_text(json.dumps(payload), encoding="utf-8")
    configure_literal = str(configure).replace("'", "''")
    input_literal = str(input_file).replace("'", "''")
    program_data_literal = str(program_data).replace("'", "''")
    script = f"""
$env:ProgramData = '{program_data_literal}'
function global:icacls.exe {{ $global:LASTEXITCODE = 0 }}
try {{
    & '{configure_literal}' -InputFile '{input_literal}'
    if ($LASTEXITCODE -ne 0) {{ exit $LASTEXITCODE }}
}} finally {{ Remove-Item Function:global:icacls.exe -ErrorAction SilentlyContinue }}
"""

    first = subprocess.run(
        [powershell, "-NoProfile", "-NonInteractive", "-Command", script],
        capture_output=True,
        text=True,
        check=False,
    )
    assert first.returncode == 0, first.stderr or first.stdout

    payload["agentTokenKey"] = "agent-key-second"
    payload["identityKey"] = "identity-key-second"
    input_file.write_text(json.dumps(payload), encoding="utf-8")
    second = subprocess.run(
        [powershell, "-NoProfile", "-NonInteractive", "-Command", script],
        capture_output=True,
        text=True,
        check=False,
    )
    assert second.returncode == 0, second.stderr or second.stdout

    settings_file = program_data / "Savannaz/Lion/config/settings.json"
    raw = settings_file.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf")
    settings = json.loads(raw.decode("utf-8"))
    assert settings["schemaVersion"] == 3
    assert settings["agentTokenKey"] == "agent-key-first"
    assert settings["identityKey"] == "identity-key-first"


@pytest.mark.skipif(sys.platform != "win32", reason="PowerShell runtime environment is Windows-specific")
def test_lion_runtime_environment_exposes_identity_and_agent_keys():
    root = Path(__file__).resolve().parents[2]
    common = root / "packaging/windows/lion/scripts/Common.ps1"
    run_lion = root / "packaging/windows/lion/scripts/run-lion.ps1"
    powershell = shutil.which("powershell.exe") or shutil.which("powershell")
    assert powershell is not None
    common_literal = str(common).replace("'", "''")
    script = f"""
. '{common_literal}'
$settings = [pscustomobject]@{{
    agentTokenKey = 'agent-runtime-value'
    identityKey = 'identity-runtime-value'
}}
Set-SavannazRuntimeKeys -Settings $settings
if ($env:SAVANNAZ_AGENT_TOKEN_KEY -ne 'agent-runtime-value') {{ exit 72 }}
if ($env:SAVANNAZ_IDENTITY_KEY -ne 'identity-runtime-value') {{ exit 73 }}
"""

    result = subprocess.run(
        [powershell, "-NoProfile", "-NonInteractive", "-Command", script],
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr or result.stdout
    assert "Set-SavannazRuntimeKeys -Settings $settings" in run_lion.read_text(encoding="utf-8-sig")


@pytest.mark.skipif(sys.platform != "win32", reason="PowerShell readiness diagnostics are Windows-specific")
def test_lion_readiness_diagnostic_reports_safe_failed_checks(tmp_path: Path):
    root = Path(__file__).resolve().parents[2]
    common = root / "packaging/windows/lion/scripts/Common.ps1"
    powershell = shutil.which("powershell.exe") or shutil.which("powershell")
    assert powershell is not None
    packaged_common = tmp_path / "Common.ps1"
    packaged_common.write_text(
        common.read_text(encoding="utf-8-sig"),
        encoding="utf-8-sig",
    )
    common_literal = str(packaged_common).replace("'", "''")
    script = f"""
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
. '{common_literal}'
$body = '{{"status":"not_ready","checks":{{"database":"ready","schema_revision":"a7c9","background_workers":"running","agent_token_protection":"unavailable"}}}}'
Get-SavannazReadinessFailure -ResponseBody $body -ServiceStatus 'Running' -LastErrorType 'WebException' |
    ConvertTo-Json -Depth 5 -Compress
"""

    result = subprocess.run(
        [powershell, "-NoProfile", "-NonInteractive", "-Command", script],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="strict",
        check=False,
    )

    assert result.returncode == 0, result.stderr or result.stdout
    diagnostic = json.loads(result.stdout.strip().splitlines()[-1])
    assert "proteção dos tokens dos Agents" in diagnostic["message"]
    assert diagnostic["details"] == {
        "serviceStatus": "Running",
        "database": "ready",
        "schemaRevisionAvailable": True,
        "backgroundWorkers": "running",
        "agentTokenProtection": "unavailable",
        "lastErrorType": "WebException",
    }
    assert "a7c9" not in result.stdout


def test_lion_update_pipeline_registers_materialized_payload_before_readiness():
    root = Path(__file__).resolve().parents[2]
    worker = (
        root / "installers/src/Savannaz.Lion.Setup/native-install-worker.ps1"
    ).read_text(encoding="utf-8")

    registration = worker.index("Register-SavannazInstalledApplication")
    readiness = worker.index("scripts\\health.ps1")

    assert registration < readiness
    assert "Remove-Item -LiteralPath $uninstallKey" not in worker


def _run_powershell_file(script_path: Path, *arguments: str) -> subprocess.CompletedProcess:
    powershell = shutil.which("powershell.exe") or shutil.which("powershell")
    assert powershell is not None
    return subprocess.run(
        [powershell, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", str(script_path), *arguments],
        capture_output=True,
        check=False,
    )


def _prepare_lion_rollback(tmp_path: Path, *, install_services_exit: int) -> tuple[Path, Path, Path]:
    root = Path(__file__).resolve().parents[2]
    scripts = tmp_path / "runner" / "scripts"
    scripts.mkdir(parents=True)
    for name in ("rollback.ps1", "Common.ps1"):
        shutil.copy(root / "packaging/windows/lion/scripts" / name, scripts / name)

    install_path = tmp_path / "install"
    install_path.mkdir()
    (install_path / "version.txt").write_text("1.0.18", encoding="utf-8")
    snapshot = tmp_path / "snapshot"
    (snapshot / "scripts").mkdir(parents=True)
    (snapshot / "version.txt").write_text("1.0.17", encoding="utf-8")
    marker = tmp_path / "services-registered.txt"
    marker_literal = str(marker).replace("'", "''")
    (snapshot / "scripts" / "install-services.ps1").write_text(
        "param([string]$InputFile)\n"
        f"Set-Content -LiteralPath '{marker_literal}' -Value $InputFile\n"
        "[ordered]@{ ok = $false; code = 'service_install_failed'; message = 'Falha ao registrar o Control Room.' }"
        " | ConvertTo-Json -Compress\n"
        f"exit {install_services_exit}\n",
        encoding="utf-8",
    )
    input_file = tmp_path / "input.json"
    input_file.write_text(
        json.dumps({"installPath": str(install_path), "snapshotPath": str(snapshot)}),
        encoding="utf-8",
    )
    return scripts / "rollback.ps1", input_file, marker


def _require_no_installed_lion_services() -> None:
    for service in ("SavannazLion", "SavannazPostgreSQL"):
        probe = subprocess.run(
            ["sc.exe", "query", service], capture_output=True, text=True, check=False
        )
        if probe.returncode == 0:
            pytest.skip(f"{service} instalado nesta máquina; o rollback real pararia o serviço.")


@pytest.mark.skipif(sys.platform != "win32", reason="PowerShell rollback is Windows-specific")
def test_lion_rollback_reregisters_services_after_restoring_the_snapshot(tmp_path: Path):
    _require_no_installed_lion_services()
    rollback, input_file, marker = _prepare_lion_rollback(tmp_path, install_services_exit=0)

    result = _run_powershell_file(rollback, "-InputFile", str(input_file))

    stdout = result.stdout.decode("utf-8", errors="replace")
    assert result.returncode == 0, stdout + result.stderr.decode("utf-8", errors="replace")
    assert (tmp_path / "install" / "version.txt").read_text(encoding="utf-8") == "1.0.17"
    assert marker.is_file(), "a versão restaurada precisa registrar os serviços de novo"
    assert '"code":"rollback_complete"' in stdout.splitlines()[-1]


@pytest.mark.skipif(sys.platform != "win32", reason="PowerShell rollback is Windows-specific")
def test_lion_rollback_fails_visibly_when_restored_services_do_not_start(tmp_path: Path):
    _require_no_installed_lion_services()
    rollback, input_file, marker = _prepare_lion_rollback(tmp_path, install_services_exit=40)

    result = _run_powershell_file(rollback, "-InputFile", str(input_file))

    stdout = result.stdout.decode("utf-8", errors="replace")
    assert result.returncode == 70
    assert marker.is_file()
    final = json.loads(stdout.splitlines()[-1])
    assert final["code"] == "rollback_failed"
    assert "Falha ao registrar o Control Room." in final["message"]


@pytest.mark.skipif(sys.platform != "win32", reason="PowerShell diagnostics are Windows-specific")
def test_lion_installer_diagnostic_keeps_the_failure_and_hides_secrets(tmp_path: Path):
    root = Path(__file__).resolve().parents[2]
    common_literal = str(root / "packaging/windows/lion/scripts/Common.ps1").replace("'", "''")
    rejected_dir_literal = str(tmp_path / "logs").replace("'", "''")
    script = tmp_path / "diagnostic.ps1"
    script.write_text(
        f"""
[Console]::OutputEncoding = New-Object Text.UTF8Encoding($false)
. '{common_literal}'
$secret = 'p@ss/word!'
$escaped = [Uri]::EscapeDataString($secret)
$reference = New-SavannazDiagnosticReference -Prefix 'LION'
$text = Format-SavannazInstallerDiagnostic -Reference $reference -Fields ([ordered]@{{
    'Etapa' = 'copia_dos_arquivos'
    'Erro' = 'Acesso negado ao arquivo python312.dll'
}}) -StepOutput @("senha $secret", "escapada $escaped", 'url postgresql://user:outra-senha@host:5432/db') -Secrets @($secret, '', $null)
$pem = "-----BEGIN PRIVATE KEY-----`nCHAVE-SECRETA`n-----END PRIVATE KEY-----"
$pemText = Protect-SavannazDiagnosticText -Text "antes $pem depois"
$rejected = try {{ Write-SavannazInstallerDiagnostic -Reference '..\\fora' -Text 'x' -Directory '{rejected_dir_literal}'; 'aceitou' }} catch {{ 'recusou' }}
[ordered]@{{ reference = $reference; escaped = $escaped; text = $text; pem = $pemText; rejected = $rejected }} | ConvertTo-Json -Compress
""",
        encoding="utf-8-sig",
    )

    result = _run_powershell_file(script)

    assert result.returncode == 0, result.stderr.decode("utf-8", errors="replace")
    payload = json.loads(result.stdout.decode("utf-8"))
    text = payload["text"]
    assert payload["reference"].startswith("LION-")
    assert len(payload["reference"]) == 26
    assert payload["reference"] in text
    assert "copia_dos_arquivos" in text
    assert "python312.dll" in text
    assert "(nenhuma)" in text
    for leaked in ("p@ss/word!", payload["escaped"], "outra-senha"):
        assert leaked not in text
    assert "[PROTEGIDO]" in text
    assert payload["pem"] == "antes [PROTEGIDO] depois"
    assert payload["rejected"] == "recusou"
    assert not (tmp_path / "logs").exists()


def test_lion_install_worker_records_the_real_failure_with_the_displayed_reference():
    root = Path(__file__).resolve().parents[2]
    worker = (root / "installers/src/Savannaz.Lion.Setup/native-install-worker.ps1").read_text(encoding="utf-8")

    assert "New-SavannazDiagnosticReference -Prefix 'LION'" in worker
    assert "Write-SavannazInstallerDiagnostic -Reference $diagnosticReference" in worker
    assert "reference = $diagnosticReference" in worker
    assert "-File $rollback -InputFile $inputFile | Out-Null" not in worker
    for stage in (
        "copia_dos_arquivos",
        "registro_no_windows",
        "certificado_https",
        "configuracao_do_control_room",
        "superadministrador",
    ):
        assert f"$currentStage = '{stage}'" in worker


@pytest.mark.skipif(sys.platform != "win32", reason="Windows process lifecycle")
def test_lion_install_stops_leftover_processes_inside_the_install_folder_only(tmp_path: Path):
    root = Path(__file__).resolve().parents[2]
    ping = Path(shutil.which("ping.exe") or r"C:\Windows\System32\ping.exe")
    install_root = tmp_path / "Lion"
    (install_root / "runtime" / "python").mkdir(parents=True)
    (install_root / "postgres" / "bin").mkdir(parents=True)
    outside = tmp_path / "Lion2"
    outside.mkdir()
    leftover = install_root / "runtime" / "python" / "python.exe"
    postgres = install_root / "postgres" / "bin" / "postgres.exe"
    neighbour = outside / "python.exe"
    for target in (leftover, postgres, neighbour):
        shutil.copy(ping, target)
    processes = [
        subprocess.Popen([str(target), "-n", "120", "127.0.0.1"], stdout=subprocess.DEVNULL)
        for target in (leftover, postgres, neighbour)
    ]
    try:
        common_literal = str(root / "packaging/windows/lion/scripts/Common.ps1").replace("'", "''")
        root_literal = str(install_root).replace("'", "''")
        script = tmp_path / "stop.ps1"
        script.write_text(
            f". '{common_literal}'\n"
            f"@(Stop-SavannazProcessesUnderPath -Root '{root_literal}') | ConvertTo-Json -Compress\n",
            encoding="utf-8-sig",
        )

        result = _run_powershell_file(script)

        assert result.returncode == 0, result.stderr.decode("utf-8", errors="replace")
        assert f"python.exe ({processes[0].pid})" in result.stdout.decode("utf-8")
        processes[0].wait(timeout=15)
        assert processes[1].poll() is None, "postgres.exe nunca é derrubado à força"
        assert processes[2].poll() is None, "processo fora da pasta de instalação não pode ser encerrado"
    finally:
        for process in processes:
            if process.poll() is None:
                process.kill()
                process.wait(timeout=15)


def _start_fake_lion_process(tmp_path: Path) -> tuple[Path, subprocess.Popen]:
    ping = Path(shutil.which("ping.exe") or r"C:\Windows\System32\ping.exe")
    install_root = tmp_path / "Lion"
    (install_root / "runtime" / "python").mkdir(parents=True)
    leftover = install_root / "runtime" / "python" / "python.exe"
    shutil.copy(ping, leftover)
    return install_root, subprocess.Popen([str(leftover), "-n", "120", "127.0.0.1"], stdout=subprocess.DEVNULL)


def _stop_under_path_script(tmp_path: Path, install_root: Path, overrides: str) -> Path:
    root = Path(__file__).resolve().parents[2]
    common_literal = str(root / "packaging/windows/lion/scripts/Common.ps1").replace("'", "''")
    root_literal = str(install_root).replace("'", "''")
    script = tmp_path / "stop.ps1"
    # Funções definidas depois do Common.ps1 têm precedência sobre os cmdlets:
    # simulam um processo que o Stop-Process não consegue encerrar.
    script.write_text(
        f". '{common_literal}'\n"
        f"{overrides}\n"
        f"@(Stop-SavannazProcessesUnderPath -Root '{root_literal}' -TimeoutSeconds 1 -ForceTimeoutSeconds 5) | ConvertTo-Json -Compress\n",
        encoding="utf-8-sig",
    )
    return script


@pytest.mark.skipif(sys.platform != "win32", reason="Windows process lifecycle")
def test_lion_install_falls_back_to_taskkill_when_stop_process_does_not_end_the_process(tmp_path: Path):
    install_root, process = _start_fake_lion_process(tmp_path)
    try:
        script = _stop_under_path_script(tmp_path, install_root, "function Stop-Process { }")

        result = _run_powershell_file(script)

        assert result.returncode == 0, result.stderr.decode("utf-8", errors="replace")
        assert f"python.exe ({process.pid}, encerrado com taskkill)" in result.stdout.decode("utf-8")
        process.wait(timeout=15)
    finally:
        if process.poll() is None:
            process.kill()
            process.wait(timeout=15)


@pytest.mark.skipif(sys.platform != "win32", reason="Windows process lifecycle")
def test_lion_install_reports_the_stuck_process_without_its_command_line(tmp_path: Path):
    install_root, process = _start_fake_lion_process(tmp_path)
    try:
        script = _stop_under_path_script(
            tmp_path, install_root, "function Stop-Process { }\nfunction Start-Process { }"
        )

        result = _run_powershell_file(script)

        output = (result.stdout + result.stderr).decode("utf-8", errors="replace")
        assert result.returncode != 0
        assert "taskkill: python.exe" in output
        assert f"PID {process.pid}" in output
        assert f"processo pai {os.getpid()}" in output
        assert "127.0.0.1" not in output, "a linha de comando nunca vai para o log"
        assert process.poll() is None
    finally:
        if process.poll() is None:
            process.kill()
            process.wait(timeout=15)


def test_lion_uvicorn_exits_before_winsw_kills_the_service():
    root = Path(__file__).resolve().parents[2]
    launcher = (root / "packaging/windows/lion/scripts/run-lion.ps1").read_text(encoding="utf-8")
    service = (root / "packaging/windows/lion/services/lion-api.xml").read_text(encoding="utf-8")

    # O WinSW 2.x espera 15 s após o Ctrl+C quando não há <stoptimeout>.
    assert "<stoptimeout>" not in service
    assert "--timeout-graceful-shutdown 10" in launcher


def test_lion_prepare_and_rollback_release_the_install_folder_before_copying():
    root = Path(__file__).resolve().parents[2]
    scripts = root / "packaging/windows/lion/scripts"
    prepare = (scripts / "prepare-install.ps1").read_text(encoding="utf-8")
    rollback = (scripts / "rollback.ps1").read_text(encoding="utf-8")

    assert "Stop-SavannazProcessesUnderPath -Root $root" in prepare
    assert "-m fast" in prepare
    assert rollback.index("Stop-SavannazProcessesUnderPath") < rollback.index("Copy-Item -Destination $input.installPath")


def _manifest(*paths: str) -> str:
    return json.dumps({"schemaVersion": 1, "files": [{"path": path, "sha256": "0" * 64} for path in paths]})


@pytest.mark.skipif(sys.platform != "win32", reason="PowerShell helpers are Windows-specific")
def test_lion_bytecode_cleanup_reaches_only_package_code_directories(tmp_path: Path):
    root = Path(__file__).resolve().parents[2]
    install = tmp_path / "install"
    caches = {
        "app": install / "app" / "__pycache__",
        "package": install / "app" / "pydantic_like" / "__pycache__",
        "robot": install / "app" / "workspaces" / "robo" / "__pycache__",
        "outside": tmp_path / "__pycache__",
    }
    for cache in caches.values():
        cache.mkdir(parents=True)
        (cache / "modulo.cpython-312.pyc").write_bytes(b"velho")
    manifest = tmp_path / "bundle-manifest.json"
    manifest.write_text(
        _manifest("app/main.py", "app/pydantic_like/version.py", "app/config.json", "../fora.py", "C:/abs/x.py"),
        encoding="utf-8",
    )
    common_literal = str(root / "packaging/windows/lion/scripts/Common.ps1").replace("'", "''")
    script = tmp_path / "clear.ps1"
    script.write_text(
        f". '{common_literal}'\n"
        f"$dirs = @(Get-SavannazManifestCodeDirectories -ManifestPath '{str(manifest).replace(chr(39), chr(39) * 2)}')\n"
        f"$removed = Clear-SavannazPythonBytecode -Root '{str(install).replace(chr(39), chr(39) * 2)}' -RelativeDirectories $dirs\n"
        "[ordered]@{ dirs = @($dirs | Sort-Object); removed = $removed } | ConvertTo-Json -Compress\n",
        encoding="utf-8-sig",
    )

    result = _run_powershell_file(script)

    assert result.returncode == 0, result.stderr.decode("utf-8", errors="replace")
    payload = json.loads(result.stdout.decode("utf-8"))
    assert payload["dirs"] == ["app", "app\\pydantic_like"]
    assert payload["removed"] == 2
    assert not caches["app"].exists()
    assert not caches["package"].exists()
    assert caches["robot"].exists(), "projetos do operador não são tocados"
    assert caches["outside"].exists(), "nada fora da instalação é apagado"


@pytest.mark.skipif(sys.platform != "win32", reason="PowerShell rollback is Windows-specific")
def test_lion_rollback_replaces_the_runtime_and_drops_stale_bytecode(tmp_path: Path):
    _require_no_installed_lion_services()
    rollback, input_file, marker = _prepare_lion_rollback(tmp_path, install_services_exit=0)
    install = tmp_path / "install"
    snapshot = tmp_path / "snapshot"
    (install / "runtime" / "python" / "Lib").mkdir(parents=True)
    (install / "runtime" / "python" / "Lib" / "so_na_versao_nova.py").write_text("x = 2\n", encoding="utf-8")
    (install / "app" / "__pycache__").mkdir(parents=True)
    (install / "app" / "__pycache__" / "main.cpython-312.pyc").write_bytes(b"novo")
    (install / "app" / "repository").mkdir()
    (install / "app" / "repository" / "robo.zip").write_bytes(b"dados")
    (install / "bundle-manifest.json").write_text(_manifest("app/main.py"), encoding="utf-8")
    (snapshot / "runtime" / "python" / "Lib").mkdir(parents=True)
    (snapshot / "runtime" / "python" / "Lib" / "da_versao_anterior.py").write_text("x = 1\n", encoding="utf-8")
    (snapshot / "app").mkdir()
    (snapshot / "app" / "main.py").write_text("print(1)\n", encoding="utf-8")
    (snapshot / "bundle-manifest.json").write_text(_manifest("app/main.py"), encoding="utf-8")

    result = _run_powershell_file(rollback, "-InputFile", str(input_file))

    stdout = result.stdout.decode("utf-8", errors="replace")
    assert result.returncode == 0, stdout + result.stderr.decode("utf-8", errors="replace")
    assert (install / "runtime" / "python" / "Lib" / "da_versao_anterior.py").is_file()
    assert not (install / "runtime" / "python" / "Lib" / "so_na_versao_nova.py").exists()
    assert not (install / "app" / "__pycache__").exists()
    assert (install / "app" / "repository" / "robo.zip").read_bytes() == b"dados"
    assert marker.is_file()


def test_lion_update_replaces_runtime_and_clears_bytecode_around_the_copy():
    root = Path(__file__).resolve().parents[2]
    worker = (root / "installers/src/Savannaz.Lion.Setup/native-install-worker.ps1").read_text(encoding="utf-8")
    rollback = (root / "packaging/windows/lion/scripts/rollback.ps1").read_text(encoding="utf-8")

    copy = worker.index("Get-ChildItem -LiteralPath $bundle -Force | Copy-Item")
    assert worker.index("Reset-SavannazInstalledRuntime -Root $installPath") < copy
    clear = worker.index("Clear-SavannazPythonBytecode -Root $installPath")
    assert copy < clear < worker.index("scripts\\configure-database.ps1")

    restore = rollback.index("Copy-Item -Destination $input.installPath")
    assert rollback.index("Stop-SavannazLocalPostgres") < restore
    assert rollback.index("Reset-SavannazInstalledRuntime") < restore
    assert restore < rollback.index("Clear-SavannazPythonBytecode")


def _run_lion_common(script: str, *, env: dict | None = None) -> subprocess.CompletedProcess:
    root = Path(__file__).resolve().parents[2]
    common = root / "packaging/windows/lion/scripts/Common.ps1"
    powershell = shutil.which("powershell.exe") or shutil.which("powershell")
    assert powershell is not None
    common_literal = str(common).replace("'", "''")
    return subprocess.run(
        [powershell, "-NoProfile", "-NonInteractive", "-Command", f". '{common_literal}'\n{script}"],
        capture_output=True,
        text=True,
        check=False,
        env=env,
    )


@pytest.mark.skipif(sys.platform != "win32", reason="Lion vector database scripts are Windows-specific")
def test_lion_vector_database_url_is_set_only_for_the_managed_local_postgres():
    result = _run_lion_common(
        """
$local = [pscustomobject]@{
    databaseMode = 'local'; databaseUser = 'savannaz'; databasePassword = 'p@ss w/rd'
    databasePort = 55999; databaseSslMode = 'disable'; databaseName = 'savannaz'
}
$env:SAVANNAZ_VECTOR_DATABASE_URL = 'valor-antigo'
Set-SavannazVectorDatabase -Settings $local
$expected = 'postgresql+psycopg2://savannaz:p%40ss%20w%2Frd@127.0.0.1:55999/savannaz_vetores?sslmode=disable'
if ($env:SAVANNAZ_VECTOR_DATABASE_URL -ne $expected) { Write-Output $env:SAVANNAZ_VECTOR_DATABASE_URL; exit 81 }
if ((Get-SavannazVectorDatabaseName) -ne 'savannaz_vetores') { exit 82 }
$external = [pscustomobject]@{
    databaseMode = 'external'; databaseUser = 'u'; databasePassword = 'x'; databaseHost = 'db.example'
    databasePort = 5432; databaseSslMode = 'require'; databaseName = 'savannaz'
}
Set-SavannazVectorDatabase -Settings $external
if (Test-Path Env:SAVANNAZ_VECTOR_DATABASE_URL) { exit 83 }
"""
    )
    assert result.returncode == 0, result.stderr or result.stdout


def _fake_postgres_tools(directory: Path, *, exists: bool, psql_fails_on_extension: bool = False) -> tuple[Path, Path, Path]:
    log = directory / "calls.log"
    psql = directory / "psql.cmd"
    createdb = directory / "createdb.cmd"
    extension_exit = "1" if psql_fails_on_extension else "0"
    psql.write_text(
        "@echo off\r\n"
        f'echo psql %*>>"{log}"\r\n'
        'echo %* | findstr /C:"pg_database" >nul\r\n'
        "if not errorlevel 1 (\r\n"
        + ("  echo 1\r\n" if exists else "")
        + "  exit /b 0\r\n"
        ")\r\n"
        f"exit /b {extension_exit}\r\n",
        encoding="ascii",
    )
    createdb.write_text(f'@echo off\r\necho createdb %*>>"{log}"\r\nexit /b 0\r\n', encoding="ascii")
    return psql, createdb, log


def _initialize_vector_script(psql: Path, createdb: Path, database_name: str = "savannaz") -> str:
    return f"""
$settings = [pscustomobject]@{{
    databaseMode = 'local'; databaseUser = 'savannaz'; databasePassword = 'nao-usado-aqui'
    databasePort = 55999; databaseSslMode = 'disable'; databaseName = '{database_name}'
}}
Initialize-SavannazVectorDatabase -Psql '{psql}' -Createdb '{createdb}' -Settings $settings
"""


@pytest.mark.skipif(sys.platform != "win32", reason="Lion vector database scripts are Windows-specific")
def test_lion_vector_database_is_created_with_the_vector_extension_when_missing(tmp_path: Path):
    psql, createdb, log = _fake_postgres_tools(tmp_path, exists=False)

    result = _run_lion_common(_initialize_vector_script(psql, createdb))

    assert result.returncode == 0, result.stderr or result.stdout
    calls = log.read_text(encoding="ascii", errors="replace").splitlines()
    assert any(line.startswith("createdb ") and line.rstrip().endswith("savannaz_vetores") for line in calls)
    assert "--no-password" in next(line for line in calls if line.startswith("createdb "))
    extension_call = next(line for line in calls if "CREATE EXTENSION" in line)
    assert "--dbname savannaz_vetores" in extension_call
    assert "ALTER EXTENSION vector UPDATE" in extension_call
    assert "ON_ERROR_STOP=1" in extension_call
    assert "nao-usado-aqui" not in log.read_text(encoding="ascii", errors="replace")


@pytest.mark.skipif(sys.platform != "win32", reason="Lion vector database scripts are Windows-specific")
def test_lion_vector_database_is_kept_and_only_updated_when_it_exists(tmp_path: Path):
    psql, createdb, log = _fake_postgres_tools(tmp_path, exists=True)

    result = _run_lion_common(_initialize_vector_script(psql, createdb))

    assert result.returncode == 0, result.stderr or result.stdout
    calls = log.read_text(encoding="ascii", errors="replace").splitlines()
    assert not any(line.startswith("createdb ") for line in calls)
    assert any("CREATE EXTENSION IF NOT EXISTS vector" in line for line in calls)


@pytest.mark.skipif(sys.platform != "win32", reason="Lion vector database scripts are Windows-specific")
def test_lion_vector_database_failure_stops_the_installation(tmp_path: Path):
    psql, createdb, _ = _fake_postgres_tools(tmp_path, exists=True, psql_fails_on_extension=True)

    result = _run_lion_common(_initialize_vector_script(psql, createdb))

    assert result.returncode != 0
    assert "pgvector" in (result.stderr + result.stdout)


@pytest.mark.skipif(sys.platform != "win32", reason="Lion vector database scripts are Windows-specific")
def test_lion_vector_database_never_reuses_the_main_database(tmp_path: Path):
    psql, createdb, log = _fake_postgres_tools(tmp_path, exists=True)

    result = _run_lion_common(_initialize_vector_script(psql, createdb, database_name="savannaz_vetores"))

    assert result.returncode != 0
    assert not log.exists()


def test_lion_install_and_runtime_scripts_wire_the_vector_database():
    root = Path(__file__).resolve().parents[2]
    scripts = root / "packaging/windows/lion/scripts"
    install = (scripts / "install-services.ps1").read_text(encoding="utf-8-sig")
    run_lion = (scripts / "run-lion.ps1").read_text(encoding="utf-8-sig")
    uninstall = (scripts / "uninstall.ps1").read_text(encoding="utf-8-sig")

    init_call = "Initialize-SavannazVectorDatabase -Psql $psql -Createdb $createdb -Settings $settings"
    assert init_call in install
    local_block = install.split("if ($settings.databaseMode -eq 'local')", 1)[1].split("} else {", 1)[0]
    assert init_call in local_block
    assert local_block.index("$env:PGPASSWORD = ") < local_block.index(init_call) < local_block.index("Remove-Item Env:PGPASSWORD")
    assert "Set-SavannazVectorDatabase -Settings $settings" in run_lion
    assert "savannaz_vetores" not in uninstall
    assert "dropdb" not in uninstall.lower()


def test_lion_launcher_marks_the_logs_as_production():
    root = Path(__file__).resolve().parents[2]
    launcher = (root / "packaging/windows/lion/scripts/run-lion.ps1").read_text(encoding="utf-8-sig")
    assert launcher.index("$env:APP_ENVIRONMENT = 'production'") < launcher.index("-m uvicorn main:app")


@pytest.mark.skipif(sys.platform != "win32", reason="Lion installer scripts are Windows-specific")
def test_lion_update_removes_only_the_unused_source_folders(tmp_path: Path):
    install = tmp_path / "install"
    sources = install / "app" / "storage" / "baboon_sources"
    for name in ("extracted", "work", "packages"):
        (sources / name / "abc").mkdir(parents=True)
        (sources / name / "abc" / "fonte.py").write_text("x = 1\n", encoding="utf-8")
    other = install / "app" / "storage" / "work"
    other.mkdir(parents=True)
    (other / "dado.txt").write_text("dado", encoding="utf-8")
    literal = str(install).replace("'", "''")

    for expected in ("2", "0"):
        result = _run_lion_common(f"Remove-SavannazUnusedSourceFolders -Root '{literal}'")
        assert result.returncode == 0, result.stdout + result.stderr
        assert result.stdout.strip() == expected

    assert sorted(item.name for item in sources.iterdir()) == ["packages"]
    assert (sources / "packages" / "abc" / "fonte.py").is_file()
    assert (other / "dado.txt").is_file()


@pytest.mark.skipif(sys.platform != "win32", reason="Lion installer scripts are Windows-specific")
def test_lion_update_never_follows_a_link_when_cleaning_sources(tmp_path: Path):
    outside = tmp_path / "fora"
    outside.mkdir()
    (outside / "dado.txt").write_text("dado", encoding="utf-8")
    sources = tmp_path / "install" / "app" / "storage" / "baboon_sources"
    sources.mkdir(parents=True)
    made = subprocess.run(
        ["cmd", "/c", "mklink", "/J", str(sources / "work"), str(outside)], capture_output=True, check=False
    )
    assert made.returncode == 0
    literal = str(tmp_path / "install").replace("'", "''")

    result = _run_lion_common(f"Remove-SavannazUnusedSourceFolders -Root '{literal}'")

    assert result.returncode == 0, result.stdout + result.stderr
    assert result.stdout.strip() == "0"
    assert (outside / "dado.txt").is_file()


@pytest.mark.skipif(sys.platform != "win32", reason="Lion installer scripts are Windows-specific")
def test_lion_update_never_follows_a_link_inside_the_old_sources(tmp_path: Path):
    outside = tmp_path / "fora"
    (outside / "sub").mkdir(parents=True)
    (outside / "sub" / "dado.txt").write_text("dado", encoding="utf-8")
    inner = tmp_path / "install" / "app" / "storage" / "baboon_sources" / "extracted" / "abc"
    inner.mkdir(parents=True)
    made = subprocess.run(
        ["cmd", "/c", "mklink", "/J", str(inner / "atalho"), str(outside)], capture_output=True, check=False
    )
    assert made.returncode == 0
    literal = str(tmp_path / "install").replace("'", "''")

    result = _run_lion_common(f"Remove-SavannazUnusedSourceFolders -Root '{literal}'")

    assert result.returncode == 0, result.stdout + result.stderr
    assert (outside / "sub" / "dado.txt").is_file()


def test_lion_cleans_unused_sources_only_after_the_new_version_is_healthy():
    root = Path(__file__).resolve().parents[2]
    worker = (root / "installers/src/Savannaz.Lion.Setup/native-install-worker.ps1").read_text(encoding="utf-8")
    clean = worker.index("Remove-SavannazUnusedSourceFolders -Root $installPath")
    assert worker.index("scripts\\health.ps1") < clean < worker.index("code = 'lion_installed'")
    # Uma falha na limpeza não pode reprovar uma instalação que já está de pé.
    assert "try { Remove-SavannazUnusedSourceFolders -Root $installPath | Out-Null } catch { }" in worker
