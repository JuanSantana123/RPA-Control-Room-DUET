using System.IO;
using System.Net;
using System.Net.NetworkInformation;
using System.Net.Sockets;
using System.Security.Cryptography;
using System.Security.Cryptography.X509Certificates;
using System.Text;

namespace Savannaz.Lion.Setup;

/// <summary>
/// Certificado HTTPS do SAVANNAZ Lion.
///
/// Modo automático: gera um certificado autoassinado (folha, CA:FALSE) na
/// primeira instalação e o reaproveita em reparos e atualizações. Trocar o
/// certificado muda a impressão digital fixada pelos Devices, por isso ele
/// nunca é regenerado silenciosamente.
///
/// Modo empresa: importa um .pfx (por exemplo emitido pela CA do AD). A senha
/// do .pfx é usada somente em memória e nunca vai para linha de comando,
/// arquivo ou log.
/// </summary>
public sealed record LionTlsMaterial(string CertificatePem, string PrivateKeyPem, string Source, string Sha256, bool SelfSigned)
{
    public const string AutomaticMode = "automatic";
    public const string CompanyMode = "company";
    public const string CertificateFileName = "lion.crt";
    public const string PrivateKeyFileName = "lion.key";

    public static string DefaultDirectory => Path.Combine(
        Environment.GetFolderPath(Environment.SpecialFolder.CommonApplicationData),
        "Savannaz", "Lion", "config", "tls");

    public static bool IsCompanyMode(string? value) =>
        value?.Equals(CompanyMode, StringComparison.OrdinalIgnoreCase) == true ||
        value?.StartsWith("Certificado da empresa", StringComparison.OrdinalIgnoreCase) == true;

    public static LionTlsMaterial Prepare(
        string? mode,
        string? pfxPath,
        string? pfxPassword,
        string? directory = null,
        Func<DateTimeOffset>? clock = null)
    {
        var now = (clock ?? (() => DateTimeOffset.UtcNow))();
        if (IsCompanyMode(mode))
            return FromPfx(pfxPath ?? string.Empty, pfxPassword ?? string.Empty, now);
        var existing = TryLoadExisting(directory ?? DefaultDirectory, now);
        return existing ?? GenerateSelfSigned(Dns.GetHostName(), now);
    }

