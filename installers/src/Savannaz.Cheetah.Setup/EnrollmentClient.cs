using System.Net;
using System.Net.Http;
using System.Net.Http.Json;
using System.Security.Cryptography;
using System.Security.Cryptography.X509Certificates;
using System.Text.Json;
using System.Text.Json.Serialization;

namespace Savannaz.Cheetah.Setup;

public sealed record EnrollmentBootstrap(
    [property: JsonPropertyName("agent_id")] string AgentId,
    [property: JsonPropertyName("agent_token")] string AgentToken,
    [property: JsonPropertyName("control_room_url")] string ControlRoomUrl,
    [property: JsonPropertyName("port")] int Port,
    [property: JsonPropertyName("rpa_directory")] string RpaDirectory,
    [property: JsonPropertyName("execution_username")] string? ExecutionUsername,
    [property: JsonPropertyName("execution_domain")] string? ExecutionDomain);

internal sealed record EnrollmentResponse(
    [property: JsonPropertyName("status")] string Status,
    [property: JsonPropertyName("bootstrap")] EnrollmentBootstrap? Bootstrap);

public static class EnrollmentClient
{
    public static async Task<EnrollmentBootstrap> RedeemAsync(
        BootstrapDescriptor descriptor,
        int port,
        string deviceCertificateSha256,
        CancellationToken cancellationToken)
    {
        var pin = BootstrapDescriptor.NormalizeFingerprint(descriptor.ControlRoomTlsSha256)
            ?? throw new InvalidOperationException("Este instalador não traz a identidade HTTPS do Control Room. Gere um novo instalador.");
        using var handler = CreatePinnedHandler(pin);
        using var client = new HttpClient(handler) { Timeout = TimeSpan.FromSeconds(30) };
        var endpoint = new Uri($"{descriptor.ControlRoomUrl}/agents/enrollment/redeem", UriKind.Absolute);
        HttpResponseMessage response;
        try
        {
            response = await client.PostAsJsonAsync(
                endpoint,
                new { grant = descriptor.EnrollmentGrant, port, tls_cert_sha256 = deviceCertificateSha256 },
                cancellationToken);
        }
        catch (HttpRequestException error) when (error.InnerException is System.Security.Authentication.AuthenticationException)
        {
            throw new InvalidOperationException("O certificado HTTPS do Control Room não é o esperado por este instalador. Gere um novo instalador no Control Room.", error);
        }
        catch (HttpRequestException error)
        {
            throw new InvalidOperationException("Não foi possível conectar ao Control Room. Verifique a rede e tente novamente.", error);
        }
        using var _ = response;

        if (response.StatusCode != HttpStatusCode.OK)
            throw new InvalidOperationException("O vínculo deste instalador expirou ou já foi utilizado. Gere um novo instalador no Control Room.");

        EnrollmentResponse? payload;
        try
        {
            payload = await response.Content.ReadFromJsonAsync<EnrollmentResponse>(cancellationToken: cancellationToken);
        }
        catch (JsonException error)
        {
            throw new InvalidOperationException("O Control Room retornou uma resposta de vínculo inválida.", error);
        }

        if (payload?.Status != "success" || payload.Bootstrap is null ||
            payload.Bootstrap.AgentId != descriptor.AgentId ||
            payload.Bootstrap.Port != port ||
            string.IsNullOrWhiteSpace(payload.Bootstrap.AgentToken))
        {
            throw new InvalidOperationException("O Control Room não confirmou a identidade deste dispositivo.");
        }

        return payload.Bootstrap;
    }

    /// <summary>
    /// Aceita somente o certificado exato do Lion (SHA-256 do DER da folha).
    /// O nome do host não decide a confiança: o pin vem do vínculo assinado
    /// pelo próprio Control Room, sem depender de CA pública ou proxy.
    /// </summary>
    public static HttpClientHandler CreatePinnedHandler(string pin) => new()
    {
        AllowAutoRedirect = false,
        UseProxy = false,
        ServerCertificateCustomValidationCallback = (_, certificate, _, _) => MatchesPin(certificate, pin),
    };

    public static bool MatchesPin(X509Certificate2? certificate, string pin) =>
        certificate is not null &&
        CryptographicOperations.FixedTimeEquals(
            System.Text.Encoding.ASCII.GetBytes(Convert.ToHexString(SHA256.HashData(certificate.RawData)).ToLowerInvariant()),
            System.Text.Encoding.ASCII.GetBytes(pin));
}
