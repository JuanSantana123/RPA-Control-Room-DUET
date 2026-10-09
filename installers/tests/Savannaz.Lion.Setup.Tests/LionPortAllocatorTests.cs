using Savannaz.Lion.Setup;

namespace Savannaz.Lion.Setup.Tests;

public sealed class LionPortAllocatorTests
{
    [Fact]
    public void Resolve_UsesPreferredPortsWhenAvailable()
    {
        var result = LionPortAllocator.Resolve(_ => true);

        Assert.True(result.Succeeded);
        Assert.NotNull(result.Resolution);
        Assert.Equal(new PortSelection(9000, 9000), result.Resolution.Http);
        Assert.Equal(new PortSelection(5432, 5432), result.Resolution.Database);
    }

    [Fact]
    public void Resolve_SelectsNextAvailablePortsWithoutCollision()
    {
        var unavailable = new HashSet<int> { 9000, 5432, 5433 };

        var result = LionPortAllocator.Resolve(port => !unavailable.Contains(port));

        Assert.True(result.Succeeded);
        Assert.Equal(new PortSelection(9000, 9001), result.Resolution!.Http);
        Assert.Equal(new PortSelection(5432, 5434), result.Resolution.Database);
    }

    [Fact]
    public void Resolve_FailsWhenEitherRangeIsExhausted()
    {
        var result = LionPortAllocator.Resolve(port => port < 9000 || port > 9099);

        Assert.False(result.Succeeded);
        Assert.Null(result.Resolution);
        Assert.Contains("Lion", result.Error, StringComparison.OrdinalIgnoreCase);
    }

    [Fact]
    public void CreateExpress_UsesResolvedEffectivePorts()
    {
        var (plan, ports) = LionPlanFactory.CreateExpressResolved(
            port => port is not 9000 and not 5432);

        Assert.Equal("9001", plan.Options["httpPort"]);
        Assert.Equal("5433", plan.Options["databasePort"]);
        Assert.True(ports.Http.Changed);
        Assert.True(ports.Database.Changed);
    }
}
