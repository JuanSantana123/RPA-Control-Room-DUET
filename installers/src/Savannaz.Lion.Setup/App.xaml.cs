using System.IO;
using System.Reflection;
using System.Windows;
using Savannaz.Installer.Core;
using Savannaz.Installer.UI;

namespace Savannaz.Lion.Setup;

public partial class App : Application
{
    private LionInstallCoordinator? _coordinator;
    private LionInstallOutcome? _lastOutcome;
    private Mutex? _setupMutex;

    protected override void OnStartup(StartupEventArgs e)
    {
        base.OnStartup(e);
        _setupMutex = new Mutex(initiallyOwned: true, @"Global\SAVANNAZ-Lion-Setup", out var ownsMutex);
        var packageVersion = Assembly.GetExecutingAssembly().GetName().Version ?? new Version(1, 0, 0);
        var installedState = LionInstallationDetector.Detect(packageVersion);
        var viewModel = LionPlanFactory.CreateExperience(installedState: installedState);
        var shell = new InstallerShell(viewModel);
        shell.InstallRequested += async (_, _) => await InstallAsync(shell, viewModel, e.Args);
        shell.RetrySummaryRequested += async (_, _) => await RetrySummaryAsync(shell, viewModel);
        MainWindow = shell;
        shell.Show();
        if (!ownsMutex)
        {
            InstallerDialog.Show(
                shell,
                "Instalador já está em execução",
                "Finalize a outra janela do SAVANNAZ Lion Setup antes de continuar.",
                InstallerDialogTone.Warning);
            shell.Close();
        }
    }

    protected override void OnExit(ExitEventArgs e)
    {
        try { _setupMutex?.ReleaseMutex(); }
        catch (ApplicationException) { }
        _setupMutex?.Dispose();
        base.OnExit(e);
    }

    private async Task InstallAsync(InstallerShell shell, InstallerViewModel viewModel, string[] arguments)
    {
        if (viewModel.IsBusy) return;
        var plan = LionPlanFactory.FromViewModel(viewModel, clearSecrets: false);
        var validation = LionPlanFactory.ValidateBeforeInstallation(plan);
        if (!validation.IsValid)
        {
            InstallerDialog.Show(shell, "Revise a configuração", validation.Message, InstallerDialogTone.Warning);
            return;
        }
        plan = LionPlanFactory.FromViewModel(viewModel);

        viewModel.BeginInstallation("Preparando o payload verificado…");
        string? temporaryPayload = null;
        string? temporaryWorkerDirectory = null;
        try
        {
            var explicitBundle = ReadArgument(arguments, "--bundle");
            var bundle = explicitBundle is not null
                ? Path.GetFullPath(explicitBundle)
                : temporaryPayload = EmbeddedPayload.ExtractFromAssembly(Assembly.GetExecutingAssembly());
            var assembly = Assembly.GetExecutingAssembly();
            EmbeddedPayload.ExtractUninstaller(assembly, bundle);
            var worker = EmbeddedPayload.ExtractWorker(assembly);
            temporaryWorkerDirectory = Path.GetDirectoryName(worker);
            var version = Assembly.GetExecutingAssembly().GetName().Version?.ToString(3) ?? "1.0.0";
            _coordinator = new LionInstallCoordinator(
                (effectivePlan, cancellationToken) => LionWorker.RunAsync(worker, bundle, effectivePlan, cancellationToken),
                new LionInstallationSummaryStore(),
                new LionInstallationSummaryPdfWriter(),
                port => !LionPlanFactory.IsPortOccupied(port),
                productVersion: version,
                installerVersion: version);
            var progress = new Progress<InstallationProgress>(item =>
            {
                viewModel.Progress = item.Total == 0 ? 0 : Math.Clamp(item.Completed * 100 / item.Total, 0, 100);
                viewModel.ProgressMessage = item.Message;
            });
            _lastOutcome = await _coordinator.InstallAsync(plan, progress, CancellationToken.None);
            ApplyOutcome(viewModel, _lastOutcome);
            if (_lastOutcome.State is InstallerRunState.Complete or InstallerRunState.ReportPending)
            {
                var adminPassword = plan.Secrets.GetValueOrDefault("adminPassword") ?? string.Empty;
                if (!string.IsNullOrEmpty(adminPassword))
                    viewModel.SetInitialAccess(
                        plan.Options.GetValueOrDefault("adminUsername") ?? "superadmin",
                        adminPassword,
                        plan.Options.GetValueOrDefault("adminPasswordGenerated")?.Equals("true", StringComparison.OrdinalIgnoreCase) == true);
                var databasePassword = plan.Secrets.GetValueOrDefault("databasePassword") ?? string.Empty;
                if (!string.IsNullOrEmpty(databasePassword))
                    viewModel.SetDatabaseAccess(
                        plan.Options.GetValueOrDefault("databaseUser") ?? "savannaz",
                        databasePassword,
                        plan.Options.GetValueOrDefault("databasePasswordGenerated")?.Equals("true", StringComparison.OrdinalIgnoreCase) == true);
            }
            if (_lastOutcome.State == InstallerRunState.Failed)
                InstallerDialog.Show(
                    shell,
                    "Instalação não concluída",
                    $"{_lastOutcome.SafeMessage}\n\nReferência: {_lastOutcome.Reference}",
                    InstallerDialogTone.Error);
            else if (_lastOutcome.State == InstallerRunState.ReportPending)
                InstallerDialog.Show(
                    shell,
                    "Ambiente pronto; resumo pendente",
                    $"{_lastOutcome.SafeMessage}\n\nReferência: {_lastOutcome.Reference}",
                    InstallerDialogTone.Warning);
        }
        catch (Exception)
        {
            viewModel.ApplyInstallationOutcome(
                InstallerRunState.Failed,
                plan.Options.GetValueOrDefault("installPath") ?? string.Empty,
                string.Empty,
                string.Empty,
                CreateReference(),
                "Não foi possível preparar o instalador. Nenhum segredo foi registrado.");
            InstallerDialog.Show(shell, "Falha segura", viewModel.ProgressMessage, InstallerDialogTone.Error);
        }
        finally
        {
            SafeDeleteDirectory(temporaryPayload);
            SafeDeleteDirectory(temporaryWorkerDirectory);
        }
    }

