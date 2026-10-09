namespace Savannaz.Installer.Core;

public sealed record InstallationProgress(string StepId, int Completed, int Total, string Message);

public sealed record InstallationResult(
    bool Succeeded,
    bool Cancelled,
    string SafeMessage,
    string DiagnosticReference)
{
    public static InstallationResult Success(string safeMessage = "Instalação concluída.", string diagnosticReference = "") =>
        new(true, false, safeMessage, diagnosticReference);
}

public interface IInstallationStep
{
    string Id { get; }
    Task ExecuteAsync(InstallPlan plan, CancellationToken cancellationToken);
    Task RollbackAsync(InstallPlan plan, CancellationToken cancellationToken);
}

public interface IInstallationRunner
{
    Task<InstallationResult> RunAsync(
        InstallPlan plan,
        IProgress<InstallationProgress>? progress,
        CancellationToken cancellationToken);
}

public sealed class InstallationRunner(IEnumerable<IInstallationStep> steps) : IInstallationRunner
{
    private readonly IReadOnlyList<IInstallationStep> _steps = steps.ToArray();

    public async Task<InstallationResult> RunAsync(
        InstallPlan plan,
        IProgress<InstallationProgress>? progress,
        CancellationToken cancellationToken)
    {
        var completed = new Stack<IInstallationStep>();
        try
        {
            for (var index = 0; index < _steps.Count; index++)
            {
                cancellationToken.ThrowIfCancellationRequested();
                var step = _steps[index];
                await step.ExecuteAsync(plan, cancellationToken).ConfigureAwait(false);
                completed.Push(step);
                progress?.Report(new InstallationProgress(step.Id, index + 1, _steps.Count, "Concluído"));
            }
            return InstallationResult.Success();
        }
        catch (OperationCanceledException)
        {
            await RollbackAsync(completed, plan).ConfigureAwait(false);
            return new(false, true, "Instalação cancelada. As etapas concluídas foram revertidas.", CreateReference());
        }
        catch
        {
            await RollbackAsync(completed, plan).ConfigureAwait(false);
            return new(false, false, "Não foi possível concluir. A reversão segura foi executada.", CreateReference());
        }
    }

    private static async Task RollbackAsync(Stack<IInstallationStep> completed, InstallPlan plan)
    {
        while (completed.TryPop(out var step))
        {
            try { await step.RollbackAsync(plan, CancellationToken.None).ConfigureAwait(false); }
            catch { /* Rollback is best-effort; diagnostics belong to the host sink. */ }
        }
    }

    private static string CreateReference() => $"SVZ-{DateTimeOffset.UtcNow:yyyyMMdd}-{Guid.NewGuid():N}"[..25];
}
