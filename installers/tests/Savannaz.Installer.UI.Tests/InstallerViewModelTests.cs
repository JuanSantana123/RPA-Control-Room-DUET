using System.IO;
using System.Reflection;
using System.Text.RegularExpressions;
using System.Threading;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using System.Windows.Media.Imaging;
using Savannaz.Installer.Core;
using Savannaz.Installer.UI;
using ValidationResult = Savannaz.Installer.Core.ValidationResult;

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
    public void ConditionalNavigation_UsesSelectedModeAndPreservesCustomValues()
    {
        var mode = ValidStep("mode");
        var express = new InstallerStepViewModel("automatic", "Automatic", "", () => ValidationResult.Success, scope: InstallerStepScope.Express);
        express.Fields.Add(new InstallerFieldViewModel
        {
            Key = "effectivePort", Label = "Porta efetiva", Value = "9001", Presentation = InstallerFieldPresentation.ReadOnly,
        });
        var custom = new InstallerStepViewModel("destination", "Destination", "", () => ValidationResult.Success, scope: InstallerStepScope.Custom);
        custom.Fields.Add(new InstallerFieldViewModel
        {
            Key = "installPath", Label = "Pasta", Value = @"C:\SAVANNAZ personalizado", Presentation = InstallerFieldPresentation.Path,
        });
        var viewModel = new InstallerViewModel(new[] { mode, express, custom, ValidStep("review") }, reducedMotion: true);

        viewModel.SelectMode(InstallMode.Express);
        Assert.Equal(new[] { "mode", "automatic", "review" }, viewModel.VisibleSteps.Select(step => step.Id));
        Assert.Equal(InstallerRunState.Configuring, viewModel.RunState);

        viewModel.SelectMode(InstallMode.Custom);
        viewModel.Next();
        viewModel.Back();

        Assert.Equal(new[] { "mode", "destination", "review" }, viewModel.VisibleSteps.Select(step => step.Id));
        Assert.Equal(@"C:\SAVANNAZ personalizado", custom.Fields.Single().Value);
    }

    [Fact]
    public void UnscopedSteps_RemainVisibleForCheetah()
    {
        var viewModel = new InstallerViewModel(new[] { ValidStep("connection"), ValidStep("runtime"), ValidStep("review") }, reducedMotion: true);

        Assert.Equal(3, viewModel.VisibleSteps.Count);
    }

    [Fact]
    public void ReviewStep_IsTheInstallBoundaryInsteadOfTheLastVisibleStep()
    {
        var viewModel = new InstallerViewModel(
            new[] { ValidStep("mode"), ValidStep("review"), ValidStep("progress"), ValidStep("completion") },
            reducedMotion: true);
        viewModel.Next();

        Assert.True(viewModel.IsReadyToInstall);
        Assert.False(viewModel.IsLastStep);
        Assert.Equal("Instalar", viewModel.NextLabel);
    }

    [Fact]
    public void InstallationLifecycle_MovesBetweenDedicatedStepsAndPublishesEffectiveTargets()
    {
        var viewModel = new InstallerViewModel(
            new[] { ValidStep("review"), ValidStep("progress"), ValidStep("completion") },
            reducedMotion: true);

        viewModel.BeginInstallation("Preparando…");

        Assert.Equal("progress", viewModel.CurrentStep.Id);
        Assert.Equal(InstallerRunState.Installing, viewModel.RunState);
        Assert.True(viewModel.IsBusy);

        viewModel.ApplyInstallationOutcome(
            InstallerRunState.Complete,
            @"C:\Program Files\Savannaz\Lion",
            "http://localhost:9001",
            @"C:\Program Files\Savannaz\Lion\SAVANNAZ-Lion-Installation-Summary.pdf",
            "LION-REFERENCE",
            "Concluído.");

        Assert.Equal("completion", viewModel.CurrentStep.Id);
        Assert.False(viewModel.IsBusy);
        Assert.True(viewModel.CanFinish);
        Assert.Equal("http://localhost:9001", viewModel.ApplicationUrl);
        Assert.EndsWith("SAVANNAZ-Lion-Installation-Summary.pdf", viewModel.SummaryPath, StringComparison.Ordinal);
        Assert.Equal("LION-REFERENCE", viewModel.InstallationReference);
    }

    [Fact]
    public void ReportPending_ShowsCompletionButKeepsFinishDisabled()
    {
        var viewModel = new InstallerViewModel(
            new[] { ValidStep("review"), ValidStep("progress"), ValidStep("completion") },
            reducedMotion: true);

        viewModel.ApplyInstallationOutcome(
            InstallerRunState.ReportPending,
            @"C:\Savannaz\Lion",
            "http://localhost:9000",
            string.Empty,
            "LION-REFERENCE",
            "Resumo pendente.");

        Assert.Equal("completion", viewModel.CurrentStep.Id);
        Assert.False(viewModel.CanFinish);
        Assert.Equal("Resumo pendente.", viewModel.ProgressMessage);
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
        Assert.Contains("MinWidth=\"820\"", xaml);
        Assert.Contains("MinHeight=\"580\"", xaml);
    }

    [Fact]
    public void Shell_UsesConditionalStepsReadOnlyCardsAndAccessibleCompletionActions()
    {
        var xaml = File.ReadAllText(SourceFile("InstallerShell.xaml"));
        var codeBehind = File.ReadAllText(SourceFile("InstallerShell.xaml.cs"));

        Assert.Contains("ItemsSource=\"{Binding VisibleSteps}\"", xaml);
        Assert.Contains("x:Name=\"ReadOnlyValue\"", xaml);
        Assert.Contains("Value=\"ReadOnly\"", xaml);
        Assert.Contains("x:Name=\"PathValue\"", xaml);
        Assert.Contains("AutomationProperties.Name=\"Escolher pasta de instalação\"", xaml);
        Assert.Contains("AutomationProperties.Name=\"Abrir SAVANNAZ Lion\"", xaml);
        Assert.Contains("AutomationProperties.Name=\"Abrir pasta instalada\"", xaml);
        Assert.Contains("AutomationProperties.Name=\"Abrir resumo da instalação\"", xaml);
        Assert.Contains("AutomationProperties.Name=\"Tentar gerar o resumo novamente\"", xaml);
        Assert.Contains("x:Name=\"FinishButton\"", xaml);
        Assert.Contains("OpenFolderDialog", codeBehind);
        Assert.Contains("ViewModel.IsReadyToInstall", codeBehind);
        Assert.Contains("ViewModel.CanFinish", codeBehind);
        Assert.Contains("Visibility=\"{Binding CanNavigate, Converter={StaticResource BooleanVisibility}}\"", xaml);
        Assert.Contains("ProcessStartInfo", codeBehind);
        Assert.Contains("UseShellExecute = true", codeBehind);
        Assert.Contains("Uri.TryCreate", codeBehind);
        Assert.Contains("Path.GetFullPath", codeBehind);
        Assert.Contains("ViewModel.RunState == InstallerRunState.ReportPending", codeBehind);
    }

    [Fact]
    public void BuildPlan_CanPreviewWithoutDestroyingSecretFields()
    {
        var secret = new InstallerFieldViewModel
        {
            Key = "adminPassword",
            Label = "Senha",
            Value = "temporary-secret",
            IsSecret = true,
            Presentation = InstallerFieldPresentation.Secret,
        };
        var step = ValidStep("identity");
        step.Fields.Add(secret);
        var viewModel = new InstallerViewModel(new[] { step }, reducedMotion: true);

        var preview = viewModel.BuildPlan(InstallerProduct.Lion, InstallMode.Custom, clearSecrets: false);

        Assert.Equal("temporary-secret", preview.Secrets["adminPassword"]);
        Assert.Equal("temporary-secret", secret.Value);
        Assert.Contains("adminPassword", viewModel.SecretKeys);
    }

    [Fact]
    public void CompletionSurface_DisablesFinishWhileReportIsPending()
    {
        Exception? failure = null;
        var thread = new Thread(() =>
        {
            try
            {
                _ = Application.Current ?? new Application();
                var viewModel = new InstallerViewModel(new[] { ValidStep("completion") }, reducedMotion: true)
                {
                    RunState = InstallerRunState.ReportPending,
                };
                var shell = new InstallerShell(viewModel)
                {
                    WindowStartupLocation = WindowStartupLocation.Manual,
                    Left = -10000,
                    Top = -10000,
                    ShowInTaskbar = false,
                };
                shell.Show();
                shell.Dispatcher.Invoke(() => { }, System.Windows.Threading.DispatcherPriority.DataBind);
                shell.UpdateLayout();

                var finish = Assert.IsType<Button>(shell.FindName("FinishButton"));
                var openSummary = Assert.IsType<Button>(shell.FindName("OpenSummaryButton"));
                var retrySummary = Assert.IsType<Button>(shell.FindName("RetrySummaryButton"));
                Assert.Same(viewModel, finish.DataContext);
                Assert.False(viewModel.CanFinish);
                Assert.NotNull(finish.GetBindingExpression(UIElement.IsEnabledProperty));
                Assert.False(finish.IsEnabled);
                Assert.Equal(Visibility.Collapsed, openSummary.Visibility);
                Assert.Equal(Visibility.Visible, retrySummary.Visibility);
                shell.Close();
            }
            catch (Exception error) { failure = error; }
        });
        thread.SetApartmentState(ApartmentState.STA);
        thread.Start();
        Assert.True(thread.Join(TimeSpan.FromSeconds(10)));
        Assert.Null(failure);
    }

    [Fact]
    public void Dialog_UsesBrandedChromeInsteadOfWindowsMessageBoxes()
    {
        var xaml = File.ReadAllText(SourceFile("InstallerDialog.xaml"));

        Assert.Contains("WindowStyle=\"None\"", xaml);
        Assert.Contains("ResizeMode=\"NoResize\"", xaml);
        Assert.Contains("InstallerPrimaryButton", xaml);
        Assert.Contains("HORIZON CIRCUIT", xaml);
        Assert.Contains("<local:SavannazBrandMark", xaml);
        Assert.Contains("InstallerChromeButton", xaml);
    }

    [Fact]
    public void ErrorDialogCopiesTheSafeDiagnosticDetails()
    {
        Exception? failure = null;
        var thread = new Thread(() =>
        {
            try
            {
                _ = Application.Current ?? new Application();
                const string details = "Falha sintética segura · referência LION-TEST";
                var dialog = CreateDialog("Instalação não concluída", details, InstallerDialogTone.Error);
                var copyButton = Assert.IsType<Button>(dialog.FindName("CopyDetailsButton"));

                Assert.Equal(Visibility.Visible, copyButton.Visibility);
                copyButton.RaiseEvent(new RoutedEventArgs(Button.ClickEvent));
                Assert.Equal(details, Clipboard.GetText());
                Assert.Equal("Copiado", copyButton.Content);
            }
            catch (Exception error) { failure = error; }
        });
        thread.SetApartmentState(ApartmentState.STA);
        thread.Start();
        Assert.True(thread.Join(TimeSpan.FromSeconds(10)), "A validação da cópia excedeu o tempo limite.");
        Assert.Null(failure);
    }

    [Fact]
    public void ErrorDialog_RendersVisualSmokeEvidence()
    {
        Exception? failure = null;
        var thread = new Thread(() =>
        {
            try
            {
                _ = Application.Current ?? new Application();
                var dialog = CreateDialog(
                    "Instalação não concluída",
                    "O PostgreSQL local não pôde ser inicializado. Copie os detalhes para o suporte e tente novamente.",
                    InstallerDialogTone.Error);
                dialog.WindowStartupLocation = WindowStartupLocation.Manual;
                dialog.Left = -10000;
                dialog.Top = -10000;
                dialog.Show();
                dialog.UpdateLayout();
                var surface = Assert.IsAssignableFrom<FrameworkElement>(dialog.Content);
                surface.Measure(new Size(dialog.Width, dialog.Height));
                surface.Arrange(new Rect(0, 0, dialog.Width, dialog.Height));
                surface.UpdateLayout();
                var bitmap = new RenderTargetBitmap(
                    Math.Max(1, (int)Math.Ceiling(surface.ActualWidth)),
                    Math.Max(1, (int)Math.Ceiling(surface.ActualHeight)),
                    96,
                    96,
                    PixelFormats.Pbgra32);
                bitmap.Render(surface);
                var encoder = new PngBitmapEncoder();
                encoder.Frames.Add(BitmapFrame.Create(bitmap));
                var installers = FindInstallersDirectory();
                var output = Path.Combine(installers.Parent!.FullName, ".artifacts", "native-ui", "installer-error-dialog.png");
                Directory.CreateDirectory(Path.GetDirectoryName(output)!);
                using var stream = File.Create(output);
                encoder.Save(stream);
                dialog.Close();
            }
            catch (Exception error) { failure = error; }
        });
        thread.SetApartmentState(ApartmentState.STA);
        thread.Start();
        Assert.True(thread.Join(TimeSpan.FromSeconds(10)), "A renderização do diálogo excedeu o tempo limite.");
        Assert.Null(failure);
        var artifact = Path.Combine(FindInstallersDirectory().Parent!.FullName, ".artifacts", "native-ui", "installer-error-dialog.png");
        Assert.True(new FileInfo(artifact).Length > 10_000);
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
    public void PrimaryButtonPointerStatesKeepTextReadable()
    {
        Exception? failure = null;
        var thread = new Thread(() =>
        {
            try
            {
                _ = Application.Current ?? new Application();
                var resources = new ResourceDictionary
                {
                    Source = new Uri(
                        "/Savannaz.Installer.UI;component/Themes/InstallerTheme.xaml",
                        UriKind.Relative),
                };
                var style = Assert.IsType<Style>(resources["InstallerPrimaryButton"]);
                var foreground = Assert.IsType<SolidColorBrush>(FindStyleValue(style, Control.ForegroundProperty));
                var template = Assert.IsType<ControlTemplate>(FindStyleValue(style, Control.TemplateProperty));

                var hover = FindTemplateBrush(template, UIElement.IsMouseOverProperty);
                var pressed = FindTemplateBrush(template, Button.IsPressedProperty);

                Assert.True(ContrastRatio(foreground.Color, hover.Color) >= 4.5,
                    "O texto do botão primário precisa manter contraste AA no hover.");
                Assert.True(ContrastRatio(foreground.Color, pressed.Color) >= 4.5,
                    "O texto do botão primário precisa manter contraste AA quando pressionado.");
            }
            catch (Exception error) { failure = error; }
        });
        thread.SetApartmentState(ApartmentState.STA);
        thread.Start();
        Assert.True(thread.Join(TimeSpan.FromSeconds(10)), "A validação do tema excedeu o tempo limite.");
        Assert.Null(failure);
    }

    [Fact]
    public void InstallerMarksUseTheOfficialSavannazGeometry()
    {
        var repository = FindInstallersDirectory().Parent!.FullName;
        var masterPaths = SvgPaths(Path.Combine(repository, "frontend", "public", "brand", "savannaz-mark.svg"));
        var lionPaths = SvgPaths(Path.Combine(repository, "frontend", "public", "brand", "lion.svg"));
        var cheetahPaths = SvgPaths(Path.Combine(repository, "frontend", "public", "brand", "cheetah.svg"));

        Assert.Equal(HorizonBrandGeometry.MasterPrimaryPath, masterPaths[0]);
        Assert.Equal(HorizonBrandGeometry.MasterSignalPath, masterPaths[1]);
        Assert.Equal(HorizonBrandGeometry.MasterCorePath, masterPaths[2]);
        Assert.Equal(HorizonBrandGeometry.LionPrimaryPath, lionPaths[0]);
        Assert.Equal(HorizonBrandGeometry.LionSignalPath, lionPaths[1]);
        Assert.Equal(HorizonBrandGeometry.CheetahPrimaryPath, cheetahPaths[0]);
        Assert.Equal(HorizonBrandGeometry.CheetahSignalPath, cheetahPaths[1]);
    }

    [Fact]
    public void LionShellShowsBothOfficialMarksAndReadableFieldContent()
    {
        Exception? failure = null;
        var thread = new Thread(() =>
        {
            try
            {
                _ = Application.Current ?? new Application();
                var step = ValidStep("experience");
                var mode = new InstallerFieldViewModel
                {
                    Key = "mode",
                    Label = "Modelo de instalação",
                    Value = "Expressa",
                    Description = "Escolha rapidez ou controle detalhado.",
                    IsRequired = true,
                };
                mode.Choices.Add("Expressa");
                mode.Choices.Add("Personalizada");
                step.Fields.Add(mode);
                var shell = new InstallerShell(new InstallerViewModel(
                    new[] { step, ValidStep("review") },
                    reducedMotion: true,
                    productName: "SAVANNAZ Lion",
                    productSubtitle: "Control Room on-premises"))
                {
                    Width = 980,
                    Height = 680,
                    WindowStartupLocation = WindowStartupLocation.Manual,
                    Left = -10000,
                    Top = -10000,
                    ShowInTaskbar = false,
                };

                shell.Show();
                shell.UpdateLayout();

                Assert.Single(VisualChildren<SavannazBrandMark>(shell));
                var productMark = Assert.Single(VisualChildren<ProductBrandMark>(shell));
                Assert.Equal("SAVANNAZ Lion", productMark.ProductName);

                var canvas = Assert.IsType<SolidColorBrush>(shell.FindResource("InstallerCanvas"));
                var label = Assert.Single(VisualChildren<TextBlock>(shell)
                    .Where(item => item.Text == "Modelo de instalação"));
                var labelBrush = Assert.IsType<SolidColorBrush>(label.Foreground);
                Assert.True(ContrastRatio(labelBrush.Color, canvas.Color) >= 4.5,
                    "Os rótulos do formulário precisam manter contraste AA no tema escuro.");

                var choices = VisualChildren<ListBoxItem>(shell).ToArray();
                Assert.Equal(2, choices.Length);
                Assert.All(choices, choice =>
                {
                    var foreground = Assert.IsType<SolidColorBrush>(choice.Foreground);
                    Assert.True(ContrastRatio(foreground.Color, canvas.Color) >= 4.5,
                        "As opções de instalação precisam permanecer legíveis.");
                });
                shell.Close();
            }
            catch (Exception error) { failure = error; }
        });
        thread.SetApartmentState(ApartmentState.STA);
        thread.Start();
        Assert.True(thread.Join(TimeSpan.FromSeconds(15)), "A renderização do Lion excedeu o tempo limite.");
        Assert.Null(failure);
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
                var step = new InstallerStepViewModel(
                    "mode",
                    "Como deseja instalar?",
                    "Escolha rapidez ou controle detalhado.",
                    () => ValidationResult.Success,
                    "1 · EXPERIÊNCIA");
                var mode = new InstallerFieldViewModel
                {
                    Key = "installMode",
                    Label = "Modo de instalação",
                    Value = "Expressa",
                    Description = "A instalação expressa usa padrões seguros. A personalizada libera portas, banco e diretórios.",
                    IsRequired = true,
                };
                mode.Choices.Add("Expressa");
                mode.Choices.Add("Personalizada");
                step.Fields.Add(mode);
                var viewModel = new InstallerViewModel(
                    new[]
                    {
                        step,
                        new InstallerStepViewModel("network", "Rede e acesso", "Defina as portas locais.", () => ValidationResult.Success),
                        new InstallerStepViewModel("database", "Dados e credenciais", "Configure o PostgreSQL.", () => ValidationResult.Success),
                        new InstallerStepViewModel("identity", "Administração inicial", "Crie o primeiro acesso.", () => ValidationResult.Success),
                        new InstallerStepViewModel("review", "Pronto para implantar", "Revise as escolhas.", () => ValidationResult.Success),
                    },
                    reducedMotion: true,
                    productName: "SAVANNAZ Lion",
                    productSubtitle: "Control Room on-premises · seguro, observável e sob seu controle");
                var shell = new InstallerShell(viewModel)
                {
                    Width = 1000, Height = 700, WindowStartupLocation = WindowStartupLocation.Manual,
                    Left = -10000, Top = -10000, ShowInTaskbar = false,
                };
                shell.Show();
                shell.UpdateLayout();
                var surface = Assert.IsAssignableFrom<FrameworkElement>(shell.Content);
                surface.Measure(new Size(shell.Width, shell.Height));
                surface.Arrange(new Rect(0, 0, shell.Width, shell.Height));
                surface.UpdateLayout();
                var bitmap = new RenderTargetBitmap(
                    Math.Max(1, (int)Math.Ceiling(surface.ActualWidth)),
                    Math.Max(1, (int)Math.Ceiling(surface.ActualHeight)),
                    96,
                    96,
                    PixelFormats.Pbgra32);
                bitmap.Render(surface);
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

    private static object? FindStyleValue(Style style, DependencyProperty property)
    {
        for (var current = style; current is not null; current = current.BasedOn)
        {
            var setter = current.Setters.OfType<Setter>().LastOrDefault(item => item.Property == property);
            if (setter is not null) return setter.Value;
        }
        return null;
    }

    private static SolidColorBrush FindTemplateBrush(ControlTemplate template, DependencyProperty property)
    {
        var trigger = template.Triggers
            .OfType<Trigger>()
            .FirstOrDefault(item => item.Property == property && Equals(item.Value, true));
        Assert.NotNull(trigger);
        var setter = trigger.Setters
            .OfType<Setter>()
            .FirstOrDefault(item => item.Property.Name == nameof(Border.Background));
        Assert.NotNull(setter);
        return Assert.IsType<SolidColorBrush>(setter.Value);
    }

    private static double ContrastRatio(Color first, Color second)
    {
        static double Luminance(Color color)
        {
            static double Channel(byte value)
            {
                var normalized = value / 255d;
                return normalized <= .04045
                    ? normalized / 12.92
                    : Math.Pow((normalized + .055) / 1.055, 2.4);
            }

            return .2126 * Channel(color.R) + .7152 * Channel(color.G) + .0722 * Channel(color.B);
        }

        var light = Math.Max(Luminance(first), Luminance(second));
        var dark = Math.Min(Luminance(first), Luminance(second));
        return (light + .05) / (dark + .05);
    }

    private static string[] SvgPaths(string path) => Regex
        .Matches(File.ReadAllText(path), "<path d=\"([^\"]+)\"")
        .Select(match => match.Groups[1].Value)
        .ToArray();

    private static IEnumerable<T> VisualChildren<T>(DependencyObject root) where T : DependencyObject
    {
        for (var index = 0; index < VisualTreeHelper.GetChildrenCount(root); index++)
        {
            var child = VisualTreeHelper.GetChild(root, index);
            if (child is T match) yield return match;
            foreach (var descendant in VisualChildren<T>(child)) yield return descendant;
        }
    }

    private static InstallerDialog CreateDialog(string title, string message, InstallerDialogTone tone)
    {
        var constructor = typeof(InstallerDialog).GetConstructor(
            BindingFlags.Instance | BindingFlags.NonPublic,
            binder: null,
            new[] { typeof(string), typeof(string), typeof(InstallerDialogTone) },
            modifiers: null);
        Assert.NotNull(constructor);
        return Assert.IsType<InstallerDialog>(constructor.Invoke(new object[] { title, message, tone }));
    }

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
