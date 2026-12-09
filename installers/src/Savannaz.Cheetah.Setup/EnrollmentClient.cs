using System.Net;
using System.Net.Http;
using System.Net.Http.Json;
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
        CancellationToken cancellationToken)
    {
        using var handler = new HttpClientHandler { AllowAutoRedirect = false };
        using var client = new HttpClient(handler) { Timeout = TimeSpan.FromSeconds(30) };
        var endpoint = new Uri($"{descriptor.ControlRoomUrl}/agents/enrollment/redeem", UriKind.Absolute);
        using var response = await client.PostAsJsonAsync(
            endpoint,
            new { grant = descriptor.EnrollmentGrant, port },
            cancellationToken);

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
}
