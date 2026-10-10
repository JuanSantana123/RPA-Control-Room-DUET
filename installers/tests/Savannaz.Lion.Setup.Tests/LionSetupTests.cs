using System.IO;
using System.IO.Compression;
using System.Diagnostics;
using System.Text;
using Savannaz.Installer.Core;
using Savannaz.Installer.UI;
using Savannaz.Lion.Setup;

namespace Savannaz.Lion.Setup.Tests;

public sealed class LionSetupTests
{
    [Fact]
    public void ExpressDefaults_UseManagedPostgresAndRecommendedPorts()
    {
        var plan = LionPlanFactory.Create(InstallMode.Express);

        Assert.Equal("9000", plan.Options["httpPort"]);
        Assert.Equal("5432", plan.Options["databasePort"]);
        Assert.Equal("local", plan.Options["databaseMode"]);
        Assert.Equal("disable", plan.Options["databaseSslMode"]);
    }

    [Fact]
    public void ExpressExperience_ContainsOnlyReadOnlyConfigurationAfterMode()
    {
        var viewModel = LionPlanFactory.CreateExperience(_ => true);

        viewModel.SelectMode(InstallMode.Express);

        Assert.Equal(new[] { "mode", "automatic", "review", "progress", "completion" }, viewModel.VisibleSteps.Select(step => step.Id));
        Assert.All(
            viewModel.VisibleSteps.Where(step => step.Id != "mode").SelectMany(step => step.Fields),
            field => Assert.Equal(InstallerFieldPresentation.ReadOnly, field.Presentation));
    }

    [Fact]
    public void ExpressExperience_StillLoadsWhenAutomaticPortRangesAreExhausted()
    {
        var viewModel = LionPlanFactory.CreateExperience(_ => false);

        var automatic = viewModel.VisibleSteps.Single(step => step.Id == "automatic");
        Assert.Equal("9000", automatic.Fields.Single(field => field.Key == "httpPort").Value);
        Assert.Equal("5432", automatic.Fields.Single(field => field.Key == "databasePort").Value);
        Assert.Contains(
            "será confirmada novamente",
            automatic.Fields.Single(field => field.Key == "httpPort").Description,
            StringComparison.OrdinalIgnoreCase);
    }

    [Fact]
    public void FromViewModel_ExpressKeepsTheManagedDatabaseContract()
    {
        var viewModel = LionPlanFactory.CreateExperience(_ => true);
        viewModel.SelectMode(InstallMode.Express);

        var plan = LionPlanFactory.FromViewModel(viewModel, clearSecrets: false);

        Assert.Equal("local", plan.Options["databaseMode"]);
        Assert.Equal("127.0.0.1", plan.Options["databaseHost"]);
        Assert.Equal("disable", plan.Options["databaseSslMode"]);
    }

    [Fact]
    public void FromViewModel_ExpressProvidesAnEmptyDatabasePasswordForSecureGeneration()
    {
        var viewModel = LionPlanFactory.CreateExperience(_ => true);
        viewModel.SelectMode(InstallMode.Express);

        var plan = LionPlanFactory.FromViewModel(viewModel, clearSecrets: false);

        Assert.True(plan.Secrets.TryGetValue("databasePassword", out var password));
        Assert.Equal(string.Empty, password);
    }

    [Fact]
    public void CustomExperience_ExposesDestinationNetworkDatabaseAndIdentity()
    {
        var viewModel = LionPlanFactory.CreateExperience(_ => true);

        viewModel.SelectMode(InstallMode.Custom);

        Assert.Equal(
            new[] { "mode", "destination", "network", "database", "identity", "review", "progress", "completion" },
            viewModel.VisibleSteps.Select(step => step.Id));
        var path = viewModel.VisibleSteps.Single(step => step.Id == "destination").Fields.Single(field => field.Key == "installPath");
        Assert.Equal(InstallerFieldPresentation.Path, path.Presentation);
    }

    [Fact]
    public void FromViewModel_NormalizesTheCustomDestinationBeforeExecution()
    {
        var viewModel = LionPlanFactory.CreateExperience(_ => true);
        viewModel.SelectMode(InstallMode.Custom);
        var field = viewModel.VisibleSteps
            .Single(step => step.Id == "destination")
            .Fields.Single(item => item.Key == "installPath");
        field.Value = Path.Combine(Path.GetTempPath(), "Instalação SAVANNAZ", "..", "Lion");

        var plan = LionPlanFactory.FromViewModel(viewModel, clearSecrets: false);

        Assert.Equal(Path.GetFullPath(field.Value), plan.Options["installPath"]);
        Assert.DoesNotContain($"{Path.DirectorySeparatorChar}..{Path.DirectorySeparatorChar}", plan.Options["installPath"], StringComparison.Ordinal);
    }

