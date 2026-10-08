using System.Collections.Immutable;

namespace Savannaz.Installer.Core;

public enum InstallerProduct { Lion, Cheetah }
public enum InstallMode { Express, Custom }

public sealed record InstallOption<T>(string Key, T Value, bool IsSecret = false);

public sealed record InstallPlan(
    InstallerProduct Product,
    InstallMode Mode,
    ImmutableDictionary<string, string> Options,
    ImmutableDictionary<string, string> Secrets)
{
    public static InstallPlan Create(
        InstallerProduct product,
        InstallMode mode,
        IReadOnlyDictionary<string, string>? options = null,
        IReadOnlyDictionary<string, string>? secrets = null) =>
        new(
            product,
            mode,
            (options ?? ImmutableDictionary<string, string>.Empty)
                .ToImmutableDictionary(StringComparer.OrdinalIgnoreCase),
            (secrets ?? ImmutableDictionary<string, string>.Empty)
                .ToImmutableDictionary(StringComparer.OrdinalIgnoreCase));
}
