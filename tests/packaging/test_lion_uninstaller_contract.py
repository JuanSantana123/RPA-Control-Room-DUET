from pathlib import Path
import re
import subprocess


ROOT = Path(__file__).resolve().parents[2]
PROJECT = ROOT / "installers" / "src" / "Savannaz.Lion.Uninstall"


def test_native_uninstaller_uses_custom_horizon_chrome_and_destructive_confirmation():
    xaml = (PROJECT / "UninstallWindow.xaml").read_text(encoding="utf-8")
    assert 'WindowStyle="None"' in xaml
    assert 'AllowsTransparency="True"' in xaml
    assert 'Background="Transparent"' in xaml
    assert "HORIZON CIRCUIT" in xaml
    assert "Remover aplicativo e manter dados" in xaml
    assert "Eliminar SAVANNAZ e todos os dados" in xaml
    assert "EXCLUIR SAVANNAZ" in xaml
    assert "MessageBox" not in xaml
    assert 'GroupName="RemovalMode"' in xaml
    assert 'Style="{StaticResource UninstallOption}"' in xaml
    assert 'Style="{StaticResource InstallerCheckBox}"' in xaml
    assert 'Style="{StaticResource InstallerTextBox}"' in xaml


def test_uninstall_worker_is_allowlisted_and_never_touches_external_postgresql():
    worker = (PROJECT / "native-uninstall-worker.ps1").read_text(encoding="utf-8")
    assert "Assert-OwnedInstallRoot" in worker
    assert "bundle-manifest.json" in worker
    assert "$env:WINDIR" in worker
    assert "$env:ProgramFiles" in worker
    assert "ReparsePoint" in worker
    assert "SavannazPostgreSQL" in worker
    assert "databaseHost" not in worker
    assert "psql" not in worker.lower()
    assert "'SavannazLion'" in worker
    assert "UTF8Encoding($false)" in worker
    assert "failedStep" in worker


def test_installer_registers_the_native_uninstaller_when_packaged():
    worker = (
        ROOT / "installers" / "src" / "Savannaz.Lion.Setup" / "native-install-worker.ps1"
    ).read_text(encoding="utf-8")
    common = (
        ROOT / "packaging" / "windows" / "lion" / "scripts" / "Common.ps1"
    ).read_text(encoding="utf-8")
    assert "SAVANNAZ-Lion-Uninstall.exe" in worker
    assert "Register-SavannazInstalledApplication" in worker
    assert "UninstallString" in common
    assert "NoModify" in common


def test_optional_windows_integration_failure_does_not_abort_uninstall(tmp_path: Path):
    worker = (PROJECT / "native-uninstall-worker.ps1").read_text(encoding="utf-8")
    match = re.search(
        r"function Invoke-OptionalNative[\s\S]+?(?=\nfunction |\n\$stage =)",
        worker,
    )
    assert match is not None, "o worker precisa isolar falhas de integrações opcionais"

    harness = tmp_path / "optional-native-contract.ps1"
    harness.write_text(
        "$ErrorActionPreference = 'Stop'\n"
        + match.group(0)
        + "\nInvoke-OptionalNative { & cmd.exe /d /c 'echo optional-missing 1>&2 & exit /b 2' }\n"
        + "Write-Output 'continued'\n",
        encoding="utf-8-sig",
    )
    result = subprocess.run(
        [
            "powershell.exe",
            "-NoProfile",
            "-NonInteractive",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(harness),
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )

    assert result.returncode == 0, result.stderr
    assert "continued" in result.stdout
