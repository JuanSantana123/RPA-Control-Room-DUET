using System.Diagnostics;
using System.Text.Json;
using Savannaz.Installer.Core;

namespace Savannaz.Cheetah.Setup;

public static class CheetahWorker
{
    public static ProcessStartInfo CreateStartInfo(string workerScript, string payloadRoot, InstallPlan plan) => new()
    {
        FileName = "powershell.exe",
        Arguments = $"-NoProfile -NonInteractive -ExecutionPolicy Bypass -File \"{workerScript}\" -PayloadRoot \"{payloadRoot}\"",
        UseShellExecute = false,
        RedirectStandardInput = true,
        RedirectStandardOutput = true,
        RedirectStandardError = true,
        CreateNoWindow = true,
    };

    public static string BuildRequest(InstallPlan plan, CheetahTlsMaterial tls) => JsonSerializer.Serialize(new
    {
        options = plan.Options,
        secrets = plan.Secrets,
        // A chave privada viaja somente pela entrada padrão do worker.
        tls = new { certificatePem = tls.CertificatePem, privateKeyPem = tls.PrivateKeyPem, source = tls.Source, sha256 = tls.Sha256 },
    });

    public static async Task<InstallationResult> RunAsync(string workerScript, string payloadRoot, InstallPlan plan, CheetahTlsMaterial tls, CancellationToken cancellationToken)
    {
        using var process = new Process { StartInfo = CreateStartInfo(workerScript, payloadRoot, plan) };
        process.Start();
        await process.StandardInput.WriteAsync(BuildRequest(plan, tls).AsMemory(), cancellationToken);
        process.StandardInput.Close();
        var stdout = process.StandardOutput.ReadToEndAsync(cancellationToken);
        var stderr = process.StandardError.ReadToEndAsync(cancellationToken);
        try { await process.WaitForExitAsync(cancellationToken); }
        catch (OperationCanceledException)
        {
            if (!process.HasExited) process.Kill(entireProcessTree: true);
            return new(false, true, "Instalação cancelada sem persistir a configuração recebida.", Reference());
        }
        if (process.ExitCode == 0) return InstallationResult.Success();
        var safe = Redactor.Sanitize($"{await stdout}\n{await stderr}", plan.Secrets.Values.Append(tls.PrivateKeyPem));
        return new(false, false, string.IsNullOrWhiteSpace(safe) ? "O Cheetah não pôde ser instalado; a reversão foi acionada." : safe.Trim(), Reference());
    }

    private static string Reference() => $"CHEETAH-{DateTimeOffset.UtcNow:yyyyMMdd}-{Guid.NewGuid():N}"[..29];
}
