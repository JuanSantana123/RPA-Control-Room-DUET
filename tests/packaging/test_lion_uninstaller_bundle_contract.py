from pathlib import Path


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
SETUP_PROJECT = (
    REPOSITORY_ROOT
    / "installers"
    / "src"
    / "Savannaz.Lion.Setup"
    / "Savannaz.Lion.Setup.csproj"
)


def test_lion_setup_publish_bundles_the_native_uninstaller() -> None:
    project = SETUP_PROJECT.read_text(encoding="utf-8")

    assert "PublishBundledLionUninstaller" in project
    assert "Savannaz.Lion.Uninstall.csproj" in project
    assert "SAVANNAZ-Lion-Uninstall.exe" in project
    assert "IncludeAllContentForSelfExtract" in project
    assert "BeforeTargets=\"PrepareResources\"" in project
    assert "LogicalName=\"Savannaz.Lion.Setup.Savannaz.Lion.Uninstall.exe\"" in project
    assert "AfterTargets=\"Publish\"" in project
