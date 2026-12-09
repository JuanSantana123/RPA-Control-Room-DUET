using System.IO;
using System.Text.Json;
using PdfSharp.Pdf.IO;
using Savannaz.Installer.Core;
using Savannaz.Lion.Setup;

namespace Savannaz.Lion.Setup.Tests;

public sealed class LionInstallationSummaryTests
{
    [Fact]
    public void Create_ProducesAnAllowlistedSummaryWithoutSecretPropertiesOrValues()
    {
        var plan = LionPlanFactory.Create(
            InstallMode.Express,
            new Dictionary<string, string>
            {
                ["httpPort"] = "9001",
                ["databasePort"] = "5434",
                ["databasePasswordMode"] = "manual",
            },
            new Dictionary<string, string>
            {
                ["adminPassword"] = "admin-secret",
                ["agentTokenKey"] = "token-secret",
                ["databasePassword"] = "database-secret",
                ["databasePasswordConfirmation"] = "database-secret",
            });

        var summary = CreateSummary(plan);
        var json = JsonSerializer.Serialize(summary);
        var prohibitedNames = new[] { "password", "token", "secret", "connectionstring" };

        Assert.All(
            typeof(LionInstallationSummary).GetProperties(),
            property => Assert.DoesNotContain(prohibitedNames, name => property.Name.Contains(name, StringComparison.OrdinalIgnoreCase)));
        Assert.DoesNotContain("admin-secret", json, StringComparison.Ordinal);
        Assert.DoesNotContain("token-secret", json, StringComparison.Ordinal);
        Assert.DoesNotContain("database-secret", json, StringComparison.Ordinal);
        Assert.Equal(9001, summary.HttpPort.EffectivePort);
        Assert.Equal(5434, summary.DatabasePort.EffectivePort);
    }

    [Fact]
    public async Task Store_WritesCanonicalManifestAtomically()
    {
        using var root = new TemporaryDirectory();
        var store = new LionInstallationSummaryStore(root.Path);
        var summary = CreateSummary(LionPlanFactory.Create(InstallMode.Express));

        var path = await store.SaveAsync(summary, CancellationToken.None);

        Assert.Equal(System.IO.Path.Combine(root.Path, "Savannaz", "Lion", "install", "installation-summary.json"), path);
        Assert.Equal(summary.Reference, JsonSerializer.Deserialize<LionInstallationSummary>(await File.ReadAllTextAsync(path))!.Reference);
        Assert.Empty(Directory.EnumerateFiles(System.IO.Path.GetDirectoryName(path)!, "*.tmp"));
    }

    [Fact]
    public async Task PdfWriter_CreatesBrandedReadablePdfAtTheExactDestination()
    {
        using var root = new TemporaryDirectory();
        var writer = new LionInstallationSummaryPdfWriter();
        var summary = CreateSummary(
            LionPlanFactory.Create(InstallMode.Express),
            installPath: System.IO.Path.Combine(root.Path, "Aplicações SAVANNAZ", new string('L', 80)));

        var path = await writer.WriteAsync(summary, root.Path, CancellationToken.None);

        Assert.Equal(System.IO.Path.Combine(root.Path, "SAVANNAZ-Lion-Installation-Summary.pdf"), path);
        Assert.Equal("%PDF-", System.Text.Encoding.ASCII.GetString((await File.ReadAllBytesAsync(path))[..5]));
        using var document = PdfReader.Open(path, PdfDocumentOpenMode.Import);
        Assert.True(document.PageCount >= 1);
        Assert.Equal("SAVANNAZ Lion - Resumo da instalação", document.Info.Title);
        Assert.Contains("Horizon Circuit", document.Info.Subject, StringComparison.Ordinal);
    }

    [Fact]
    public async Task PdfWriter_DoesNotLeaveAFinalFileWhenTheDestinationCannotBeCreated()
    {
        using var root = new TemporaryDirectory();
        var blocked = System.IO.Path.Combine(root.Path, "blocked");
        await File.WriteAllTextAsync(blocked, "not-a-directory");
        var writer = new LionInstallationSummaryPdfWriter();

        await Assert.ThrowsAnyAsync<IOException>(() => writer.WriteAsync(
            CreateSummary(LionPlanFactory.Create(InstallMode.Express)),
            blocked,
            CancellationToken.None));

        Assert.False(File.Exists(System.IO.Path.Combine(blocked, "SAVANNAZ-Lion-Installation-Summary.pdf")));
    }

    private static LionInstallationSummary CreateSummary(InstallPlan plan, string? installPath = null)
    {
        var facts = new LionInstallationFacts(
            installPath ?? plan.Options["installPath"],
            int.Parse(plan.Options["httpPort"]),
            plan.Options["databaseMode"],
            plan.Options["databaseHost"],
            int.Parse(plan.Options["databasePort"]),
            plan.Options["databaseName"],
            plan.Options["databaseUser"],
            plan.Options["adminUsername"],
            [new LionServiceFact("SavannazLion", "SAVANNAZ Lion", "Automatic", "Running")],
            true);
        return LionInstallationSummaryFactory.Create(
            plan,
            facts,
            "2.5.0",
            "2.5.0",
            new DateTimeOffset(2026, 10, 9, 15, 30, 0, TimeSpan.FromHours(-3)),
            TimeSpan.FromMinutes(2),
            "LION-20261009-TESTE");
    }

    private sealed class TemporaryDirectory : IDisposable
    {
        public TemporaryDirectory() => Path = Directory.CreateTempSubdirectory("savannaz-summary-").FullName;
        public string Path { get; }
        public void Dispose() => Directory.Delete(Path, recursive: true);
    }
}
