using System.IO;
using System.Security.Cryptography;
using System.Security.Cryptography.X509Certificates;
using System.Text;
using System.Text.Json;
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
                    {"control_room_url":"https://Hudson:9000","control_room_tls_sha256":"abababababababababababababababababababababababababababababababab","agent_id":"AGENT-VERIFY","runner_name":"Runner Verify","enrollment_grant":"ceg_verification-grant-with-enough-entropy"}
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
            {"control_room_url":"https://lion.example.local","control_room_tls_sha256":"abababababababababababababababababababababababababababababababab","agent_id":"AGENT-ONE","runner_name":"Runner Financeiro","enrollment_grant":"ceg_one-time-grant-with-enough-entropy"}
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
                {"control_room_url":"https://lion.example.local","control_room_tls_sha256":"abababababababababababababababababababababababababababababababab","agent_id":"AGENT-OVERLAY","runner_name":"Runner Overlay","enrollment_grant":"ceg_overlay-grant-with-enough-entropy"}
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
            {"control_room_url":"https://lion.example.local","control_room_tls_sha256":"abababababababababababababababababababababababababababababababab","agent_id":"AGENT-ONE","runner_name":"Runner Financeiro","enrollment_grant":"ceg_one-time-grant-with-enough-entropy"}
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

    [Theory]
    [InlineData("""{"control_room_url":"http://Hudson:9000","control_room_tls_sha256":"abababababababababababababababababababababababababababababababab","agent_id":"A","runner_name":"R","enrollment_grant":"ceg_one-time-grant-with-enough-entropy"}""")]
    [InlineData("""{"control_room_url":"https://Hudson:9000","agent_id":"A","runner_name":"R","enrollment_grant":"ceg_one-time-grant-with-enough-entropy"}""")]
    [InlineData("""{"control_room_url":"https://Hudson:9000","control_room_tls_sha256":"zz","agent_id":"A","runner_name":"R","enrollment_grant":"ceg_one-time-grant-with-enough-entropy"}""")]
    public void Descriptor_RequiresHttpsAndTheControlRoomCertificatePin(string json)
    {
        var error = Assert.Throws<InvalidDataException>(() => BootstrapDescriptor.Parse(json));
        Assert.DoesNotContain("ceg_", error.Message, StringComparison.Ordinal);
    }

    [Fact]
    public void Descriptor_NormalizesColonSeparatedPin()
    {
        var colon = string.Join(":", Enumerable.Repeat("AB", 32));
        var descriptor = BootstrapDescriptor.Parse($$"""
            {"control_room_url":"https://Hudson:9000","control_room_tls_sha256":"{{colon}}","agent_id":"A","runner_name":"R","enrollment_grant":"ceg_one-time-grant-with-enough-entropy"}
            """);
        Assert.Equal(string.Concat(Enumerable.Repeat("ab", 32)), descriptor.ControlRoomTlsSha256);
    }

    [Fact]
    public void EnrollmentPin_AcceptsOnlyTheExactCertificateAndMatchesThePythonFingerprint()
    {
        var expected = CheetahTlsMaterial.GenerateSelfSigned("pin-test", DateTimeOffset.UtcNow);
        var other = CheetahTlsMaterial.GenerateSelfSigned("pin-test", DateTimeOffset.UtcNow);
        using var certificate = X509Certificate2.CreateFromPem(expected.CertificatePem);
        using var impostor = X509Certificate2.CreateFromPem(other.CertificatePem);

        // Mesma regra de core/tls_pinning.py: SHA-256 do DER do primeiro
        // bloco PEM, hexadecimal minúsculo, sem separadores.
        var pem = expected.CertificatePem;
        var body = pem[(pem.IndexOf("-----BEGIN CERTIFICATE-----", StringComparison.Ordinal) + 27)..pem.IndexOf("-----END CERTIFICATE-----", StringComparison.Ordinal)];
        var python = Convert.ToHexString(SHA256.HashData(Convert.FromBase64String(body.Replace("\n", string.Empty).Replace("\r", string.Empty)))).ToLowerInvariant();

        Assert.Equal(python, expected.Sha256);
        Assert.True(EnrollmentClient.MatchesPin(certificate, expected.Sha256));
        Assert.False(EnrollmentClient.MatchesPin(impostor, expected.Sha256));
        Assert.False(EnrollmentClient.MatchesPin(null, expected.Sha256));
        using var handler = EnrollmentClient.CreatePinnedHandler(expected.Sha256);
        Assert.False(handler.AllowAutoRedirect);
        Assert.False(handler.UseProxy);
    }

    [Fact]
    public void DeviceCertificate_IsGeneratedOnceAndPreservedOnRepair()
    {
        var directory = Path.Combine(Path.GetTempPath(), "Savannaz", "CheetahTlsTest", Guid.NewGuid().ToString("N"));
        try
        {
            var first = CheetahTlsMaterial.Prepare(directory);
            Assert.Equal("generated", first.Source);
            using (var certificate = X509Certificate2.CreateFromPem(first.CertificatePem, first.PrivateKeyPem))
            {
                Assert.True(certificate.HasPrivateKey);
                Assert.Contains(certificate.Extensions.OfType<X509BasicConstraintsExtension>(), item => !item.CertificateAuthority);
            }
            Assert.DoesNotContain("PRIVATE KEY", first.ToString(), StringComparison.Ordinal);

            Directory.CreateDirectory(directory);
            File.WriteAllText(Path.Combine(directory, CheetahTlsMaterial.CertificateFileName), first.CertificatePem);
            File.WriteAllText(Path.Combine(directory, CheetahTlsMaterial.PrivateKeyFileName), first.PrivateKeyPem);
            var repaired = CheetahTlsMaterial.Prepare(directory);

            Assert.Equal("preserved", repaired.Source);
            Assert.Equal(first.Sha256, repaired.Sha256);
        }
        finally
        {
            if (Directory.Exists(directory)) Directory.Delete(directory, recursive: true);
        }
    }

    [Fact]
    public void WorkerRequest_CarriesDevicePinAndKeyOnlyOnStandardInput()
    {
        var descriptor = BootstrapDescriptor.Parse("""
            {"control_room_url":"https://lion.example.local","control_room_tls_sha256":"abababababababababababababababababababababababababababababababab","agent_id":"AGENT-ONE","runner_name":"Runner Financeiro","enrollment_grant":"ceg_one-time-grant-with-enough-entropy"}
            """);
        var viewModel = CheetahPlanFactory.CreateExperience(descriptor, _ => true);
        var bootstrap = new EnrollmentBootstrap(
            "AGENT-ONE", "permanent-token-with-enough-entropy", "https://lion.example.local", 8001, "C:\\RPA", null, null);
        var plan = CheetahPlanFactory.FromViewModel(viewModel, descriptor, bootstrap);
        var tls = CheetahTlsMaterial.GenerateSelfSigned("worker-test", DateTimeOffset.UtcNow);

        using var request = JsonDocument.Parse(CheetahWorker.BuildRequest(plan, tls));
        var startInfo = CheetahWorker.CreateStartInfo("worker.ps1", "payload", plan);

        Assert.Equal(string.Concat(Enumerable.Repeat("ab", 32)), request.RootElement.GetProperty("options").GetProperty("controlRoomTlsSha256").GetString());
        Assert.Equal(tls.Sha256, request.RootElement.GetProperty("tls").GetProperty("sha256").GetString());
        Assert.Contains("PRIVATE KEY", request.RootElement.GetProperty("tls").GetProperty("privateKeyPem").GetString());
        Assert.DoesNotContain("PRIVATE", startInfo.Arguments, StringComparison.Ordinal);
        Assert.True(CheetahPlanFactory.Validate(plan, _ => false).IsValid);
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
            {"control_room_url":"https://lion.example.local","control_room_tls_sha256":"abababababababababababababababababababababababababababababababab","agent_id":"AGENT-ONE","runner_name":"Runner Financeiro","enrollment_grant":"ceg_one-time-grant-with-enough-entropy"}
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
