namespace Savannaz.Lion.Setup;

public sealed record PortSelection(int PreferredPort, int EffectivePort)
{
    public bool Changed => PreferredPort != EffectivePort;
}

public sealed record LionPortResolution(PortSelection Http, PortSelection Database);

public sealed record PortResolutionResult(bool Succeeded, LionPortResolution? Resolution, string Error);

public static class LionPortAllocator
{
    public static PortResolutionResult Resolve(Func<int, bool> isPortAvailable)
    {
        ArgumentNullException.ThrowIfNull(isPortAvailable);

        var http = FirstAvailable(9000, 9099, isPortAvailable);
        if (http is null)
            return new(false, null, "Nenhuma porta disponível para o SAVANNAZ Lion entre 9000 e 9099.");

        var database = FirstAvailable(5432, 5531, port => port != http && isPortAvailable(port));
        if (database is null)
            return new(false, null, "Nenhuma porta disponível para o PostgreSQL entre 5432 e 5531.");

        return new(
            true,
            new LionPortResolution(new PortSelection(9000, http.Value), new PortSelection(5432, database.Value)),
            string.Empty);
    }

    private static int? FirstAvailable(int start, int end, Func<int, bool> isAvailable)
    {
        for (var port = start; port <= end; port++)
            if (isAvailable(port)) return port;
        return null;
    }
}
