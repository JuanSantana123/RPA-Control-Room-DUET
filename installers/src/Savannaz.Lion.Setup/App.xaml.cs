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

    protected override void OnStartup(StartupEventArgs e)
    {
        base.OnStartup(e);
        var viewModel = LionPlanFactory.CreateExperience();
        var shell = new InstallerShell(viewModel);
        shell.InstallRequested += async (_, _) => await InstallAsync(shell, viewModel, e.Args);
        shell.RetrySummaryRequested += async (_, _) => await RetrySummaryAsync(shell, viewModel);
        MainWindow = shell;
        shell.Show();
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
            var worker = EmbeddedPayload.ExtractWorker(Assembly.GetExecutingAssembly());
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
            port > 0 ? $"http://localhost:{port}" : string.Empty,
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