    [Fact]
    public void CustomPlan_AcceptsExternalPostgresWithoutLeakingPassword()
    {
        var plan = LionPlanFactory.Create(
            InstallMode.Custom,
            new Dictionary<string, string>
            {
                ["httpPort"] = "9443",
                ["databasePort"] = "5439",
                ["databaseMode"] = "external",
                ["databaseHost"] = "postgres.internal",
            },
            new Dictionary<string, string> { ["databasePassword"] = "lion-secret" });

        Assert.True(LionPlanFactory.Validate(plan, _ => false).IsValid);
        Assert.DoesNotContain("lion-secret", LionWorker.CreateSafeCommandPreview(plan));
        Assert.Equal("lion-secret", plan.Secrets["databasePassword"]);
    }

    [Fact]
    public void CustomPlan_BlocksDuplicateOrOccupiedPorts()
    {
        var duplicate = LionPlanFactory.Create(InstallMode.Custom, new Dictionary<string, string>
        {
            ["httpPort"] = "8080", ["databasePort"] = "8080",
        });
        var occupied = LionPlanFactory.Create(InstallMode.Custom, new Dictionary<string, string>
        {
            ["httpPort"] = "9000", ["databasePort"] = "5432",
        });

        Assert.False(LionPlanFactory.Validate(duplicate, _ => false).IsValid);
        Assert.False(LionPlanFactory.Validate(occupied, port => port == 9000).IsValid);
    }

    [Fact]
    public void RepairPlan_AllowsOnlyPortsOwnedByTheExistingSavannazInstallation()
    {
        var plan = LionPlanFactory.Create(InstallMode.Custom, new Dictionary<string, string>
        {
            ["httpPort"] = "9000", ["databasePort"] = "5437",
        });

        var managedDatabase = LionPlanFactory.Validate(
            plan,
            port => port == 5437,
            port => port == 5437);
        var unrelatedHttp = LionPlanFactory.Validate(
            plan,
            port => port == 9000,
            port => port == 5437);

        Assert.True(managedDatabase.IsValid);
        Assert.False(unrelatedHttp.IsValid);
    }

    [Fact]
    public void HostValidation_LeavesLateExpressPortConflictsToTheCoordinator()
    {
        var express = LionPlanFactory.Create(InstallMode.Express);
        var custom = LionPlanFactory.Create(InstallMode.Custom);

        Assert.True(LionPlanFactory.ValidateBeforeInstallation(express, _ => true).IsValid);
        Assert.False(LionPlanFactory.ValidateBeforeInstallation(custom, _ => true).IsValid);
    }

    [Fact]
    public void ArtifactName_IsDeterministicAndProductSpecific()
    {
        Assert.Equal("SAVANNAZ-Lion-Setup-2.4.1-win-x64.exe", LionArtifactNaming.ForVersion("2.4.1"));
    }

    [Fact]
    public void EmbeddedPayload_RejectsTraversalAndExtractsSafeEntries()
    {
        using var safe = ZipWith(("payload/file.txt", "ok"));
        using var unsafeZip = ZipWith(("../outside.txt", "bad"));
        var root = Directory.CreateTempSubdirectory("savannaz-lion-test-");
        try
        {
            EmbeddedPayload.Extract(safe, root.FullName);
            Assert.Equal("ok", File.ReadAllText(Path.Combine(root.FullName, "payload", "file.txt")));
            Assert.Throws<InvalidDataException>(() => EmbeddedPayload.Extract(unsafeZip, root.FullName));
        }
        finally { root.Delete(recursive: true); }
    }

    [Fact]
    public void WorkerArguments_NeverContainSecrets()
    {
        var plan = LionPlanFactory.Create(
            InstallMode.Custom,
            secrets: new Dictionary<string, string> { ["databasePassword"] = "never-on-command-line" });

        var start = LionWorker.CreateStartInfo("worker.ps1", "C:\\payload", plan);

        Assert.True(start.RedirectStandardInput);
        Assert.DoesNotContain("never-on-command-line", start.Arguments);
        Assert.DoesNotContain("databasePassword", start.Arguments);
    }

