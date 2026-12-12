using Savannaz.Lion.Setup;

namespace Savannaz.Lion.Setup.Tests;

public sealed class LionWorkerResultTests
{
    [Fact]
    public void Parse_ReturnsAllowlistedFactsFromTheFinalSuccessEnvelope()
    {
        const string output = """
            {"ok":true,"code":"preflight_ok","message":"Ambiente pronto."}
            {"success":true,"code":"lion_installed","message":"Instalação concluída.","facts":{"installPath":"C:\\Program Files\\Savannaz\\Lion","httpPort":9001,"databaseMode":"local","databaseHost":"127.0.0.1","databasePort":5434,"databaseName":"savannaz","databaseUser":"savannaz","adminUsername":"superadmin","services":[{"name":"SavannazLion","displayName":"SAVANNAZ Lion","startMode":"Automatic","state":"Running"}],"healthCheckPassed":true}}
            """;

        var result = LionWorkerResultParser.Parse(output, string.Empty, 0, []);

        Assert.True(result.Outcome.Succeeded);
        Assert.Equal("lion_installed", result.ErrorCode);
        Assert.NotNull(result.Facts);
        Assert.Equal(9001, result.Facts.HttpPort);
        Assert.Equal(5434, result.Facts.DatabasePort);
        Assert.Equal("Instalação concluída.", result.Outcome.SafeMessage);
        Assert.Equal("Running", Assert.Single(result.Facts.Services).State);
    }

    [Fact]
    public void Parse_PreservesActionablePortConflictCode()
    {
        const string error = "{\"success\":false,\"code\":\"port_in_use\",\"message\":\"A porta selecionada já está em uso.\"}";

        var result = LionWorkerResultParser.Parse(string.Empty, error, 20, []);

        Assert.False(result.Outcome.Succeeded);
        Assert.Equal("port_in_use", result.ErrorCode);
        Assert.Contains("porta", result.Outcome.SafeMessage, StringComparison.OrdinalIgnoreCase);
    }

    [Fact]
    public void Parse_RejectsMalformedSuccessOutput()
    {
        var result = LionWorkerResultParser.Parse("not-json", string.Empty, 0, []);

        Assert.False(result.Outcome.Succeeded);
        Assert.Equal("worker_output_invalid", result.ErrorCode);
        Assert.Null(result.Facts);
    }

    [Fact]
    public void Parse_RedactsSecretsFromMixedOutputAndKeepsPortugueseText()
    {
        const string secret = "synthetic-password-123";
        var error = $"Falha de conexão com senha {secret}\n{{\"success\":false,\"code\":\"database_failed\",\"message\":\"Não foi possível conectar usando {secret}.\"}}";

        var result = LionWorkerResultParser.Parse("etapa anterior", error, 40, [secret]);

        Assert.DoesNotContain(secret, result.Outcome.SafeMessage, StringComparison.Ordinal);
        Assert.Contains("Não foi possível", result.Outcome.SafeMessage, StringComparison.Ordinal);
        Assert.Contains("[PROTEGIDO]", result.Outcome.SafeMessage, StringComparison.Ordinal);
    }

    [Fact]
    public void Parse_KeepsTheWorkerReferenceThatNamesTheDiagnosticLog()
    {
        const string error = "{\"success\":false,\"code\":\"lion_install_failed\",\"message\":\"A instalação não foi concluída.\",\"reference\":\"LION-20261212-0123456789ab\"}";

        var result = LionWorkerResultParser.Parse(string.Empty, error, 1, []);

        Assert.False(result.Outcome.Succeeded);
        Assert.Equal("LION-20261212-0123456789ab", result.DiagnosticReference);
    }

    [Fact]
    public void Parse_ReplacesAMalformedWorkerReference()
    {
        const string error = "{\"success\":false,\"code\":\"lion_install_failed\",\"message\":\"Falha.\",\"reference\":\"..\\\\..\\\\x\"}";

        var result = LionWorkerResultParser.Parse(string.Empty, error, 1, []);

        Assert.Matches("^LION-[0-9]{8}-[0-9a-f]{12}$", result.DiagnosticReference);
    }
}
