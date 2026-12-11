using System.IO;
using System.Net;
using System.Security.Cryptography;
using System.Security.Cryptography.X509Certificates;
using System.Text;

namespace Savannaz.Cheetah.Setup;

/// <summary>
/// Certificado HTTPS do SAVANNAZ Cheetah.
///
/// O Lion fixa a impressão digital deste certificado no resgate do vínculo.
/// Por isso ele é gerado uma única vez e reaproveitado em reparos e
/// atualizações: regenerá-lo deixaria o Device inalcançável sem um novo
/// vínculo. A chave privada vai ao worker somente pela entrada padrão.
/// </summary>
public sealed record CheetahTlsMaterial(string CertificatePem, string PrivateKeyPem, string Source, string Sha256)
{
    public const string CertificateFileName = "cheetah.crt";
    public const string PrivateKeyFileName = "cheetah.key";

    public static string DefaultDirectory => Path.Combine(
        Environment.GetFolderPath(Environment.SpecialFolder.CommonApplicationData),
        "Savannaz", "Cheetah", "tls");

    public static CheetahTlsMaterial Prepare(string? directory = null, Func<DateTimeOffset>? clock = null)
    {
        var now = (clock ?? (() => DateTimeOffset.UtcNow))();
        return TryLoadExisting(directory ?? DefaultDirectory, now) ?? GenerateSelfSigned(Dns.GetHostName(), now);
    }

    public static CheetahTlsMaterial? TryLoadExisting(string directory, DateTimeOffset now)
    {
        var certificatePath = Path.Combine(directory, CertificateFileName);
        var keyPath = Path.Combine(directory, PrivateKeyFileName);
        if (!File.Exists(certificatePath) || !File.Exists(keyPath)) return null;
        try
        {
            var certificatePem = File.ReadAllText(certificatePath, Encoding.ASCII);
            var keyPem = File.ReadAllText(keyPath, Encoding.ASCII);
            using var certificate = X509Certificate2.CreateFromPem(certificatePem, keyPem);
            if (!certificate.HasPrivateKey || certificate.NotAfter.ToUniversalTime() <= now.UtcDateTime) return null;
            return new(certificatePem, keyPem, "preserved", Sha256Of(certificate));
        }
        catch (Exception error) when (error is CryptographicException or IOException or UnauthorizedAccessException or ArgumentException)
        {
            return null;
        }
    }

    public static CheetahTlsMaterial GenerateSelfSigned(string hostName, DateTimeOffset now)
    {
        using var key = ECDsa.Create(ECCurve.NamedCurves.nistP256);
        var name = string.IsNullOrWhiteSpace(hostName) ? "localhost" : hostName.Trim();
        var request = new CertificateRequest($"CN=SAVANNAZ Cheetah ({name})", key, HashAlgorithmName.SHA256);
        request.CertificateExtensions.Add(new X509BasicConstraintsExtension(false, false, 0, true));
        request.CertificateExtensions.Add(new X509KeyUsageExtension(X509KeyUsageFlags.DigitalSignature, true));
        request.CertificateExtensions.Add(new X509EnhancedKeyUsageExtension(
            new OidCollection { new Oid("1.3.6.1.5.5.7.3.1") }, false));
        request.CertificateExtensions.Add(new X509SubjectKeyIdentifierExtension(request.PublicKey, false));
        var names = new SubjectAlternativeNameBuilder();
        names.AddDnsName("localhost");
        if (!name.Equals("localhost", StringComparison.OrdinalIgnoreCase)) names.AddDnsName(name);
        names.AddIpAddress(IPAddress.Loopback);
        names.AddIpAddress(IPAddress.IPv6Loopback);
        request.CertificateExtensions.Add(names.Build());
        // A confiança vem da impressão digital fixada pelo Lion, não de uma
        // cadeia pública; trocar o certificado exige um novo vínculo.
        using var certificate = request.CreateSelfSigned(now.AddDays(-1), now.AddYears(10));
        return new(
            certificate.ExportCertificatePem() + "\n",
            key.ExportPkcs8PrivateKeyPem() + "\n",
            "generated",
            Sha256Of(certificate));
    }

    public static string Sha256Of(X509Certificate2 certificate) =>
        Convert.ToHexString(SHA256.HashData(certificate.RawData)).ToLowerInvariant();

    public override string ToString() => $"CheetahTlsMaterial(Source={Source}, Sha256={Sha256}, PrivateKeyPem=<redacted>)";
}