    [Fact]
    public async Task WorkerProcess_DecodesUtf8PortugueseWithoutMojibake()
    {
        var scriptPath = Path.Combine(Path.GetTempPath(), $"savannaz-utf8-{Guid.NewGuid():N}.ps1");
        await File.WriteAllTextAsync(
            scriptPath,
            "param([string]$BundleRoot, [string]$Action)\n" +
            "$utf8 = New-Object System.Text.UTF8Encoding($false)\n" +
            "[Console]::OutputEncoding = $utf8\n" +
            "[Console]::Out.WriteLine('Não foi possível validar a configuração.')\n",
            new UTF8Encoding(encoderShouldEmitUTF8Identifier: true));
        try
        {
            var plan = LionPlanFactory.Create(InstallMode.Express);
            using var process = new Process { StartInfo = LionWorker.CreateStartInfo(scriptPath, Path.GetTempPath(), plan) };

            process.Start();
            process.StandardInput.Close();
            var output = await process.StandardOutput.ReadToEndAsync();
            await process.WaitForExitAsync();

            Assert.Equal(0, process.ExitCode);
            Assert.Contains("Não foi possível validar a configuração.", output, StringComparison.Ordinal);
            Assert.DoesNotContain("NÃ", output, StringComparison.Ordinal);
        }
        finally
        {
            File.Delete(scriptPath);
        }
    }

    [Fact]
    public void ExtractedWorker_IsPowerShellFiveCompatibleUtf8()
    {
        var path = EmbeddedPayload.ExtractWorker(typeof(LionPlanFactory).Assembly);
        try
        {
            var bytes = File.ReadAllBytes(path);

            Assert.True(bytes.Length >= 3);
            Assert.Equal(new byte[] { 0xEF, 0xBB, 0xBF }, bytes[..3]);
        }
        finally
        {
            Directory.Delete(Path.GetDirectoryName(path)!, recursive: true);
        }
    }

    [Fact]
    public async Task ExtractedWorker_ReportsPortugueseDiagnosticsWithoutMojibake()
    {
        var path = EmbeddedPayload.ExtractWorker(typeof(LionPlanFactory).Assembly);
        try
        {
            var plan = LionPlanFactory.Create(InstallMode.Express);
            using var process = new Process { StartInfo = LionWorker.CreateStartInfo(path, Path.GetTempPath(), plan) };

            process.Start();
            process.StandardInput.Close();
            var error = await process.StandardError.ReadToEndAsync();
            await process.WaitForExitAsync();

            Assert.NotEqual(0, process.ExitCode);
            Assert.Contains("Configuração protegida ausente.", error, StringComparison.Ordinal);
            Assert.DoesNotContain("ConfiguraÃ", error, StringComparison.Ordinal);
        }
        finally
        {
            Directory.Delete(Path.GetDirectoryName(path)!, recursive: true);
        }
    }

    [Fact]
    public void App_UsesCoordinatorAndKeepsSuccessfulShellOpenForCompletionActions()
    {
        var source = File.ReadAllText(SourceFile("App.xaml.cs"));

        Assert.Contains("LionInstallCoordinator", source);
        Assert.Contains("RetrySummaryRequested", source);
        Assert.Contains("ApplyInstallationOutcome", source);
        Assert.DoesNotContain("if (result.Succeeded) shell.Close()", source, StringComparison.Ordinal);
    }

    private static MemoryStream ZipWith(params (string Name, string Contents)[] entries)
    {
        var stream = new MemoryStream();
        using (var archive = new ZipArchive(stream, ZipArchiveMode.Create, leaveOpen: true))
        {
            foreach (var (name, contents) in entries)
            {
                var entry = archive.CreateEntry(name);
                using var writer = new StreamWriter(entry.Open());
                writer.Write(contents);
            }
        }
        stream.Position = 0;
        return stream;
    }

    private static string SourceFile(string relative)
    {
        var directory = new DirectoryInfo(AppContext.BaseDirectory);
        while (directory is not null && directory.Name != "installers") directory = directory.Parent;
        if (directory is null) throw new DirectoryNotFoundException("Diretório installers não encontrado.");
        return Path.Combine(directory.FullName, "src", "Savannaz.Lion.Setup", relative);
    }
}
