using System.IO;
using System.Text.Json;
using Microsoft.Win32;

namespace Savannaz.Lion.Setup;

public enum LionLifecycleAction
{
    FreshInstall,
    Update,
    Repair,
    DowngradeBlocked,
    Conflict,
}

public sealed record LionInstallationEvidence(
    string InstallPath,
    string Version,
    int HttpPort,
    int DatabasePort,
    string DatabaseMode,
    string DatabaseUser,
    string DatabasePassword,
    string Source);

public sealed record LionInstalledState(
    LionLifecycleAction Action,
    Version? InstalledVersion,
    Version PackageVersion,
    string InstallPath,
    int HttpPort,
    int DatabasePort,
    string DatabaseMode,
    string DatabaseUser,
    string DatabasePassword,
    string Source,
    string SafeMessage = "")
{
    public bool IsExisting => Action != LionLifecycleAction.FreshInstall;
    public bool IsBlocked => Action is LionLifecycleAction.DowngradeBlocked or LionLifecycleAction.Conflict;
    public string Operation => Action switch
    {
        LionLifecycleAction.Update => "update",
        LionLifecycleAction.Repair => "repair",
        _ => "install",
    };
}

public static class LionInstallationDetector
{
    private const string UninstallSubKey = @"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\SAVANNAZ Lion";

    public static LionInstalledState Detect(Version packageVersion)
    {
        var evidence = new List<LionInstallationEvidence>();
        AddRegistryEvidence(evidence, RegistryView.Registry64);
        AddRegistryEvidence(evidence, RegistryView.Registry32);
        AddServiceEvidence(evidence);

        var defaultRoot = Path.Combine(
            Environment.GetFolderPath(Environment.SpecialFolder.ProgramFiles),
            "Savannaz",
            "Lion");
        AddManifestEvidence(evidence, defaultRoot, "manifesto");

        var configRoot = Path.Combine(
            Environment.GetFolderPath(Environment.SpecialFolder.CommonApplicationData),
            "Savannaz",
            "Lion",
            "config");
        try
        {
            var uninstallInput = ReadJson(Path.Combine(configRoot, "uninstall-input.json"));
            var configuredRoot = GetString(uninstallInput, "installPath");
            if (!string.IsNullOrWhiteSpace(configuredRoot))
            {
                var before = evidence.Count;
                AddManifestEvidence(evidence, configuredRoot, "configuração protegida");
                if (evidence.Count == before)
                    evidence.Add(ReadOperationalEvidence(configuredRoot, string.Empty, "configuração protegida"));
            }
        }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException or JsonException) { }

