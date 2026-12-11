from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def test_lion_worker_provisions_secure_first_access_without_command_line_secrets():
    worker = (ROOT / "installers" / "src" / "Savannaz.Lion.Setup" / "native-install-worker.ps1").read_text(encoding="utf-8")
    factory = (ROOT / "installers" / "src" / "Savannaz.Lion.Setup" / "LionPlanFactory.cs").read_text(encoding="utf-8")

    assert "SAVANNAZ_IDENTITY_KEY" in worker
    assert "--must-change-password" in worker
    assert "$adminPassword | & $python" in worker
    assert "adminPasswordGenerated" in factory
    assert "adminPasswordConfirmation" in factory
    assert "identityKey" in factory
    assert "--password " not in worker


def test_completion_surface_requires_generated_credential_acknowledgement():
    xaml = (ROOT / "installers" / "src" / "Savannaz.Installer.UI" / "InstallerShell.xaml").read_text(encoding="utf-8")
    view_model = (ROOT / "installers" / "src" / "Savannaz.Installer.UI" / "InstallerViewModel.cs").read_text(encoding="utf-8")

    assert "Copiar senha inicial" in xaml
    assert "Confirmo que salvei esta senha" in xaml
    assert "InitialPasswordGenerated" in view_model
    assert "CredentialsAcknowledged" in view_model
    assert "DisplayedInitialPassword" in view_model


def test_lion_worker_persists_a_reachable_control_room_identity_before_starting_services():
    worker = (ROOT / "installers" / "src" / "Savannaz.Lion.Setup" / "native-install-worker.ps1").read_text(encoding="utf-8")

    hostname_update = worker.index("[Net.Dns]::GetHostName()")
    public_url_update = worker.index("control_room_url")
    service_install = worker.index("scripts\\install-services.ps1")

    assert hostname_update < service_install
    assert public_url_update < service_install
    assert "https://${controlRoomHost}:$([int]$options.httpPort)" in worker
    # O certificado HTTPS precisa existir antes de o serviço subir.
    assert worker.index("Install-SavannazLionTls") < service_install


def test_lion_launcher_serves_https_and_trusts_only_its_own_origins():
    launcher = (ROOT / "packaging" / "windows" / "lion" / "scripts" / "run-lion.ps1").read_text(encoding="utf-8")

    assert "--ssl-certfile $tlsCertificate --ssl-keyfile $tlsPrivateKey" in launcher
    assert "--port ([string]$settings.httpPort)" in launcher
    # As origens confiáveis usam a mesma porta servida pelo uvicorn.
    assert "$lionPort = [int]$settings.httpPort" in launcher
    assert "CONTROL_ROOM_COOKIE_SECURE = 'true'" in launcher
    # Uma configuração explícita do operador nunca é sobrescrita.
    assert "if ([string]::IsNullOrWhiteSpace($env:CONTROL_ROOM_ALLOWED_ORIGINS))" in launcher
    assert "http://" not in launcher
