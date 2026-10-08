using System.IO;
using System.Threading;
using System.Windows;
using System.Windows.Media;
using System.Windows.Media.Imaging;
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
        Assert.Contains("ResizeMode=\"NoResize\"", xaml);
        Assert.Contains("<ScrollViewer", xaml);
        Assert.Contains("Grid.Row=\"2\"", xaml);
        Assert.Contains("AutomationProperties.Name=\"{Binding NextLabel}\"", xaml);
        Assert.Contains("InstallerPrimaryButton", xaml);
        Assert.Contains("MinWidth=\"760\"", xaml);
        Assert.Contains("MinHeight=\"540\"", xaml);
    }

    [Fact]
    public void Dialog_UsesBrandedChromeInsteadOfWindowsMessageBoxes()
    {
        var xaml = File.ReadAllText(SourceFile("InstallerDialog.xaml"));

        Assert.Contains("WindowStyle=\"None\"", xaml);
        Assert.Contains("ResizeMode=\"NoResize\"", xaml);
        Assert.Contains("InstallerPrimaryButton", xaml);
        Assert.Contains("HORIZON CIRCUIT", xaml);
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

    [Fact]
    public void Shell_RendersAVisualSmokeEvidence()
    {
        Exception? failure = null;
        var thread = new Thread(() =>
        {
            try
            {
                _ = Application.Current ?? new Application();
                var step = ValidStep("connection");
                step.Fields.Add(new InstallerFieldViewModel
                {
                    Key = "url", Label = "URL do Control Room", Value = "https://lion.example",
                    Description = "Conexão protegida e validada.", IsRequired = true,
                });
                var viewModel = new InstallerViewModel(
                    new[] { step, ValidStep("runtime"), ValidStep("review") },
                    reducedMotion: true,
                    productName: "SAVANNAZ Lion",
                    productSubtitle: "Control Room on-premises · seguro e sob seu controle");
                var shell = new InstallerShell(viewModel)
                {
                    Width = 980, Height = 680, WindowStartupLocation = WindowStartupLocation.Manual,
                    Left = -10000, Top = -10000, ShowInTaskbar = false,
                };
                shell.Show();
                shell.UpdateLayout();
                var bitmap = new RenderTargetBitmap(980, 680, 96, 96, PixelFormats.Pbgra32);
                bitmap.Render(shell);
                var encoder = new PngBitmapEncoder();
                encoder.Frames.Add(BitmapFrame.Create(bitmap));
                var installers = FindInstallersDirectory();
                var output = Path.Combine(installers.Parent!.FullName, ".artifacts", "native-ui", "installer-shell.png");
                Directory.CreateDirectory(Path.GetDirectoryName(output)!);
                using var stream = File.Create(output);
                encoder.Save(stream);
                shell.Close();
            }
            catch (Exception error) { failure = error; }
        });
        thread.SetApartmentState(ApartmentState.STA);
        thread.Start();
        Assert.True(thread.Join(TimeSpan.FromSeconds(15)), "A renderização WPF excedeu o tempo limite.");
        Assert.Null(failure);
        var artifact = Path.Combine(FindInstallersDirectory().Parent!.FullName, ".artifacts", "native-ui", "installer-shell.png");
        Assert.True(new FileInfo(artifact).Length > 20_000);
    }

    private static InstallerStepViewModel ValidStep(string id) =>
        new(id, id, string.Empty, () => ValidationResult.Success);

    private static string SourceFile(string relative)
    {
        var directory = FindInstallersDirectory();
        return Path.Combine(directory.FullName, "src", "Savannaz.Installer.UI", relative.Replace('/', Path.DirectorySeparatorChar));
    }

    private static DirectoryInfo FindInstallersDirectory()
    {
        var directory = new DirectoryInfo(AppContext.BaseDirectory);
        while (directory is not null && directory.Name != "installers") directory = directory.Parent;
        return directory ?? throw new DirectoryNotFoundException("Diretório installers não encontrado.");
    }
}
