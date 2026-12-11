using System.Diagnostics;
using System.Text;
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
        StandardInputEncoding = new UTF8Encoding(encoderShouldEmitUTF8Identifier: false),
        StandardOutputEncoding = Encoding.UTF8,
        StandardErrorEncoding = Encoding.UTF8,
        CreateNoWindow = true,
    };

    public static string CreateSafeCommandPreview(InstallPlan plan) =>
        "powershell.exe -NoProfile -NonInteractive -File native-install-worker.ps1 -Action install [configuração protegida via stdin]";

    public static async Task<LionWorkerResult> RunAsync(
        string workerScript,
        string bundleRoot,
        InstallPlan plan,
        CancellationToken cancellationToken)
    {
        LionTlsMaterial tls;
        try
        {
            tls = LionTlsMaterial.Prepare(
                plan.Options.GetValueOrDefault("tlsCertificateMode"),
                plan.Options.GetValueOrDefault("tlsPfxPath"),
                plan.Secrets.GetValueOrDefault("tlsPfxPassword"));
        }
        catch (LionTlsException tlsError)
        {
            return new(new InstallationResult(false, false, tlsError.Message, CreateReference()), "lion_tls_invalid", null);
        }
        catch (System.Security.Cryptography.CryptographicException)
        {
            return new(
                new InstallationResult(false, false, "Não foi possível preparar o certificado HTTPS do SAVANNAZ Lion.", CreateReference()),
                "lion_tls_invalid",
                null);
        }

        // A senha do .pfx fica somente neste processo; o worker recebe o
        // certificado e a chave já convertidos, pelo stdin protegido.
        var workerSecrets = plan.Secrets
            .Where(pair => !pair.Key.Equals("tlsPfxPassword", StringComparison.OrdinalIgnoreCase))
            .ToDictionary(pair => pair.Key, pair => pair.Value, StringComparer.OrdinalIgnoreCase);
        var redacted = plan.Secrets.Values.Append(tls.PrivateKeyPem).ToArray();

        using var process = new Process { StartInfo = CreateStartInfo(workerScript, bundleRoot, plan) };
        process.Start();
        var payload = JsonSerializer.Serialize(new
        {
            options = plan.Options,
            secrets = workerSecrets,
            tls = new
            {
                certificatePem = tls.CertificatePem,
                privateKeyPem = tls.PrivateKeyPem,
                source = tls.Source,
                sha256 = tls.Sha256,
                trustLocally = tls.SelfSigned,
            },
        });
        await process.StandardInput.WriteAsync(payload.AsMemory(), cancellationToken);
        process.StandardInput.Close();
        var standardOutput = process.StandardOutput.ReadToEndAsync(cancellationToken);
        var standardError = process.StandardError.ReadToEndAsync(cancellationToken);
        try { await process.WaitForExitAsync(cancellationToken); }
        catch (OperationCanceledException)
        {
            if (!process.HasExited) process.Kill(entireProcessTree: true);
            return new(
                new InstallationResult(false, true, "Instalação cancelada. Execute novamente quando desejar.", CreateReference()),
                "cancelled",
                null);
        }
        var output = await standardOutput;
        var error = await standardError;
        return LionWorkerResultParser.Parse(output, error, process.ExitCode, redacted);
    }

    private static string CreateReference() => $"LION-{DateTimeOffset.UtcNow:yyyyMMdd}-{Guid.NewGuid():N}"[..26];
}
