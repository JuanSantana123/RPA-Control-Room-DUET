using System.Collections.Immutable;
using Savannaz.Installer.Core;

namespace Savannaz.Installer.Core.Tests;

public sealed class InstallerCoreTests
{
    [Fact]
    public void InstallPlan_FreezesOptionsAndSecrets()
    {
        var options = new Dictionary<string, string> { ["httpPort"] = "8443" };
        var secrets = new Dictionary<string, string> { ["databasePassword"] = "private" };

        var plan = InstallPlan.Create(InstallerProduct.Lion, InstallMode.Custom, options, secrets);
        options["httpPort"] = "9999";
        secrets.Clear();

        Assert.Equal("8443", plan.Options["httpPort"]);
        Assert.Equal("private", plan.Secrets["databasePassword"]);
        Assert.IsType<ImmutableDictionary<string, string>>(plan.Options);
    }

    [Theory]
    [InlineData(0)]
    [InlineData(65536)]
    [InlineData(80)]
    public void PortValidator_BlocksInvalidOrReservedPorts(int port)
    {
        var result = PortValidator.Validate(new[] { port }, _ => false);
        Assert.False(result.IsValid);
    }

    [Fact]
    public void PortValidator_BlocksDuplicatesAndOccupiedPorts()
    {
        Assert.False(PortValidator.Validate(new[] { 8080, 8080 }, _ => false).IsValid);
        Assert.False(PortValidator.Validate(new[] { 8080 }, value => value == 8080).IsValid);
        Assert.True(PortValidator.Validate(new[] { 8080, 5432 }, _ => false).IsValid);
    }

    [Theory]
    [InlineData("https://lion.example.local")]
    [InlineData("http://localhost:9000")]
    public void UrlValidator_AcceptsSecureOrLocalControlRoom(string value)
    {
        Assert.True(UrlValidator.ControlRoom(value).IsValid);
    }

    [Theory]
    [InlineData("http://remote.example.local")]
    [InlineData("https://user:password@example.local")]
    [InlineData("javascript:alert(1)")]
    public void UrlValidator_BlocksUnsafeDestinations(string value)
    {
        Assert.False(UrlValidator.ControlRoom(value).IsValid);
    }

    [Fact]
    public void Redactor_RemovesKnownSecretsAndSensitiveAssignments()
    {
        const string secret = "enrollment-secret-921";
        var value = Redactor.Sanitize(
            $"token={secret} password=hunter2 postgresql://user:hunter2@db/lion",
            new[] { secret, "hunter2" });

        Assert.DoesNotContain(secret, value);
        Assert.DoesNotContain("hunter2", value);
        Assert.Contains("[PROTEGIDO]", value);
    }

    [Fact]
    public async Task InstallationRunner_ReportsOrderedProgress()
    {
        var events = new List<InstallationProgress>();
        var steps = new IInstallationStep[]
        {
            new RecordingStep("validate"),
            new RecordingStep("install"),
            new RecordingStep("verify"),
        };
        var runner = new InstallationRunner(steps);

        var result = await runner.RunAsync(
            InstallPlan.Create(InstallerProduct.Lion, InstallMode.Express),
            new ImmediateProgress<InstallationProgress>(events.Add),
            CancellationToken.None);

        Assert.True(result.Succeeded);
        Assert.Equal(new[] { "validate", "install", "verify" }, events.Select(item => item.StepId));
    }

    [Fact]
    public async Task InstallationRunner_RollsBackCompletedStepsOnFailure()
    {
        var completed = new RecordingStep("completed");
        var failing = new RecordingStep("failing", shouldFail: true);
        var runner = new InstallationRunner(new IInstallationStep[] { completed, failing });

        var result = await runner.RunAsync(
            InstallPlan.Create(InstallerProduct.Cheetah, InstallMode.Custom),
            progress: null,
            CancellationToken.None);

        Assert.False(result.Succeeded);
        Assert.True(completed.WasRolledBack);
        Assert.False(failing.WasRolledBack);
        Assert.DoesNotContain("test-secret", result.SafeMessage);
    }

    [Fact]
    public async Task InstallationRunner_HonorsCancellationBeforeStartingNextStep()
    {
        using var cancellation = new CancellationTokenSource();
        var first = new RecordingStep("first", onExecute: cancellation.Cancel);
        var second = new RecordingStep("second");
        var runner = new InstallationRunner(new IInstallationStep[] { first, second });

        var result = await runner.RunAsync(
            InstallPlan.Create(InstallerProduct.Lion, InstallMode.Express),
            progress: null,
            cancellation.Token);

        Assert.True(result.Cancelled);
        Assert.Equal(0, second.ExecutionCount);
        Assert.True(first.WasRolledBack);
    }

    private sealed class ImmediateProgress<T>(Action<T> handler) : IProgress<T>
    {
        public void Report(T value) => handler(value);
    }

    private sealed class RecordingStep(
        string id,
        bool shouldFail = false,
        Action? onExecute = null) : IInstallationStep
    {
        public string Id => id;
        public int ExecutionCount { get; private set; }
        public bool WasRolledBack { get; private set; }

        public Task ExecuteAsync(InstallPlan plan, CancellationToken cancellationToken)
        {
            ExecutionCount++;
            onExecute?.Invoke();
            if (shouldFail) throw new InvalidOperationException("test-secret failure");
            return Task.CompletedTask;
        }

        public Task RollbackAsync(InstallPlan plan, CancellationToken cancellationToken)
        {
            WasRolledBack = true;
            return Task.CompletedTask;
        }
    }
}