        return Resolve(packageVersion, evidence);
    }

    public static LionInstalledState Resolve(Version packageVersion, IEnumerable<LionInstallationEvidence> evidence)
    {
        packageVersion = NormalizeVersion(packageVersion);
        var candidates = evidence
            .Where(item => !string.IsNullOrWhiteSpace(item.InstallPath))
            .GroupBy(item => NormalizePath(item.InstallPath), StringComparer.OrdinalIgnoreCase)
            .Select(group => Merge(group.Key, group))
            .ToArray();

        if (candidates.Length == 0)
            return new(
                LionLifecycleAction.FreshInstall,
                null,
                packageVersion,
                string.Empty,
                0,
                0,
                "local",
                "savannaz",
                string.Empty,
                "nenhuma");

        if (candidates.Length > 1)
            return new(
                LionLifecycleAction.Conflict,
                null,
                packageVersion,
                string.Empty,
                0,
                0,
                "local",
                "savannaz",
                string.Empty,
                string.Join(", ", candidates.Select(item => item.Source)),
                "Foi encontrada mais de uma instalação do SAVANNAZ Lion. Remova a instalação órfã antes de continuar.");

        var installed = candidates[0];
        var installedVersion = ParseVersion(installed.Version);
        var action = installedVersion is null || installedVersion == packageVersion
            ? LionLifecycleAction.Repair
            : installedVersion < packageVersion
                ? LionLifecycleAction.Update
                : LionLifecycleAction.DowngradeBlocked;
        var message = action == LionLifecycleAction.DowngradeBlocked
            ? $"A versão instalada ({installedVersion}) é mais recente que este pacote ({packageVersion}). Use um instalador igual ou mais recente."
            : string.Empty;
        return new(
            action,
            installedVersion,
            packageVersion,
            installed.InstallPath,
            installed.HttpPort > 0 ? installed.HttpPort : 9000,
            installed.DatabasePort > 0 ? installed.DatabasePort : 5432,
            string.IsNullOrWhiteSpace(installed.DatabaseMode) ? "local" : installed.DatabaseMode,
            string.IsNullOrWhiteSpace(installed.DatabaseUser) ? "savannaz" : installed.DatabaseUser,
            installed.DatabasePassword,
            installed.Source,
            message);
    }

    private static void AddRegistryEvidence(ICollection<LionInstallationEvidence> evidence, RegistryView view)
    {
        try
        {
            using var baseKey = RegistryKey.OpenBaseKey(RegistryHive.LocalMachine, view);
            using var key = baseKey.OpenSubKey(UninstallSubKey);
            var path = key?.GetValue("InstallLocation") as string;
            if (string.IsNullOrWhiteSpace(path)) return;
            var version = key?.GetValue("DisplayVersion") as string ?? string.Empty;
            evidence.Add(ReadOperationalEvidence(path, version, $"registro {view}"));
        }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException or System.Security.SecurityException) { }
    }

    private static void AddManifestEvidence(ICollection<LionInstallationEvidence> evidence, string path, string source)
    {
        try
        {
            var manifestPath = Path.Combine(NormalizePath(path), "bundle-manifest.json");
            if (!File.Exists(manifestPath)) return;
            var manifest = ReadJson(manifestPath);
            evidence.Add(ReadOperationalEvidence(path, GetString(manifest, "version"), source));
        }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException or JsonException or ArgumentException) { }
    }

    private static void AddServiceEvidence(ICollection<LionInstallationEvidence> evidence)
    {
        try
        {
            using var key = Registry.LocalMachine.OpenSubKey(@"SYSTEM\CurrentControlSet\Services\SavannazLion");
            var imagePath = key?.GetValue("ImagePath") as string;
            var executable = ExtractExecutablePath(imagePath);
            if (string.IsNullOrWhiteSpace(executable)) return;
            var servicesDirectory = Path.GetDirectoryName(executable);
            var installPath = servicesDirectory is null ? null : Path.GetDirectoryName(servicesDirectory);
            if (!string.IsNullOrWhiteSpace(installPath))
            {
                var version = string.Empty;
                var manifestPath = Path.Combine(installPath, "bundle-manifest.json");
                if (File.Exists(manifestPath)) version = GetString(ReadJson(manifestPath), "version");
                evidence.Add(ReadOperationalEvidence(installPath, version, "serviço do Windows"));
            }
        }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException or System.Security.SecurityException or ArgumentException) { }
    }

    private static LionInstallationEvidence ReadOperationalEvidence(string installPath, string version, string source)
    {
        var httpPort = 9000;
        var databasePort = 5432;
        var databaseMode = "local";
        var databaseUser = "savannaz";
        var databasePassword = string.Empty;
        try
        {
            var settingsPath = Path.Combine(
                Environment.GetFolderPath(Environment.SpecialFolder.CommonApplicationData),
                "Savannaz",
                "Lion",
                "config",
                "settings.json");
            var settings = ReadJson(settingsPath);
            httpPort = GetInt(settings, "httpPort", httpPort);
            databasePort = GetInt(settings, "databasePort", databasePort);
            databaseMode = GetString(settings, "databaseMode", databaseMode);
            databaseUser = GetString(settings, "databaseUser", databaseUser);
            databasePassword = GetString(settings, "databasePassword");
        }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException or JsonException) { }
        return new(NormalizePath(installPath), version, httpPort, databasePort, databaseMode, databaseUser, databasePassword, source);
    }

    private static LionInstallationEvidence Merge(string path, IEnumerable<LionInstallationEvidence> evidence)
    {
        var items = evidence.ToArray();
        var richest = items
            .OrderByDescending(item => ParseVersion(item.Version))
            .ThenByDescending(item => !string.IsNullOrWhiteSpace(item.DatabasePassword))
            .First();
        return richest with
        {
            InstallPath = path,
            Source = string.Join(" + ", items.Select(item => item.Source).Distinct(StringComparer.OrdinalIgnoreCase)),
        };
    }

    private static JsonElement ReadJson(string path)
    {
        using var document = JsonDocument.Parse(File.ReadAllText(path));
        return document.RootElement.Clone();
    }

    private static string GetString(JsonElement element, string name, string fallback = "") =>
        element.ValueKind == JsonValueKind.Object && element.TryGetProperty(name, out var value) && value.ValueKind == JsonValueKind.String
            ? value.GetString() ?? fallback
            : fallback;

    private static int GetInt(JsonElement element, string name, int fallback) =>
        element.ValueKind == JsonValueKind.Object && element.TryGetProperty(name, out var value) && value.TryGetInt32(out var parsed)
            ? parsed
            : fallback;

    private static Version? ParseVersion(string value) => Version.TryParse(value, out var parsed) ? NormalizeVersion(parsed) : null;

    private static Version NormalizeVersion(Version version) =>
        new(version.Major, version.Minor, Math.Max(0, version.Build));

    private static string ExtractExecutablePath(string? imagePath)
    {
        if (string.IsNullOrWhiteSpace(imagePath)) return string.Empty;
        var trimmed = imagePath.Trim();
        if (trimmed.StartsWith('"'))
        {
            var end = trimmed.IndexOf('"', 1);
            return end > 1 ? trimmed[1..end] : string.Empty;
        }
        var executableEnd = trimmed.IndexOf(".exe", StringComparison.OrdinalIgnoreCase);
        return executableEnd >= 0 ? trimmed[..(executableEnd + 4)] : trimmed.Split(' ', 2)[0];
    }

    private static string NormalizePath(string path) => Path.TrimEndingDirectorySeparator(Path.GetFullPath(path));
}
