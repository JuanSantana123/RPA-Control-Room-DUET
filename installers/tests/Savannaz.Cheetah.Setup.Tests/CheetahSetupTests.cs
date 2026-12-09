using System.IO;
using System.Text;
using Savannaz.Installer.Core;
using Savannaz.Installer.UI;
using Savannaz.Cheetah.Setup;

namespace Savannaz.Cheetah.Setup.Tests;

public sealed class CheetahSetupTests
{
    [Fact]
    public void PersonalizationVerification_StopsBeforeUiAndRedactsGrant()
    {
        var output = new StringWriter();
        var loaderCalled = false;
        var result = PersonalizationVerification.TryHandle(
            new[] { "--verify-personalization" },
            () =>
            {
                loaderCalled = true;
                return BootstrapDescriptor.Parse("""
                    {"control_room_url":"http://Hudson:9000","agent_id":"AGENT-VERIFY","runner_name":"Runner Verify","enrollment_grant":"ceg_verification-grant-with-enough-entropy"}
                    """);
            },
            output);

        Assert.Equal(0, result);
        Assert.True(loaderCalled);
        Assert.Contains("personalization-valid", output.ToString(), StringComparison.Ordinal);
        Assert.DoesNotContain("ceg_verification", output.ToString(), StringComparison.Ordinal);
    }

    [Fact]
    public void PersonalizationVerification_ReturnsNonZeroForInvalidDescriptor()
    {
        var output = new StringWriter();
        var result = PersonalizationVerification.TryHandle(
            new[] { "--verify-personalization" },
            () => throw new InvalidDataException("secret-detail"),
            output);

        Assert.NotNull(result);
        Assert.NotEqual(0, result);
        Assert.DoesNotContain("secret-detail", output.ToString(), StringComparison.Ordinal);
    }

    [Fact]
    public void PersonalizationVerification_IgnoresNormalStartup()
    {
        var loaderCalled = false;
        var result = PersonalizationVerification.TryHandle(
            Array.Empty<string>(),
            () =>
            {
                loaderCalled = true;
                throw new InvalidOperationException();
            },
            TextWriter.Null);

        Assert.Null(result);
        Assert.False(loaderCalled);
    }

    [Theory]
    [InlineData("http://Hudson:9000")]
    [InlineData("http://localhost:9000")]
    [InlineData("http://127.0.0.1:9000")]
    [InlineData("http://10.20.30.40:9000")]
    [InlineData("http://172.16.10.20:9000")]
    [InlineData("http://192.168.1.50:9000")]
    [InlineData("http://[fd00::10]:9000")]
    [InlineData("https://lion.example.com:9443")]
    public void ControlRoomUrl_AcceptsHttpsOrTrustedLanOrigins(string value)
    {
        Assert.True(UrlValidator.ControlRoom(value).IsValid);
    }

    [Theory]
    [InlineData("http://example.com:9000")]
    [InlineData("http://8.8.8.8:9000")]
    [InlineData("http://0.0.0.0:9000")]
    [InlineData("http://192.0.2.10:9000")]
    [InlineData("http://lion.empresa.local:9000")]
    [InlineData("http://Hudson.:9000")]
    [InlineData("http://-hudson:9000")]
    [InlineData("http://user:password@Hudson:9000")]
    [InlineData("http://Hudson:9000/api")]
    [InlineData("http://Hudson:9000?source=installer")]
    [InlineData("http://Hudson:9000#fragment")]
    public void ControlRoomUrl_RejectsPublicOrAmbiguousHttpOrigins(string value)
    {
        Assert.False(UrlValidator.ControlRoom(value).IsValid);
    }

    [Fact]
    public void Descriptor_ParsesPersonalizedOneTimeGrantWithoutPermanentToken()
    {
        var descriptor = BootstrapDescriptor.Parse("""
            {"control_room_url":"https://lion.example.local","agent_id":"AGENT-ONE","runner_name":"Runner Financeiro","enrollment_grant":"ceg_one-time-grant-with-enough-entropy"}
            """);

        Assert.Equal("AGENT-ONE", descriptor.AgentId);
        Assert.DoesNotContain("agent_token", descriptor.ToString(), StringComparison.OrdinalIgnoreCase);
    }

