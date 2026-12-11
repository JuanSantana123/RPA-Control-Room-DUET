using System.IO;
using System.Reflection;
using System.Text;
using System.Text.Json;
using System.Text.Json.Serialization;
using Savannaz.Installer.Core;

namespace Savannaz.Cheetah.Setup;

public sealed record BootstrapDescriptor(
    [property: JsonPropertyName("control_room_url")] string ControlRoomUrl,
    [property: JsonPropertyName("agent_id")] string AgentId,
    [property: JsonPropertyName("runner_name")] string RunnerName,
    [property: JsonPropertyName("enrollment_grant")] string EnrollmentGrant,
    [property: JsonPropertyName("control_room_tls_sha256")] string? ControlRoomTlsSha256 = null)
{
    public const string OverlayMagic = "SAVANNAZ-CHEETAH-BOOTSTRAP-V1";
    private const int MaximumDescriptorBytes = 16 * 1024;

    public static BootstrapDescriptor Parse(string json)
    {
        BootstrapDescriptor? descriptor;
        try
        {
            descriptor = JsonSerializer.Deserialize<BootstrapDescriptor>(json);
        }
        catch (JsonException error)
        {
            throw new InvalidDataException("O vínculo personalizado do instalador está corrompido.", error);
        }

        if (descriptor is null ||
            string.IsNullOrWhiteSpace(descriptor.AgentId) ||
            string.IsNullOrWhiteSpace(descriptor.RunnerName) ||
            descriptor.EnrollmentGrant.Trim().Length < 32 ||
            !UrlValidator.ControlRoom(descriptor.ControlRoomUrl).IsValid)
        {
            throw new InvalidDataException("O vínculo personalizado do instalador é inválido.");
        }

        // O Lion só atende HTTPS. O instalador conversa apenas com o
        // certificado cuja impressão digital veio no próprio vínculo.
        var pin = NormalizeFingerprint(descriptor.ControlRoomTlsSha256);
        if (!descriptor.ControlRoomUrl.Trim().StartsWith("https://", StringComparison.OrdinalIgnoreCase) || pin is null)
        {
            throw new InvalidDataException("Este instalador foi gerado por um Control Room sem HTTPS. Gere um novo instalador no Control Room atualizado.");
        }

        return descriptor with
        {
            ControlRoomTlsSha256 = pin,
            ControlRoomUrl = descriptor.ControlRoomUrl.Trim().TrimEnd('/'),
            AgentId = descriptor.AgentId.Trim(),
            RunnerName = descriptor.RunnerName.Trim(),
            EnrollmentGrant = descriptor.EnrollmentGrant.Trim(),
        };
    }

    public static string? NormalizeFingerprint(string? value)
    {
        if (string.IsNullOrWhiteSpace(value)) return null;
        var normalized = value.Replace(":", string.Empty).Trim().ToLowerInvariant();
        return normalized.Length == 64 && normalized.All(Uri.IsHexDigit) ? normalized : null;
    }

    public static BootstrapDescriptor LoadFromAssembly(Assembly assembly)
    {
        var executable = Environment.ProcessPath;
        if (!string.IsNullOrWhiteSpace(executable))
        {
            var overlay = TryLoadFromExecutable(executable);
            if (overlay is not null) return overlay;
        }

        var resource = assembly.GetManifestResourceNames()
            .SingleOrDefault(name => name.EndsWith(".Embedded.Bootstrap.json", StringComparison.Ordinal));
        if (resource is null)
            throw new InvalidDataException("Este instalador não possui um vínculo Cheetah personalizado.");

        using var stream = assembly.GetManifestResourceStream(resource)
            ?? throw new InvalidDataException("Não foi possível abrir o vínculo personalizado.");
        using var reader = new StreamReader(stream);
        return Parse(reader.ReadToEnd());
    }

    public static BootstrapDescriptor LoadFromExecutable(string executablePath) =>
        TryLoadFromExecutable(executablePath)
        ?? throw new InvalidDataException("Este instalador não possui um vínculo Cheetah personalizado.");

    private static BootstrapDescriptor? TryLoadFromExecutable(string executablePath)
    {
        var magic = Encoding.ASCII.GetBytes(OverlayMagic);
        using var stream = new FileStream(
            executablePath,
            FileMode.Open,
            FileAccess.Read,
            FileShare.Read | FileShare.Delete);
        if (stream.Length < magic.Length + sizeof(int)) return null;

        stream.Seek(-magic.Length, SeekOrigin.End);
        var actualMagic = new byte[magic.Length];
        stream.ReadExactly(actualMagic);
        if (!actualMagic.SequenceEqual(magic)) return null;

        stream.Seek(-(magic.Length + sizeof(int)), SeekOrigin.End);
        using var reader = new BinaryReader(stream, Encoding.UTF8, leaveOpen: true);
        var descriptorLength = reader.ReadInt32();
        var descriptorStart = stream.Length - magic.Length - sizeof(int) - descriptorLength;
        if (descriptorLength <= 0 || descriptorLength > MaximumDescriptorBytes || descriptorStart < 0)
            throw new InvalidDataException("O vínculo personalizado do instalador está corrompido.");

        stream.Position = descriptorStart;
        var descriptor = reader.ReadBytes(descriptorLength);
        if (descriptor.Length != descriptorLength)
            throw new InvalidDataException("O vínculo personalizado do instalador está corrompido.");
        return Parse(Encoding.UTF8.GetString(descriptor));
    }

    public override string ToString() =>
        $"BootstrapDescriptor(ControlRoomUrl={ControlRoomUrl}, AgentId={AgentId}, RunnerName={RunnerName}, ControlRoomTlsSha256={ControlRoomTlsSha256}, EnrollmentGrant=<redacted>)";
}

public static class PersonalizationVerification
{
    private const string VerificationArgument = "--verify-personalization";

    public static int? TryHandle(
        string[] arguments,
        Func<BootstrapDescriptor> loadDescriptor,
        TextWriter output)
    {
        if (!arguments.Any(item => item.Equals(VerificationArgument, StringComparison.OrdinalIgnoreCase)))
            return null;

        try
        {
            _ = loadDescriptor();
            output.WriteLine("personalization-valid");
            return 0;
        }
        catch (Exception)
        {
            output.WriteLine("personalization-invalid");
            return 2;
        }
    }
}