    private async Task RetrySummaryAsync(InstallerShell shell, InstallerViewModel viewModel)
    {
        if (_coordinator is null || _lastOutcome is null || viewModel.IsBusy) return;
        viewModel.BeginInstallation("Regenerando o resumo técnico…");
        _lastOutcome = await _coordinator.RetrySummaryAsync(_lastOutcome, CancellationToken.None);
        ApplyOutcome(viewModel, _lastOutcome);
        if (_lastOutcome.State == InstallerRunState.ReportPending)
            InstallerDialog.Show(
                shell,
                "Resumo ainda pendente",
                $"{_lastOutcome.SafeMessage}\n\nReferência: {_lastOutcome.Reference}",
                InstallerDialogTone.Warning);
    }

    private static void ApplyOutcome(InstallerViewModel viewModel, LionInstallOutcome outcome)
    {
        var path = outcome.Facts?.InstallPath ?? outcome.EffectivePlan.Options.GetValueOrDefault("installPath") ?? string.Empty;
        var port = outcome.Facts?.HttpPort;
        if (port is null && int.TryParse(outcome.EffectivePlan.Options.GetValueOrDefault("httpPort"), out var configuredPort))
            port = configuredPort;
        viewModel.ApplyInstallationOutcome(
            outcome.State,
            path,
            port > 0 ? $"https://localhost:{port}" : string.Empty,
            outcome.SummaryPath,
            outcome.Reference,
            outcome.SafeMessage);
    }

    private static string? ReadArgument(string[] arguments, string name)
    {
        var index = Array.FindIndex(arguments, item => item.Equals(name, StringComparison.OrdinalIgnoreCase));
        return index >= 0 && index + 1 < arguments.Length ? arguments[index + 1] : null;
    }

    private static void SafeDeleteDirectory(string? path)
    {
        if (string.IsNullOrWhiteSpace(path) || !Directory.Exists(path)) return;
        try { Directory.Delete(path, recursive: true); }
        catch (IOException) { }
        catch (UnauthorizedAccessException) { }
    }

    private static string CreateReference() => $"LION-{DateTimeOffset.UtcNow:yyyyMMdd}-{Guid.NewGuid():N}"[..26];
}
