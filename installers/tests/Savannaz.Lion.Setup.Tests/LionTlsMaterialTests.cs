using System.IO;
using System.Security.Cryptography;
using System.Security.Cryptography.X509Certificates;
using Savannaz.Lion.Setup;

namespace Savannaz.Lion.Setup.Tests;

public sealed class LionTlsMaterialTests
{
    private static readonly DateTimeOffset Now = new(2026, 12, 11, 12, 0, 0, TimeSpan.Zero);

    [Fact]
    public void GenerateSelfSigned_CreatesServerLeafThatCannotIssueCertificates()
    {
        var material = LionTlsMaterial.GenerateSelfSigned("LION-SRV", Now);

        using var certificate = X509Certificate2.CreateFromPem(material.CertificatePem, material.PrivateKeyPem);
        Assert.True(certificate.HasPrivateKey);
        Assert.True(material.SelfSigned);
        Assert.Equal(LionTlsMaterial.Sha256Of(certificate), material.Sha256);
        Assert.Matches("^[0-9a-f]{64}$", material.Sha256);
        var constraints = certificate.Extensions.OfType<X509BasicConstraintsExtension>().Single();
        Assert.False(constraints.CertificateAuthority);
        Assert.Contains(
            certificate.Extensions.OfType<X509EnhancedKeyUsageExtension>().Single().EnhancedKeyUsages.Cast<Oid>(),
            oid => oid.Value == "1.3.6.1.5.5.7.3.1");
        var names = certificate.Extensions.OfType<X509SubjectAlternativeNameExtension>().Single();
        Assert.Contains("localhost", names.EnumerateDnsNames());
        Assert.Contains("LION-SRV", names.EnumerateDnsNames());
        Assert.Contains(System.Net.IPAddress.Loopback, names.EnumerateIPAddresses());
        Assert.StartsWith("-----BEGIN PRIVATE KEY-----", material.PrivateKeyPem);
    }

    [Fact]
    public void Prepare_PreservesExistingCertificateSoDevicePinsKeepWorking()
    {
        using var root = new TemporaryDirectory();
        var first = LionTlsMaterial.GenerateSelfSigned("LION-SRV", Now);
        File.WriteAllText(Path.Combine(root.Path, LionTlsMaterial.CertificateFileName), first.CertificatePem);
        File.WriteAllText(Path.Combine(root.Path, LionTlsMaterial.PrivateKeyFileName), first.PrivateKeyPem);

        var repaired = LionTlsMaterial.Prepare(LionTlsMaterial.AutomaticMode, null, null, root.Path, () => Now.AddDays(30));

        Assert.Equal("preserved", repaired.Source);
        Assert.Equal(first.Sha256, repaired.Sha256);
        Assert.True(repaired.SelfSigned);
    }

    [Fact]
    public void Prepare_GeneratesWhenExistingFilesAreDamaged()
    {
        using var root = new TemporaryDirectory();
        File.WriteAllText(Path.Combine(root.Path, LionTlsMaterial.CertificateFileName), "corrompido");
        File.WriteAllText(Path.Combine(root.Path, LionTlsMaterial.PrivateKeyFileName), "corrompido");

        var material = LionTlsMaterial.Prepare(LionTlsMaterial.AutomaticMode, null, null, root.Path, () => Now);

        Assert.Equal("generated", material.Source);
    }

    [Fact]
    public void FromPfx_ImportsCompanyCertificateWithoutKeepingPassword()
    {
        using var root = new TemporaryDirectory();
        using var issuerKey = RSA.Create(2048);
        var issuerRequest = new CertificateRequest("CN=Empresa Root CA", issuerKey, HashAlgorithmName.SHA256, RSASignaturePadding.Pkcs1);
        issuerRequest.CertificateExtensions.Add(new X509BasicConstraintsExtension(true, false, 0, true));
        using var issuer = issuerRequest.CreateSelfSigned(Now.AddDays(-10), Now.AddYears(5));
        using var leafKey = RSA.Create(2048);
        var leafRequest = new CertificateRequest("CN=lion.empresa.local", leafKey, HashAlgorithmName.SHA256, RSASignaturePadding.Pkcs1);
        leafRequest.CertificateExtensions.Add(new X509EnhancedKeyUsageExtension(new OidCollection { new Oid("1.3.6.1.5.5.7.3.1") }, false));
        using var leafPublic = leafRequest.Create(issuer, Now.AddDays(-1), Now.AddYears(1), new byte[] { 1, 2, 3, 4 });
        using var leaf = leafPublic.CopyWithPrivateKey(leafKey);
        var pfxPath = Path.Combine(root.Path, "lion.pfx");
        const string password = "Pfx!Senha-de-teste-123";
        File.WriteAllBytes(pfxPath, leaf.Export(X509ContentType.Pfx, password));

        var material = LionTlsMaterial.Prepare("Certificado da empresa (.pfx)", pfxPath, password, root.Path, () => Now);

        Assert.Equal("company", material.Source);
        Assert.False(material.SelfSigned);
        Assert.Equal(LionTlsMaterial.Sha256Of(leaf), material.Sha256);
        Assert.DoesNotContain(password, material.CertificatePem + material.PrivateKeyPem);
        using var roundTrip = X509Certificate2.CreateFromPem(material.CertificatePem, material.PrivateKeyPem);
        Assert.True(roundTrip.HasPrivateKey);
    }

    [Fact]
    public void FromPfx_RejectsWrongPasswordWithSafeMessage()
    {
        using var root = new TemporaryDirectory();
        var material = LionTlsMaterial.GenerateSelfSigned("LION-SRV", Now);
        using var certificate = X509Certificate2.CreateFromPem(material.CertificatePem, material.PrivateKeyPem);
        var pfxPath = Path.Combine(root.Path, "lion.pfx");
        File.WriteAllBytes(pfxPath, certificate.Export(X509ContentType.Pfx, "Correta!123456"));

        var error = Assert.Throws<LionTlsException>(() => LionTlsMaterial.FromPfx(pfxPath, "Errada!123456", Now));

        Assert.DoesNotContain("Errada", error.Message);
    }

    private sealed class TemporaryDirectory : IDisposable
    {
        public TemporaryDirectory()
        {
            Path = System.IO.Path.Combine(System.IO.Path.GetTempPath(), "savannaz-tls-" + Guid.NewGuid().ToString("N"));
            Directory.CreateDirectory(Path);
        }

        public string Path { get; }

        public void Dispose()
        {
            try { Directory.Delete(Path, recursive: true); }
            catch (IOException) { }
        }
    }
}
