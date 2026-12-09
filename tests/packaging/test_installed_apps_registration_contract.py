from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
INSTALLERS = ROOT / "installers" / "src"


def _read(relative: str) -> str:
    return (INSTALLERS / relative).read_text(encoding="utf-8-sig")


def _assert_setup_embeds_uninstaller(product: str) -> None:
    project = _read(f"Savannaz.{product}.Setup/Savannaz.{product}.Setup.csproj")
    payload = _read(f"Savannaz.{product}.Setup/EmbeddedPayload.cs")
    app = _read(f"Savannaz.{product}.Setup/App.xaml.cs")

    assert f"Savannaz.{product}.Uninstall.csproj" in project
    assert "BeforeTargets=\"PrepareResources\"" in project
    assert "Version=$(Version)" in project
    assert f"Savannaz.{product}.Uninstall.exe" in project
    assert "ExtractUninstaller" in payload
    assert "ExtractUninstaller" in app


def _assert_uninstaller_supports_custom_install_roots(product: str) -> None:
    app = _read(f"Savannaz.{product}.Uninstall/App.xaml.cs")
    xaml = _read(f"Savannaz.{product}.Uninstall/UninstallWindow.xaml")
    window = _read(f"Savannaz.{product}.Uninstall/UninstallWindow.xaml.cs")
    worker = _read(f"Savannaz.{product}.Uninstall/native-uninstall-worker.ps1")

    assert "StartsWith(programFiles" not in app
    assert "Remove-OwnedTreeWithRetry" in worker
    assert "Get-CimInstance Win32_Process" in worker
    assert "new UTF8Encoding(true)" in window
    assert "ReadAllBytesAsync" in window
    assert f"'Savannaz{product}'" in worker
    assert xaml.count('GroupName="RemovalMode"') == 2
    assert xaml.count('Style="{StaticResource UninstallOption}"') == 2
    assert 'AllowsTransparency="True"' in xaml


def _assert_worker_requires_and_registers_uninstaller(product: str) -> None:
    worker = _read(f"Savannaz.{product}.Setup/native-install-worker.ps1")
    registration = worker
    if product == "Lion":
        registration += _read("../../packaging/windows/lion/scripts/Common.ps1")
        assert "Register-SavannazInstalledApplication" in worker
    executable = f"SAVANNAZ-{product}-Uninstall.exe"
    key = f"SAVANNAZ {product}"

    assert executable in worker
    assert "Desinstalador nativo ausente" in worker
    assert f"Uninstall\\{key}" in worker
    for value in (
        "DisplayName",
        "DisplayVersion",
        "Publisher",
        "InstallLocation",
        "DisplayIcon",
        "UninstallString",
        "EstimatedSize",
        "NoModify",
        "NoRepair",
    ):
        assert value in registration
    if product == "Lion":
        assert worker.index("Register-SavannazInstalledApplication") < worker.index("lion_installed")
    else:
        assert worker.index("UninstallString") < worker.index(f"{product.lower()}_installed")


def test_lion_is_a_complete_windows_installed_application() -> None:
    _assert_setup_embeds_uninstaller("Lion")
    _assert_worker_requires_and_registers_uninstaller("Lion")
    _assert_uninstaller_supports_custom_install_roots("Lion")


def test_cheetah_is_a_complete_windows_installed_application() -> None:
    _assert_setup_embeds_uninstaller("Cheetah")
    _assert_worker_requires_and_registers_uninstaller("Cheetah")
    _assert_uninstaller_supports_custom_install_roots("Cheetah")
    assert (INSTALLERS / "Savannaz.Cheetah.Uninstall" / "Savannaz.Cheetah.Uninstall.csproj").is_file()
    setup_worker = _read("Savannaz.Cheetah.Setup/native-install-worker.ps1")
    uninstall_worker = _read("Savannaz.Cheetah.Uninstall/native-uninstall-worker.ps1")
    assert "New-NetFirewallRule" in setup_worker
    assert "SAVANNAZ Cheetah Runner" in uninstall_worker
