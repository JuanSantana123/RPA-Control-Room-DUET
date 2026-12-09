using System.IO;
using Savannaz.Installer.Core;
using Savannaz.Installer.UI;
using Savannaz.Lion.Setup;

namespace Savannaz.Lion.Setup.Tests;

public sealed class LionInstallCoordinatorTests
{
    [Fact]
    public async Task InstallAsync_CompletesWithManifestAndPdfFromEffectiveFacts()
    {
        using var root = new TemporaryDirectory();
        var store = new RecordingStore(root.Path);
        var writer = new RecordingWriter(root.Path);
        var coordinator = CreateCoordinator(_ => Success(Facts(root.Path, 9001, 5434)), store, writer);

        var outcome = await coordinator.InstallAsync(LionPlanFactory.Create(InstallMode.Express), null, CancellationToken.None);

        Assert.Equal(InstallerRunState.Complete, outcome.State);
        Assert.Equal(Path.Combine(root.Path, LionInstallationSummaryPdfWriter.FileName), outcome.SummaryPath);
        Assert.NotNull(store.Saved);
        Assert.Equal(9001, store.Saved!.HttpPort.EffectivePort);
        Assert.Equal(5434, store.Saved.DatabasePort.EffectivePort);
        Assert.Equal(9001, int.Parse(outcome.EffectivePlan.Options["httpPort"]));
        Assert.Equal(5434, int.Parse(outcome.EffectivePlan.Options["databasePort"]));
        Assert.Empty(outcome.EffectivePlan.Secrets);
    }

    [Fact]
    public async Task InstallAsync_ExpressReallocatesAfterTwoPortConflictsThenCompletes()
    {
        using var root = new TemporaryDirectory();
        var calls = 0;
        var seen = new List<(int Http, int Database)>();
        var coordinator = CreateCoordinator(plan =>
        {
            seen.Add((int.Parse(plan.Options["httpPort"]), int.Parse(plan.Options["databasePort"])));
            calls++;
            return calls < 3 ? PortConflict() : Success(Facts(root.Path, seen[^1].Http, seen[^1].Database));
        }, new RecordingStore(root.Path), new RecordingWriter(root.Path));

        var outcome = await coordinator.InstallAsync(LionPlanFactory.Create(InstallMode.Express), null, CancellationToken.None);

        Assert.Equal(InstallerRunState.Complete, outcome.State);
        Assert.Equal(3, calls);
        Assert.Equal([(9000, 5432), (9001, 5433), (9002, 5434)], seen);
    }

    [Fact]
    public async Task InstallAsync_StopsAfterThreeExpressPortConflicts()
    {
        var calls = 0;
        var coordinator = CreateCoordinator(_ => { calls++; return PortConflict(); });

        var outcome = await coordinator.InstallAsync(LionPlanFactory.Create(InstallMode.Express), null, CancellationToken.None);

        Assert.Equal(InstallerRunState.Failed, outcome.State);
        Assert.Equal(3, calls);
        Assert.Contains("três", outcome.SafeMessage, StringComparison.OrdinalIgnoreCase);
    }

    [Fact]
    public async Task InstallAsync_CustomNeverChangesUserSelectedPorts()
    {
        InstallPlan? attempted = null;
        var plan = LionPlanFactory.Create(InstallMode.Custom, new Dictionary<string, string>
        {
            ["httpPort"] = "9077",
            ["databasePort"] = "5499",
        });
        var coordinator = CreateCoordinator(candidate => { attempted = candidate; return PortConflict(); });

        var outcome = await coordinator.InstallAsync(plan, null, CancellationToken.None);

        Assert.Equal(InstallerRunState.Failed, outcome.State);
        Assert.Equal("9077", attempted!.Options["httpPort"]);
        Assert.Equal("5499", attempted.Options["databasePort"]);
        Assert.Equal("9077", outcome.EffectivePlan.Options["httpPort"]);
        Assert.Equal("5499", outcome.EffectivePlan.Options["databasePort"]);
    }

    [Fact]
    public async Task InstallAsync_UpdateNeverChangesInstalledPorts()
    {
        var calls = 0;
        var plan = LionPlanFactory.Create(
            InstallMode.Express,
            new Dictionary<string, string>
            {
                ["operation"] = "update",
                ["httpPort"] = "9077",
                ["databasePort"] = "5499",
            },
            new Dictionary<string, string> { ["databasePassword"] = "preserved" });
        var coordinator = CreateCoordinator(_ => { calls++; return PortConflict(); });

        var outcome = await coordinator.InstallAsync(plan, null, CancellationToken.None);

        Assert.Equal(InstallerRunState.Failed, outcome.State);
        Assert.Equal(1, calls);
        Assert.Equal("9077", outcome.EffectivePlan.Options["httpPort"]);
        Assert.Equal("5499", outcome.EffectivePlan.Options["databasePort"]);
    }

    [Fact]
    public async Task InstallAsync_PropagatesSafeWorkerFailure()
    {
        var coordinator = CreateCoordinator(_ => new LionWorkerResult(
            new InstallationResult(false, false, "Falha segura.", "LION-FAIL"),
            "service_install_failed",
            null));

        var outcome = await coordinator.InstallAsync(LionPlanFactory.Create(InstallMode.Express), null, CancellationToken.None);

        Assert.Equal(InstallerRunState.Failed, outcome.State);
        Assert.Equal("Falha segura.", outcome.SafeMessage);
        Assert.Equal("LION-FAIL", outcome.Reference);
    }

