using System.IO;
using Savannaz.Installer.Core;
using Savannaz.Installer.UI;

namespace Savannaz.Installer.UI.Tests;

public sealed class InstallerViewModelTests
{
    [Fact]
    public void Next_IsBlockedByTheCurrentStepValidation()
    {
        var step = new InstallerStepViewModel("connection", "Conexão", "", () => ValidationResult.Failure("Porta ocupada"));
        var viewModel = new InstallerViewModel(new[] { step, ValidStep("review") }, reducedMotion: true);

        viewModel.Next();

        Assert.Equal(0, viewModel.CurrentStepIndex);
        Assert.Equal("Porta ocupada", viewModel.ValidationMessage);
    }

    [Fact]
    public void Navigation_PreservesChoicesAndSupportsBack()
    {
        var viewModel = new InstallerViewModel(new[] { ValidStep("mode"), ValidStep("review") }, reducedMotion: false);
        viewModel.SetOption("httpPort", "8443");

        viewModel.Next();
        viewModel.Back();

        Assert.Equal(0, viewModel.CurrentStepIndex);
        Assert.Equal("8443", viewModel.Options["httpPort"]);
        Assert.True(viewModel.UseMotion);
    }

    [Fact]
    public void BuildPlan_SeparatesSecretsAndClearsTheEditableBuffer()
    {
        var viewModel = new InstallerViewModel(new[] { ValidStep("review") }, reducedMotion: true);
        viewModel.SetOption("databaseHost", "db.internal");
        viewModel.SetSecret("databasePassword", "very-secret");

        var plan = viewModel.BuildPlan(InstallerProduct.Lion, InstallMode.Custom);

        Assert.Equal("db.internal", plan.Options["databaseHost"]);
        Assert.Equal("very-secret", plan.Secrets["databasePassword"]);
        Assert.Empty(viewModel.SecretKeys);
        Assert.False(viewModel.UseMotion);
    }

    [Fact]
    public void ShellXaml_KeepsActionsReachableAndUsesOnlyCustomChrome()
    {
        var xaml = File.ReadAllText(SourceFile("InstallerShell.xaml"));

        Assert.Contains("WindowStyle=\"None\"", xaml);
        Assert.Contains("<ScrollViewer", xaml);
        Assert.Contains("Grid.Row=\"2\"", xaml);
        Assert.Contains("AutomationProperties.Name=\"Avançar\"", xaml);
        Assert.Contains("InstallerPrimaryButton", xaml);
        Assert.Contains("MinWidth=\"760\"", xaml);
        Assert.Contains("MinHeight=\"540\"", xaml);
    }

    [Fact]
    public void Theme_HasFocusHighContrastAndReducedMotionContracts()
    {
        var xaml = File.ReadAllText(SourceFile("Themes/InstallerTheme.xaml"));

        Assert.Contains("InstallerFocusBrush", xaml);
        Assert.Contains("SystemColors.HighlightColorKey", xaml);
        Assert.Contains("InstallerPrimaryButton", xaml);
        Assert.DoesNotContain("Purple", xaml, StringComparison.OrdinalIgnoreCase);
        Assert.DoesNotContain("Violet", xaml, StringComparison.OrdinalIgnoreCase);
    }

    private static InstallerStepViewModel ValidStep(string id) =>
        new(id, id, string.Empty, () => ValidationResult.Success);

    private static string SourceFile(string relative)
    {
        var directory = new DirectoryInfo(AppContext.BaseDirectory);
        while (directory is not null && directory.Name != "installers") directory = directory.Parent;
        Assert.NotNull(directory);
        return Path.Combine(directory.FullName, "src", "Savannaz.Installer.UI", relative.Replace('/', Path.DirectorySeparatorChar));
    }
}