    public static LionTlsMaterial? TryLoadExisting(string directory, DateTimeOffset now)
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
            return new(certificatePem, keyPem, "preserved", Sha256Of(certificate), IsSelfSigned(certificate));
        }
        catch (Exception error) when (error is CryptographicException or IOException or UnauthorizedAccessException or ArgumentException)
        {
            return null;
        }
    }

    public static LionTlsMaterial GenerateSelfSigned(string hostName, DateTimeOffset now)
    {
        using var key = ECDsa.Create(ECCurve.NamedCurves.nistP256);
        var name = string.IsNullOrWhiteSpace(hostName) ? "localhost" : hostName.Trim();
        var request = new CertificateRequest($"CN=SAVANNAZ Lion ({name})", key, HashAlgorithmName.SHA256);
        request.CertificateExtensions.Add(new X509BasicConstraintsExtension(false, false, 0, true));
        request.CertificateExtensions.Add(new X509KeyUsageExtension(X509KeyUsageFlags.DigitalSignature, true));
        request.CertificateExtensions.Add(new X509EnhancedKeyUsageExtension(
            new OidCollection { new Oid("1.3.6.1.5.5.7.3.1") }, false));
        request.CertificateExtensions.Add(new X509SubjectKeyIdentifierExtension(request.PublicKey, false));
        request.CertificateExtensions.Add(BuildSubjectAlternativeNames(name));
        // Âncora local, não CA pública: o limite de 398 dias dos navegadores
        // não se aplica e a troca forçaria reinstalar todos os Devices.
        using var certificate = request.CreateSelfSigned(now.AddDays(-1), now.AddYears(10));
        return new(
            certificate.ExportCertificatePem() + "\n",
            key.ExportPkcs8PrivateKeyPem() + "\n",
            "generated",
            Sha256Of(certificate),
            SelfSigned: true);
    }

    public static LionTlsMaterial FromPfx(string pfxPath, string password, DateTimeOffset now)
    {
        if (string.IsNullOrWhiteSpace(pfxPath) || !File.Exists(pfxPath))
            throw new LionTlsException("Selecione o arquivo .pfx do certificado da empresa.");
        var collection = new X509Certificate2Collection();
        try
        {
            collection.Import(pfxPath, password, X509KeyStorageFlags.Exportable | X509KeyStorageFlags.EphemeralKeySet);
        }
        catch (CryptographicException)
        {
            throw new LionTlsException("Não foi possível abrir o .pfx. Confira o arquivo e a senha.");
        }
        try
        {
            var leaf = collection.FirstOrDefault(item => item.HasPrivateKey)
                ?? throw new LionTlsException("O .pfx não contém a chave privada do certificado.");
            if (leaf.NotAfter.ToUniversalTime() <= now.UtcDateTime || leaf.NotBefore.ToUniversalTime() > now.UtcDateTime)
                throw new LionTlsException("O certificado do .pfx está fora do período de validade.");
            if (!AllowsServerAuthentication(leaf))
                throw new LionTlsException("O certificado do .pfx não permite autenticação de servidor (TLS).");
            var chain = new StringBuilder(leaf.ExportCertificatePem()).Append('\n');
            foreach (var item in collection)
            {
                if (ReferenceEquals(item, leaf) || item.SubjectName.RawData.AsSpan().SequenceEqual(item.IssuerName.RawData)) continue;
                chain.Append(item.ExportCertificatePem()).Append('\n');
            }
            return new(chain.ToString(), ExportPrivateKeyPem(leaf), "company", Sha256Of(leaf), IsSelfSigned(leaf));
        }
        finally
        {
            foreach (var item in collection) item.Dispose();
        }
    }

    public static string Sha256Of(X509Certificate2 certificate) =>
        Convert.ToHexString(SHA256.HashData(certificate.RawData)).ToLowerInvariant();

    private static bool IsSelfSigned(X509Certificate2 certificate) =>
        certificate.SubjectName.RawData.AsSpan().SequenceEqual(certificate.IssuerName.RawData);

    private static bool AllowsServerAuthentication(X509Certificate2 certificate)
    {
        var usage = certificate.Extensions.OfType<X509EnhancedKeyUsageExtension>().FirstOrDefault();
        if (usage is null) return true;
        foreach (var oid in usage.EnhancedKeyUsages)
            if (oid.Value is "1.3.6.1.5.5.7.3.1" or "2.5.29.37.0") return true;
        return false;
    }

    private static string ExportPrivateKeyPem(X509Certificate2 certificate)
    {
        // Chaves CNG importadas de .pfx podem permitir somente exportação
        // cifrada. Exportamos cifrado com uma senha efêmera e reimportamos.
        var transient = Convert.ToBase64String(RandomNumberGenerator.GetBytes(32));
        var parameters = new PbeParameters(PbeEncryptionAlgorithm.Aes256Cbc, HashAlgorithmName.SHA256, 1);
        using var rsa = certificate.GetRSAPrivateKey();
        if (rsa is not null)
        {
            var encrypted = rsa.ExportEncryptedPkcs8PrivateKey(transient, parameters);
            using var copy = RSA.Create();
            copy.ImportEncryptedPkcs8PrivateKey(transient, encrypted, out _);
            return copy.ExportPkcs8PrivateKeyPem() + "\n";
        }
        using var ecdsa = certificate.GetECDsaPrivateKey();
        if (ecdsa is not null)
        {
            var encrypted = ecdsa.ExportEncryptedPkcs8PrivateKey(transient, parameters);
            using var copy = ECDsa.Create();
            copy.ImportEncryptedPkcs8PrivateKey(transient, encrypted, out _);
            return copy.ExportPkcs8PrivateKeyPem() + "\n";
        }
        throw new LionTlsException("O .pfx usa um tipo de chave não suportado. Use RSA ou ECDSA.");
    }

    private static X509Extension BuildSubjectAlternativeNames(string hostName)
    {
        var builder = new SubjectAlternativeNameBuilder();
        var names = new HashSet<string>(StringComparer.OrdinalIgnoreCase) { "localhost", hostName };
        try
        {
            var domain = IPGlobalProperties.GetIPGlobalProperties().DomainName;
            if (!string.IsNullOrWhiteSpace(domain)) names.Add($"{hostName}.{domain.Trim('.')}");
        }
        catch (NetworkInformationException) { }
        foreach (var name in names) builder.AddDnsName(name);

        var addresses = new HashSet<IPAddress> { IPAddress.Loopback, IPAddress.IPv6Loopback };
        try
        {
            foreach (var networkInterface in NetworkInterface.GetAllNetworkInterfaces())
            {
                if (networkInterface.OperationalStatus != OperationalStatus.Up) continue;
                foreach (var unicast in networkInterface.GetIPProperties().UnicastAddresses)
                    if (unicast.Address.AddressFamily == AddressFamily.InterNetwork && !IPAddress.IsLoopback(unicast.Address))
                        addresses.Add(unicast.Address);
            }
        }
        catch (NetworkInformationException) { }
        foreach (var address in addresses) builder.AddIpAddress(address);
        return builder.Build();
    }
}

public sealed class LionTlsException(string message) : Exception(message);
