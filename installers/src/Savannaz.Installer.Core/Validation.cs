using System.Net;
using System.Net.Sockets;

namespace Savannaz.Installer.Core;

public sealed record ValidationResult(bool IsValid, string Message)
{
    public static ValidationResult Success { get; } = new(true, string.Empty);
    public static ValidationResult Failure(string message) => new(false, message);
}

public static class PortValidator
{
    public static ValidationResult Validate(
        IEnumerable<int> ports,
        Func<int, bool> isOccupied)
    {
        var values = ports.ToArray();
        if (values.Any(port => port is < 1024 or > 65535))
            return ValidationResult.Failure("Use portas entre 1024 e 65535.");
        if (values.Distinct().Count() != values.Length)
            return ValidationResult.Failure("Cada serviço precisa usar uma porta diferente.");
        var occupied = values.FirstOrDefault(isOccupied);
        return occupied != 0
            ? ValidationResult.Failure($"A porta {occupied} já está em uso.")
            : ValidationResult.Success;
    }
}

public static class UrlValidator
{
    public static ValidationResult ControlRoom(string value)
    {
        if (!Uri.TryCreate(value, UriKind.Absolute, out var uri))
            return ValidationResult.Failure("Informe uma URL válida do Control Room.");
        if (uri.Scheme != Uri.UriSchemeHttp && uri.Scheme != Uri.UriSchemeHttps)
            return ValidationResult.Failure("Use uma URL HTTP ou HTTPS do Control Room.");
        if (!string.IsNullOrEmpty(uri.UserInfo))
            return ValidationResult.Failure("A URL não pode conter credenciais.");
        if (!string.IsNullOrEmpty(uri.Query) || !string.IsNullOrEmpty(uri.Fragment))
            return ValidationResult.Failure("A URL não pode conter query ou fragmento.");
        if (uri.AbsolutePath != "/")
            return ValidationResult.Failure("A URL deve apontar para a origem do Control Room.");
        if (uri.Port is < 1 or > 65535 || !IsValidHost(uri))
            return ValidationResult.Failure("Informe uma URL válida do Control Room.");

        var localHttp = uri.Scheme == Uri.UriSchemeHttp && IsTrustedLanHost(uri);
        if (uri.Scheme != Uri.UriSchemeHttps && !localHttp)
            return ValidationResult.Failure("Use HTTPS; HTTP é permitido somente na rede local confiável.");

        return ValidationResult.Success;
    }

    private static bool IsTrustedLanHost(Uri uri)
    {
        var host = NormalizeHost(uri);
        if (host.Equals("localhost", StringComparison.OrdinalIgnoreCase))
            return true;
        if (IPAddress.TryParse(host, out var address))
            return IsPrivateOrLoopback(address);
        return IsDnsLabel(host);
    }

    private static bool IsValidHost(Uri uri)
    {
        var host = NormalizeHost(uri);
        if (string.IsNullOrWhiteSpace(host) || uri.Host.EndsWith(".", StringComparison.Ordinal))
            return false;
        if (IPAddress.TryParse(host, out _))
            return true;
        return host.Split('.').All(IsDnsLabel);
    }

    private static string NormalizeHost(Uri uri) => uri.IdnHost.Trim('[', ']');

    private static bool IsDnsLabel(string value)
    {
        if (value.Length is < 1 or > 63 || !IsAsciiLetterOrDigit(value[0]) ||
            !IsAsciiLetterOrDigit(value[^1]))
            return false;
        return value.All(character => IsAsciiLetterOrDigit(character) || character == '-');
    }

    private static bool IsAsciiLetterOrDigit(char value) =>
        value is >= 'a' and <= 'z' or >= 'A' and <= 'Z' or >= '0' and <= '9';

    private static bool IsPrivateOrLoopback(IPAddress address)
    {
        if (address.IsIPv4MappedToIPv6)
            address = address.MapToIPv4();
        if (IPAddress.IsLoopback(address))
            return true;
        var bytes = address.GetAddressBytes();
        if (address.AddressFamily == AddressFamily.InterNetwork)
        {
            return bytes[0] == 10 ||
                   bytes[0] == 172 && bytes[1] is >= 16 and <= 31 ||
                   bytes[0] == 192 && bytes[1] == 168 ||
                   bytes[0] == 169 && bytes[1] == 254;
        }
        return address.AddressFamily == AddressFamily.InterNetworkV6 &&
               (address.IsIPv6LinkLocal || (bytes[0] & 0xfe) == 0xfc);
    }
}
