using System.Diagnostics;
using System.Text.Json;
using Savannaz.Installer.Core;

namespace Savannaz.Lion.Setup;

public static class LionWorker
{
    public static ProcessStartInfo CreateStartInfo(string workerScript, string bundleRoot, InstallPlan plan) => new()
    {
        FileName = "powershell.exe",
        Arguments = $"-NoProfile -NonInteractive -ExecutionPolicy Bypass -File \"{workerScript}\" -BundleRoot \"{bundleRoot}\" -Action install",
        UseShellExecute = false,
        RedirectStandardInput = true,
        RedirectStandardOutput = true,
        RedirectStandardError = true,
        CreateNoWindow = true,
    };

    public static string CreateSafeCommandPreview(InstallPlan plan) =>
        "powershell.exe -NoProfile -NonInteractive -File native-install-worker.ps1 -Action install [configuração protegida via stdin]";

    public static async Task<InstallationResult> RunAsync(
        string workerScript,
        string bundleRoot,
        InstallPlan plan,
        CancellationToken cancellationToken)
    {
        using var process = new Process { StartInfo = CreateStartInfo(workerScript, bundleRoot, plan) };
        process.Start();
        var payload = JsonSerializer.Serialize(new { options = plan.Options, secrets = plan.Secrets });
        await process.StandardInput.WriteAsync(payload.AsMemory(), cancellationToken);
        process.StandardInput.Close();
        var standardOutput = process.StandardOutput.ReadToEndAsync(cancellationToken);
        var standardError = process.StandardError.ReadToEndAsync(cancellationToken);
        try { await process.WaitForExitAsync(cancellationToken); }
        catch (OperationCanceledException)
        {
            if (!process.HasExited) process.Kill(entireProcessTree: true);
            return new(false, true, "Instalação cancelada. Execute novamente quando desejar.", CreateReference());
        }
        var output = await standardOutput;
        var error = await standardError;
        if (process.ExitCode == 0) return InstallationResult.Success();
        var safe = Redactor.Sanitize($"{output}\n{error}", plan.Secrets.Values);
        return new(false, false, string.IsNullOrWhiteSpace(safe) ? "A instalação falhou e a reversão foi acionada." : safe.Trim(), CreateReference());
    }

    private static string CreateReference() => $"LION-{DateTimeOffset.UtcNow:yyyyMMdd}-{Guid.NewGuid():N}"[..26];
}
