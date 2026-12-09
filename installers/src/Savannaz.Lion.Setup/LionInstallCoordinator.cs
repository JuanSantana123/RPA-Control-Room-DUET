using System.IO;
using Savannaz.Installer.Core;
using Savannaz.Installer.UI;

namespace Savannaz.Lion.Setup;

public sealed record LionInstallOutcome(
    InstallerRunState State,
    InstallPlan EffectivePlan,
    LionInstallationFacts? Facts,
    string SummaryPath,
    string SafeMessage,
    string Reference);

public sealed class LionInstallCoordinator
{
    private const int MaximumExpressAttempts = 3;
    private readonly Func<InstallPlan, CancellationToken, Task<LionWorkerResult>> _runWorker;
    private readonly ILionInstallationSummaryStore _summaryStore;
    private readonly ILionInstallationSummaryPdfWriter _pdfWriter;
    private readonly Func<int, bool> _isPortAvailable;
    private readonly Func<DateTimeOffset> _clock;
    private readonly string _productVersion;
    private readonly string _installerVersion;

    public LionInstallCoordinator(
        Func<InstallPlan, CancellationToken, Task<LionWorkerResult>> runWorker,
        ILionInstallationSummaryStore summaryStore,
        ILionInstallationSummaryPdfWriter pdfWriter,
        Func<int, bool> isPortAvailable,
        Func<DateTimeOffset>? clock = null,
        string productVersion = "1.0.0",
        string installerVersion = "1.0.0")
    {
        _runWorker = runWorker;
        _summaryStore = summaryStore;
        _pdfWriter = pdfWriter;
        _isPortAvailable = isPortAvailable;
        _clock = clock ?? (() => DateTimeOffset.Now);
        _productVersion = productVersion;
        _installerVersion = installerVersion;
    }

    public async Task<LionInstallOutcome> InstallAsync(
        InstallPlan plan,
        IProgress<InstallationProgress>? progress,
        CancellationToken cancellationToken)
    {
        var startedAt = _clock();
        var reference = CreateReference(startedAt);
        var effectivePlan = plan;
        var rejectedPorts = new HashSet<int>();

        for (var attempt = 1; attempt <= MaximumExpressAttempts; attempt++)
        {
            cancellationToken.ThrowIfCancellationRequested();
            progress?.Report(new InstallationProgress("worker", attempt, MaximumExpressAttempts + 3, attempt == 1
                ? "Validando e implantando o ambiente…"
                : $"Portas atualizadas com segurança. Nova tentativa {attempt} de {MaximumExpressAttempts}…"));

            var workerResult = await _runWorker(effectivePlan, cancellationToken).ConfigureAwait(false);
            if (workerResult.Succeeded && workerResult.Facts is not null)
            {
                effectivePlan = ApplyEffectiveFacts(effectivePlan, workerResult.Facts);
                return await CompleteReportAsync(
                    effectivePlan,
                    workerResult.Facts,
                    startedAt,
                    reference,
                    progress,
                    cancellationToken).ConfigureAwait(false);
            }

            var canRetryPorts = plan.Mode == InstallMode.Express &&
                                plan.Options.GetValueOrDefault("operation", "install").Equals("install", StringComparison.OrdinalIgnoreCase) &&
                                workerResult.ErrorCode.Equals("port_in_use", StringComparison.OrdinalIgnoreCase);
            if (!canRetryPorts)
                return Failed(effectivePlan, workerResult.SafeMessage, workerResult.DiagnosticReference, reference);

            RejectConfiguredPorts(effectivePlan, rejectedPorts);
            if (attempt == MaximumExpressAttempts)
                return Failed(
                    effectivePlan,
                    "Não foi possível reservar portas livres após três tentativas. Feche o aplicativo que está usando as portas indicadas e tente novamente.",
                    workerResult.DiagnosticReference,
                    reference);

            var resolution = LionPortAllocator.Resolve(port => !rejectedPorts.Contains(port) && _isPortAvailable(port));
            if (!resolution.Succeeded || resolution.Resolution is null)
                return Failed(effectivePlan, resolution.Error, workerResult.DiagnosticReference, reference);
            effectivePlan = WithPorts(effectivePlan, resolution.Resolution);
        }

        return Failed(effectivePlan, "A instalação não foi concluída.", string.Empty, reference);
    }

    public async Task<LionInstallOutcome> RetrySummaryAsync(
        LionInstallOutcome outcome,
        CancellationToken cancellationToken)
    {
        if (outcome.State != InstallerRunState.ReportPending || outcome.Facts is null)
            return outcome;

        try
        {
            var summary = await LoadOrRecreateSummaryAsync(outcome, cancellationToken).ConfigureAwait(false);
            var path = await _pdfWriter.WriteAsync(summary, outcome.Facts.InstallPath, cancellationToken).ConfigureAwait(false);
            return outcome with
            {
                State = InstallerRunState.Complete,
                SummaryPath = path,
                SafeMessage = "Instalação e resumo concluídos com sucesso.",
            };
        }
        catch (OperationCanceledException) { throw; }
        catch
        {
            return outcome with
            {
                State = InstallerRunState.ReportPending,
                SummaryPath = string.Empty,
                SafeMessage = "O ambiente está operacional, mas o resumo ainda não pôde ser gerado. Tente novamente.",
            };
        }
    }