    [Fact]
    public void Descriptor_LoadsPersonalizedOverlayFromPrecompiledHost()
    {
        var executable = Path.Combine(Path.GetTempPath(), $"cheetah-template-{Guid.NewGuid():N}.exe");
        try
        {
            var json = Encoding.UTF8.GetBytes("""
                {"control_room_url":"https://lion.example.local","agent_id":"AGENT-OVERLAY","runner_name":"Runner Overlay","enrollment_grant":"ceg_overlay-grant-with-enough-entropy"}
                """);
            using (var stream = File.Create(executable))
            using (var writer = new BinaryWriter(stream, Encoding.UTF8, leaveOpen: false))
            {
                writer.Write(new byte[] { (byte)'M', (byte)'Z', 0, 1 });
                writer.Write(json);
                writer.Write(json.Length);
                writer.Write(Encoding.ASCII.GetBytes(BootstrapDescriptor.OverlayMagic));
            }

            var descriptor = BootstrapDescriptor.LoadFromExecutable(executable);

            Assert.Equal("AGENT-OVERLAY", descriptor.AgentId);
            Assert.Equal("Runner Overlay", descriptor.RunnerName);
        }
        finally
        {
            File.Delete(executable);
        }
    }

    [Fact]
    public void Experience_HasExpressDefaultAndOnlyPathsAreEditableInCustomMode()
    {
        var descriptor = BootstrapDescriptor.Parse("""
            {"control_room_url":"https://lion.example.local","agent_id":"AGENT-ONE","runner_name":"Runner Financeiro","enrollment_grant":"ceg_one-time-grant-with-enough-entropy"}
            """);
        var viewModel = CheetahPlanFactory.CreateExperience(descriptor, _ => true);

        Assert.Equal(InstallMode.Express, viewModel.SelectedMode);
        var editableCustom = viewModel.Steps
            .Where(step => step.Scope == InstallerStepScope.Custom)
            .SelectMany(step => step.Fields)
            .Where(field => field.Presentation != InstallerFieldPresentation.ReadOnly)
            .Select(field => field.Key)
            .ToArray();
        Assert.Equal(new[] { "installPath", "rpaDirectory" }, editableCustom);
        Assert.DoesNotContain(viewModel.Steps.SelectMany(step => step.Fields), field =>
            (field.Key is "controlRoomUrl" or "runnerName" or "port") &&
            field.Presentation != InstallerFieldPresentation.ReadOnly);
        Assert.DoesNotContain(viewModel.Steps.SelectMany(step => step.Fields), field =>
            field.Key is "enrollmentToken" or "agentToken");
    }

    [Fact]
    public void PortAllocator_SelectsTheFirstAvailablePort()
    {
        Assert.Equal(8002, CheetahPlanFactory.FindAvailablePort(port => port >= 8002));
    }

    [Fact]
    public void RedeemedBootstrapPort_IsTheSingleSourceOfTruthForTheInstallPlan()
    {
        var descriptor = BootstrapDescriptor.Parse("""
            {"control_room_url":"https://lion.example.local","agent_id":"AGENT-ONE","runner_name":"Runner Financeiro","enrollment_grant":"ceg_one-time-grant-with-enough-entropy"}
            """);
        var viewModel = CheetahPlanFactory.CreateExperience(descriptor, _ => true);
        var bootstrap = new EnrollmentBootstrap(
            "AGENT-ONE", "permanent-token-with-enough-entropy", "https://lion.example.local",
            8123, @"C:\ProgramData\Savannaz\Cheetah\robots", null, null);

        var plan = CheetahPlanFactory.FromViewModel(viewModel, descriptor, bootstrap);

        Assert.Equal("8123", plan.Options["port"]);
    }

    [Fact]
    public void ServicePlan_InstallsRuntimeProviderAndServiceInOrder()
    {
        Assert.Equal(
            new[] { "runtime", "credential-provider", "service", "health" },
            CheetahServicePlan.StepIds);
    }

    [Fact]
    public void ArtifactName_IsDeterministic()
    {
        Assert.Equal("SAVANNAZ-Cheetah-Setup-2.4.1-win-x64.exe", CheetahArtifactNaming.ForVersion("2.4.1"));
    }

    [Fact]
    public void EmbeddedUninstaller_ExtractsAsAWindowsExecutable()
    {
        var destination = Path.Combine(Path.GetTempPath(), "Savannaz", "CheetahUninstallerTest", Guid.NewGuid().ToString("N"));
        try
        {
            var path = EmbeddedPayload.ExtractUninstaller(typeof(CheetahPlanFactory).Assembly, destination);
            var bytes = File.ReadAllBytes(path);

            Assert.True(bytes.Length > 100_000);
            Assert.Equal((byte)'M', bytes[0]);
            Assert.Equal((byte)'Z', bytes[1]);
        }
        finally
        {
            if (Directory.Exists(destination)) Directory.Delete(destination, recursive: true);
        }
    }
}
