using System.IO;
using System.Security.AccessControl;
using System.Security.Principal;
using System.Text.Json;

namespace Savannaz.Lion.Setup;

public interface ILionInstallationSummaryStore
{
    Task<string> SaveAsync(LionInstallationSummary summary, CancellationToken cancellationToken);
    Task<LionInstallationSummary> LoadAsync(CancellationToken cancellationToken);
}

public sealed class LionInstallationSummaryStore : ILionInstallationSummaryStore
{
    private static readonly JsonSerializerOptions JsonOptions = new() { WriteIndented = true };
    private readonly string _programDataRoot;
    private readonly bool _protectWithAdministrativeAcl;

    public LionInstallationSummaryStore(string? programDataRoot = null)
    {
        _programDataRoot = programDataRoot ?? Environment.GetFolderPath(Environment.SpecialFolder.CommonApplicationData);
        _protectWithAdministrativeAcl = programDataRoot is null;
    }

    public async Task<string> SaveAsync(LionInstallationSummary summary, CancellationToken cancellationToken)
    {
        var directory = Path.Combine(_programDataRoot, "Savannaz", "Lion", "install");
        Directory.CreateDirectory(directory);
        if (_protectWithAdministrativeAcl && OperatingSystem.IsWindows()) ProtectDirectory(directory);

        var finalPath = Path.Combine(directory, "installation-summary.json");
        var temporaryPath = Path.Combine(directory, $".{Guid.NewGuid():N}.tmp");
        try
        {
            await using (var stream = new FileStream(temporaryPath, FileMode.CreateNew, FileAccess.Write, FileShare.None, 4096, FileOptions.WriteThrough))
                await JsonSerializer.SerializeAsync(stream, summary, JsonOptions, cancellationToken);
            File.Move(temporaryPath, finalPath, overwrite: true);
            return finalPath;
        }
        finally
        {
            try { File.Delete(temporaryPath); } catch (IOException) { }
        }
    }

    public async Task<LionInstallationSummary> LoadAsync(CancellationToken cancellationToken)
    {
        var path = SummaryPath();
        await using var stream = new FileStream(path, FileMode.Open, FileAccess.Read, FileShare.Read);
        return await JsonSerializer.DeserializeAsync<LionInstallationSummary>(stream, JsonOptions, cancellationToken)
            ?? throw new InvalidDataException("O manifesto protegido da instalação está vazio.");
    }

    private string SummaryPath() => Path.Combine(_programDataRoot, "Savannaz", "Lion", "install", "installation-summary.json");

    private static void ProtectDirectory(string directory)
    {
        var security = new DirectorySecurity();
        security.SetAccessRuleProtection(isProtected: true, preserveInheritance: false);
        security.AddAccessRule(Rule(WellKnownSidType.LocalSystemSid));
        security.AddAccessRule(Rule(WellKnownSidType.BuiltinAdministratorsSid));
        new DirectoryInfo(directory).SetAccessControl(security);
    }

    private static FileSystemAccessRule Rule(WellKnownSidType sidType) =>
        new(
            new SecurityIdentifier(sidType, null),
            FileSystemRights.FullControl,
            InheritanceFlags.ContainerInherit | InheritanceFlags.ObjectInherit,
            PropagationFlags.None,
            AccessControlType.Allow);
}