    [Fact]
    public async Task InstallAsync_PdfFailureKeepsHealthyInstallationInReportPending()
    {
        using var root = new TemporaryDirectory();
        var store = new RecordingStore(root.Path);
        var writer = new RecordingWriter(root.Path) { Failure = new IOException("synthetic secret detail") };
        var coordinator = CreateCoordinator(_ => Success(Facts(root.Path, 9000, 5432)), store, writer);

        var outcome = await coordinator.InstallAsync(LionPlanFactory.Create(InstallMode.Express), null, CancellationToken.None);

        Assert.Equal(InstallerRunState.ReportPending, outcome.State);
        Assert.True(outcome.Facts!.HealthCheckPassed);
        Assert.Empty(outcome.SummaryPath);
        Assert.DoesNotContain("synthetic", outcome.SafeMessage, StringComparison.OrdinalIgnoreCase);
        Assert.NotNull(store.Saved);
    }

    [Fact]
    public async Task RetrySummaryAsync_UsesProtectedManifestAndCompletes()
    {
        using var root = new TemporaryDirectory();
        var store = new RecordingStore(root.Path);
        var writer = new RecordingWriter(root.Path) { Failure = new IOException("first write") };
        var coordinator = CreateCoordinator(_ => Success(Facts(root.Path, 9000, 5432)), store, writer);
        var pending = await coordinator.InstallAsync(LionPlanFactory.Create(InstallMode.Express), null, CancellationToken.None);
        writer.Failure = null;

        var completed = await coordinator.RetrySummaryAsync(pending, CancellationToken.None);

        Assert.Equal(InstallerRunState.Complete, completed.State);
        Assert.Equal(1, store.LoadCount);
        Assert.Equal(Path.Combine(root.Path, LionInstallationSummaryPdfWriter.FileName), completed.SummaryPath);
    }

    [Fact]
    public async Task InstallAsync_ReportsMonotonicProgress()
    {
        using var root = new TemporaryDirectory();
        var events = new List<InstallationProgress>();
        var progress = new InlineProgress<InstallationProgress>(events.Add);
        var coordinator = CreateCoordinator(
            _ => Success(Facts(root.Path, 9000, 5432)),
            new RecordingStore(root.Path),
            new RecordingWriter(root.Path));

        await coordinator.InstallAsync(LionPlanFactory.Create(InstallMode.Express), progress, CancellationToken.None);

        Assert.NotEmpty(events);
        Assert.Equal(events.OrderBy(item => item.Completed).Select(item => item.Completed), events.Select(item => item.Completed));
        Assert.Equal(events[^1].Total, events[^1].Completed);
    }

    private static LionInstallCoordinator CreateCoordinator(
        Func<InstallPlan, LionWorkerResult> worker,
        ILionInstallationSummaryStore? store = null,
        ILionInstallationSummaryPdfWriter? writer = null) =>
        new(
            (plan, _) => Task.FromResult(worker(plan)),
            store ?? new RecordingStore(Path.GetTempPath()),
            writer ?? new RecordingWriter(Path.GetTempPath()),
            port => port is >= 9000 and <= 9099 or >= 5432 and <= 5531,
            () => new DateTimeOffset(2026, 10, 9, 16, 0, 0, TimeSpan.FromHours(-3)),
            "2.5.0",
            "2.5.0");

    private static LionWorkerResult Success(LionInstallationFacts facts) =>
        new(InstallationResult.Success("Instalação concluída."), "lion_install_ok", facts);

    private static LionWorkerResult PortConflict() =>
        new(new InstallationResult(false, false, "Porta ocupada.", "LION-PORT"), "port_in_use", null);

    private static LionInstallationFacts Facts(string installPath, int httpPort, int databasePort) =>
        new(
            installPath,
            httpPort,
            "local",
            "127.0.0.1",
            databasePort,
            "savannaz",
            "savannaz",
            "superadmin",
            [new LionServiceFact("SavannazLion", "SAVANNAZ Lion", "Automatic", "Running")],
            true);

    private sealed class RecordingStore(string root) : ILionInstallationSummaryStore
    {
        public LionInstallationSummary? Saved { get; private set; }
        public int LoadCount { get; private set; }

        public Task<string> SaveAsync(LionInstallationSummary summary, CancellationToken cancellationToken)
        {
            Saved = summary;
            return Task.FromResult(Path.Combine(root, "installation-summary.json"));
        }

        public Task<LionInstallationSummary> LoadAsync(CancellationToken cancellationToken)
        {
            LoadCount++;
            return Task.FromResult(Saved ?? throw new FileNotFoundException());
        }
    }

    private sealed class RecordingWriter(string root) : ILionInstallationSummaryPdfWriter
    {
        public Exception? Failure { get; set; }

        public Task<string> WriteAsync(LionInstallationSummary summary, string destination, CancellationToken cancellationToken)
        {
            if (Failure is not null) return Task.FromException<string>(Failure);
            return Task.FromResult(Path.Combine(root, LionInstallationSummaryPdfWriter.FileName));
        }
    }

    private sealed class InlineProgress<T>(Action<T> report) : IProgress<T>
    {
        public void Report(T value) => report(value);
    }

    private sealed class TemporaryDirectory : IDisposable
    {
        public TemporaryDirectory() => Path = Directory.CreateTempSubdirectory("savannaz-coordinator-").FullName;
        public string Path { get; }
        public void Dispose() => Directory.Delete(Path, recursive: true);
    }
}
