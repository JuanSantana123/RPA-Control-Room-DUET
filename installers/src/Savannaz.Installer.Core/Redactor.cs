using System.Text.RegularExpressions;

namespace Savannaz.Installer.Core;

public static partial class Redactor
{
    private const string Protected = "[PROTEGIDO]";

    public static string Sanitize(string? value, IEnumerable<string>? knownSecrets = null)
    {
        var sanitized = value ?? string.Empty;
        foreach (var secret in knownSecrets ?? Array.Empty<string>())
        {
            if (!string.IsNullOrWhiteSpace(secret))
                sanitized = sanitized.Replace(secret, Protected, StringComparison.Ordinal);
        }

        sanitized = SensitiveAssignment().Replace(sanitized, match => $"{match.Groups[1].Value}={Protected}");
        sanitized = ConnectionStringPassword().Replace(sanitized, $"${{1}}:{Protected}@");
        return sanitized;
    }

    [GeneratedRegex(@"(?i)\b(password|token|secret|key)\s*=\s*[^\s;]+")]
    private static partial Regex SensitiveAssignment();

    [GeneratedRegex(@":([^/@\s]+)@")]
    private static partial Regex ConnectionStringPassword();
}
