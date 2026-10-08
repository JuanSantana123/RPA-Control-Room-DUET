using System.Net;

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
        if (!string.IsNullOrEmpty(uri.UserInfo))
            return ValidationResult.Failure("A URL não pode conter credenciais.");
        if (!string.IsNullOrEmpty(uri.Query) || !string.IsNullOrEmpty(uri.Fragment))
            return ValidationResult.Failure("A URL não pode conter query ou fragmento.");

        var localHttp = uri.Scheme == Uri.UriSchemeHttp &&
            (uri.IsLoopback || uri.Host.Equals("localhost", StringComparison.OrdinalIgnoreCase) ||
             IPAddress.TryParse(uri.Host, out var address) && IPAddress.IsLoopback(address));
        if (uri.Scheme != Uri.UriSchemeHttps && !localHttp)
            return ValidationResult.Failure("Use HTTPS; HTTP é permitido somente no computador local.");

        return ValidationResult.Success;
    }
}
