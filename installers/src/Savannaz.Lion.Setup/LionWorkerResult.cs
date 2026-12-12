using System.Text.Json;
using System.Text.RegularExpressions;
using Savannaz.Installer.Core;

namespace Savannaz.Lion.Setup;

public sealed record LionServiceFact(string Name, string DisplayName, string StartMode, string State);

public sealed record LionInstallationFacts(
    string InstallPath,
    int HttpPort,
    string DatabaseMode,
    string DatabaseHost,
    int DatabasePort,
    string DatabaseName,
    string DatabaseUser,
    string AdminUsername,
    IReadOnlyList<LionServiceFact> Services,
    bool HealthCheckPassed);

public sealed record LionWorkerResult(
    InstallationResult Outcome,
    string ErrorCode,
    LionInstallationFacts? Facts)
{
    public bool Succeeded => Outcome.Succeeded;
    public bool Cancelled => Outcome.Cancelled;
    public string SafeMessage => Outcome.SafeMessage;
    public string DiagnosticReference => Outcome.DiagnosticReference;
}

public static class LionWorkerResultParser
{
    private static readonly JsonSerializerOptions JsonOptions = new() { PropertyNameCaseInsensitive = true };

    public static LionWorkerResult Parse(
        string stdout,
        string stderr,
        int exitCode,
        IEnumerable<string> secrets)
    {
        var envelope = FindFinalEnvelope(stdout, stderr);
        if (envelope is null)
        {
            var safe = Redactor.Sanitize($"{stdout}\n{stderr}", secrets).Trim();
            if (exitCode == 0) safe = "O worker concluiu sem fornecer um resultado verificável.";
            if (string.IsNullOrWhiteSpace(safe)) safe = "A instalação falhou sem detalhes adicionais.";
            return new(new InstallationResult(false, false, safe, CreateReference()), "worker_output_invalid", null);
        }

        var message = Redactor.Sanitize(envelope.Message, secrets).Trim();
        if (string.IsNullOrWhiteSpace(message))
            message = envelope.Success ? "Instalação concluída." : "A instalação não foi concluída.";

        if (exitCode == 0 && envelope.Success && envelope.Facts is not null)
            return new(InstallationResult.Success(message), envelope.Code, envelope.Facts);

        // O worker grava o log técnico com a própria referência; a tela precisa
        // mostrar a mesma para o operador encontrar o arquivo.
        return new(
            new InstallationResult(false, false, message, ResolveReference(envelope.Reference)),
            string.IsNullOrWhiteSpace(envelope.Code) ? "lion_install_failed" : envelope.Code,
            null);
    }

    private static WorkerEnvelope? FindFinalEnvelope(params string[] streams)
    {
        var lines = streams
            .SelectMany(stream => (stream ?? string.Empty).Split(['\r', '\n'], StringSplitOptions.RemoveEmptyEntries))
            .Reverse();
        foreach (var line in lines)
        {
            try
            {
                var envelope = JsonSerializer.Deserialize<WorkerEnvelope>(line.Trim(), JsonOptions);
                if (envelope is not null && !string.IsNullOrWhiteSpace(envelope.Code)) return envelope;
            }
            catch (JsonException) { }
        }
        return null;
    }

    private static readonly Regex ReferencePattern = new("^LION-[0-9]{8}-[0-9a-f]{12}$", RegexOptions.CultureInvariant);

    private static string ResolveReference(string? reference) =>
        reference is not null && ReferencePattern.IsMatch(reference) ? reference : CreateReference();

    private static string CreateReference() => $"LION-{DateTimeOffset.UtcNow:yyyyMMdd}-{Guid.NewGuid():N}"[..26];

    private sealed record WorkerEnvelope(bool Success, string Code, string Message, LionInstallationFacts? Facts, string? Reference = null);
}
