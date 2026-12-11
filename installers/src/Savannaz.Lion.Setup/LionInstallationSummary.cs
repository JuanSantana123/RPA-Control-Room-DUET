using System.Runtime.InteropServices;
using Savannaz.Installer.Core;

namespace Savannaz.Lion.Setup;

public sealed record InstallationPortSummary(int PreferredPort, int EffectivePort)
{
    public bool Changed => PreferredPort != EffectivePort;
}

public sealed record InstallationDatabaseSummary(
    string Mode,
    string Host,
    int Port,
    string Name,
    string User);

public sealed record InstallationUserSummary(string UserName, string Role);

public sealed record LionInstallationSummary(
    string Reference,
    string ProductName,
    string ProductVersion,
    string InstallerVersion,
    string InstallMode,
    DateTimeOffset StartedAt,
    long DurationSeconds,
    string MachineName,
    string OperatingSystem,
    string Architecture,
    string InstallPath,
    string AccessUrl,
    InstallationPortSummary HttpPort,
    InstallationPortSummary DatabasePort,
    InstallationDatabaseSummary Database,
    IReadOnlyList<InstallationUserSummary> CreatedUsers,
    IReadOnlyList<LionServiceFact> Services,
    bool HealthCheckPassed);

public static class LionInstallationSummaryFactory
{
    public static LionInstallationSummary Create(
        InstallPlan plan,
        LionInstallationFacts facts,
        string productVersion,
        string installerVersion,
        DateTimeOffset startedAt,
        TimeSpan duration,
        string reference) =>
        new(
            reference,
            "SAVANNAZ Lion",
            productVersion,
            installerVersion,
            plan.Options.GetValueOrDefault("operation", "install") switch
            {
                "update" => "Atualização in-place",
                "repair" => "Reparo in-place",
                _ => plan.Mode == InstallMode.Express ? "Expressa" : "Personalizada",
            },
            startedAt,
            Math.Max(0, (long)duration.TotalSeconds),
            Environment.MachineName,
            RuntimeInformation.OSDescription,
            RuntimeInformation.OSArchitecture.ToString(),
            facts.InstallPath,
            $"https://localhost:{facts.HttpPort}",
            new InstallationPortSummary(9000, facts.HttpPort),
            new InstallationPortSummary(5432, facts.DatabasePort),
            new InstallationDatabaseSummary(
                facts.DatabaseMode,
                facts.DatabaseHost,
                facts.DatabasePort,
                facts.DatabaseName,
                facts.DatabaseUser),
            [
                new InstallationUserSummary(facts.AdminUsername, "Superadministrador"),
                new InstallationUserSummary(facts.DatabaseUser, "Proprietário do banco de dados"),
            ],
            facts.Services,
            facts.HealthCheckPassed);
}
