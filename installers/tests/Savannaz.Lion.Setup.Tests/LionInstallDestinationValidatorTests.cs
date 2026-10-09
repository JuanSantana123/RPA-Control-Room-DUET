using System.IO;
using Savannaz.Lion.Setup;

namespace Savannaz.Lion.Setup.Tests;

public sealed class LionInstallDestinationValidatorTests
{
    private const long RequiredBytes = 1_000_000_000;

    [Theory]
    [InlineData(@"C:\Program Files\Savannaz\Lion")]
    [InlineData(@"C:\Aplicações SAVANNAZ\Lion novo")]
    [InlineData(@"C:\Destino ainda inexistente\Savannaz\Lion")]
    public void Validate_AcceptsSafeFixedDriveDestinations(string path)
    {
        var result = LionInstallDestinationValidator.Validate(path, RequiredBytes, ValidProbe);

        Assert.True(result.Succeeded, result.Message);
        Assert.Equal(Path.GetFullPath(path).TrimEnd(Path.DirectorySeparatorChar), result.NormalizedPath);
        Assert.Equal(2_000_000_000, result.AvailableBytes);
    }

    [Theory]
    [InlineData("relative\\Lion")]
    [InlineData(@"C:\")]
    public void Validate_RejectsRelativePathsAndDriveRoots(string path)
    {
        var result = LionInstallDestinationValidator.Validate(path, RequiredBytes, ValidProbe);

        Assert.False(result.Succeeded);
    }

    [Theory]
    [InlineData(DriveType.Network)]
    [InlineData(DriveType.Removable)]
    public void Validate_RejectsNonFixedVolumes(DriveType driveType)
    {
        var result = LionInstallDestinationValidator.Validate(
            @"C:\Savannaz\Lion",
            RequiredBytes,
            path => new(path, driveType, 2_000_000_000, true));

        Assert.False(result.Succeeded);
        Assert.Contains("disco local", result.Message, StringComparison.OrdinalIgnoreCase);
    }

    [Fact]
    public void Validate_RejectsInsufficientSpace()
    {
        var result = LionInstallDestinationValidator.Validate(
            @"C:\Savannaz\Lion",
            RequiredBytes,
            path => new(path, DriveType.Fixed, RequiredBytes - 1, true));

        Assert.False(result.Succeeded);
        Assert.Contains("espaço", result.Message, StringComparison.OrdinalIgnoreCase);
    }

    [Fact]
    public void Validate_RejectsDeniedWrites()
    {
        var result = LionInstallDestinationValidator.Validate(
            @"C:\Savannaz\Lion",
            RequiredBytes,
            path => new(path, DriveType.Fixed, 2_000_000_000, false));

        Assert.False(result.Succeeded);
        Assert.Contains("gravação", result.Message, StringComparison.OrdinalIgnoreCase);
    }

    [Fact]
    public void Validate_RejectsTemporaryLocations()
    {
        var path = Path.Combine(Path.GetTempPath(), "Savannaz", "Lion");

        var result = LionInstallDestinationValidator.Validate(path, RequiredBytes, ValidProbe);

        Assert.False(result.Succeeded);
        Assert.Contains("temporária", result.Message, StringComparison.OrdinalIgnoreCase);
    }

    private static InstallDestinationProbe ValidProbe(string path) =>
        new(path, DriveType.Fixed, 2_000_000_000, true);
}