    private async Task<LionInstallOutcome> CompleteReportAsync(
        InstallPlan plan,
        LionInstallationFacts facts,
        DateTimeOffset startedAt,
        string reference,
        IProgress<InstallationProgress>? progress,
        CancellationToken cancellationToken)
    {
        var summary = LionInstallationSummaryFactory.Create(
            plan,
            facts,
            _productVersion,
            _installerVersion,
            startedAt,
            _clock() - startedAt,
            reference);
        try
        {
            progress?.Report(new InstallationProgress("manifest", 4, MaximumExpressAttempts + 3, "Gravando manifesto protegido…"));
            await _summaryStore.SaveAsync(summary, cancellationToken).ConfigureAwait(false);
            progress?.Report(new InstallationProgress("summary", 5, MaximumExpressAttempts + 3, "Gerando o resumo técnico…"));
            var path = await _pdfWriter.WriteAsync(summary, facts.InstallPath, cancellationToken).ConfigureAwait(false);
            progress?.Report(new InstallationProgress("complete", 6, MaximumExpressAttempts + 3, "Ambiente validado e resumo concluído."));
            return new(
                InstallerRunState.Complete,
                plan,
                facts,
                path,
                "Instalação e resumo concluídos com sucesso.",
                reference);
        }
        catch (OperationCanceledException) { throw; }
        catch
        {
            return new(
                InstallerRunState.ReportPending,
                plan,
                facts,
                string.Empty,
                "O ambiente está operacional, mas o resumo ainda não pôde ser gerado. Tente novamente.",
                reference);
        }
    }

    private async Task<LionInstallationSummary> LoadOrRecreateSummaryAsync(
        LionInstallOutcome outcome,
        CancellationToken cancellationToken)
    {
        try
        {
            return await _summaryStore.LoadAsync(cancellationToken).ConfigureAwait(false);
        }
        catch (OperationCanceledException) { throw; }
        catch (Exception exception) when (exception is IOException or UnauthorizedAccessException or System.Text.Json.JsonException)
        {
            var summary = LionInstallationSummaryFactory.Create(
                outcome.EffectivePlan,
                outcome.Facts!,
                _productVersion,
                _installerVersion,
                _clock(),
                TimeSpan.Zero,
                outcome.Reference);
            await _summaryStore.SaveAsync(summary, cancellationToken).ConfigureAwait(false);
            return summary;
        }
    }

    private static InstallPlan ApplyEffectiveFacts(InstallPlan plan, LionInstallationFacts facts)
    {
        var options = plan.Options.ToDictionary(pair => pair.Key, pair => pair.Value, StringComparer.OrdinalIgnoreCase);
        options["installPath"] = facts.InstallPath;
        options["httpPort"] = facts.HttpPort.ToString();
        options["databasePort"] = facts.DatabasePort.ToString();
        options["databaseMode"] = facts.DatabaseMode;
        options["databaseHost"] = facts.DatabaseHost;
        options["databaseName"] = facts.DatabaseName;
        options["databaseUser"] = facts.DatabaseUser;
        options["adminUsername"] = facts.AdminUsername;
        return InstallPlan.Create(plan.Product, plan.Mode, options);
    }

    private static InstallPlan WithPorts(InstallPlan plan, LionPortResolution ports)
    {
        var options = plan.Options.ToDictionary(pair => pair.Key, pair => pair.Value, StringComparer.OrdinalIgnoreCase);
        options["httpPort"] = ports.Http.EffectivePort.ToString();
        options["databasePort"] = ports.Database.EffectivePort.ToString();
        return InstallPlan.Create(plan.Product, plan.Mode, options, plan.Secrets);
    }

    private static void RejectConfiguredPorts(InstallPlan plan, ISet<int> rejected)
    {
        if (int.TryParse(plan.Options.GetValueOrDefault("httpPort"), out var http)) rejected.Add(http);
        if (int.TryParse(plan.Options.GetValueOrDefault("databasePort"), out var database)) rejected.Add(database);
    }

    private static LionInstallOutcome Failed(InstallPlan plan, string message, string diagnosticReference, string fallbackReference) =>
        new(
            InstallerRunState.Failed,
            plan,
            null,
            string.Empty,
            string.IsNullOrWhiteSpace(message) ? "A instalação não foi concluída." : message,
            string.IsNullOrWhiteSpace(diagnosticReference) ? fallbackReference : diagnosticReference);

    private static string CreateReference(DateTimeOffset now) => $"LION-{now:yyyyMMdd}-{Guid.NewGuid():N}"[..26];
}
