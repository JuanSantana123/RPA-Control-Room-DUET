using Savannaz.Installer.Core;
using Savannaz.Cheetah.Setup;

namespace Savannaz.Cheetah.Setup.Tests;

public sealed class CheetahSetupTests
{
    [Theory]
    [InlineData("https://lion.example.local")]
    [InlineData("http://localhost:9000")]
    public void Plan_AcceptsSecureControlRoomUrls(string url)
    {
        var plan = CheetahPlanFactory.Create(url, "Runner Financeiro", "enrollment-token-with-entropy");
        Assert.True(CheetahPlanFactory.Validate(plan, _ => false).IsValid);
    }

    [Theory]
    [InlineData("http://remote.example.local")]
    [InlineData("https://user:password@example.local")]
    [InlineData("https://example.local/path?token=secret")]
    public void Plan_BlocksUnsafeControlRoomUrls(string url)
    {
        var plan = CheetahPlanFactory.Create(url, "Runner", "enrollment-token-with-entropy");
        Assert.False(CheetahPlanFactory.Validate(plan, _ => false).IsValid);
    }

    [Fact]
    public void EnrollmentToken_IsSecretAndNeverPartOfWorkerArguments()
    {
        const string token = "enrollment-token-with-entropy";
        var plan = CheetahPlanFactory.Create("https://lion.example", "Runner", token);
        var start = CheetahWorker.CreateStartInfo("worker.ps1", "C:\\payload", plan);

        Assert.DoesNotContain(token, plan.Options.Values);
        Assert.Equal(token, plan.Secrets["enrollmentToken"]);
        Assert.True(start.RedirectStandardInput);
        Assert.DoesNotContain(token, start.Arguments);
        Assert.DoesNotContain("enrollmentToken", start.Arguments);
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
    public void InvalidPortAndShortTokenAreRejected()
    {
        var badPort = CheetahPlanFactory.Create("https://lion.example", "Runner", "enrollment-token-with-entropy", 80);
        var shortToken = CheetahPlanFactory.Create("https://lion.example", "Runner", "short", 8000);

        Assert.False(CheetahPlanFactory.Validate(badPort, _ => false).IsValid);
        Assert.False(CheetahPlanFactory.Validate(shortToken, _ => false).IsValid);
    }
}
