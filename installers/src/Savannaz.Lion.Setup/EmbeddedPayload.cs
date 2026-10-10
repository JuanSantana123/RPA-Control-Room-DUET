using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Reflection;
using System.Text;

namespace Savannaz.Lion.Setup;

public static class EmbeddedPayload
{
    public static void Extract(Stream zipStream, string destination)
    {
        var root = Path.GetFullPath(destination) + Path.DirectorySeparatorChar;
        Directory.CreateDirectory(root);
        using var archive = new ZipArchive(zipStream, ZipArchiveMode.Read, leaveOpen: true);
        foreach (var entry in archive.Entries)
        {
            var target = Path.GetFullPath(Path.Combine(root, entry.FullName));
            if (!target.StartsWith(root, StringComparison.OrdinalIgnoreCase))
                throw new InvalidDataException("O payload contém um caminho inseguro.");
            if (string.IsNullOrEmpty(entry.Name)) { Directory.CreateDirectory(target); continue; }
            Directory.CreateDirectory(Path.GetDirectoryName(target)!);
            entry.ExtractToFile(target, overwrite: true);
        }
    }

    public static string ExtractFromAssembly(Assembly assembly)
    {
        var resource = assembly.GetManifestResourceNames().SingleOrDefault(name => name.EndsWith("Embedded.Payload.zip", StringComparison.Ordinal));
        if (resource is null) throw new InvalidOperationException("Este executável não contém o payload Lion verificado.");
        var destination = Path.Combine(Path.GetTempPath(), "Savannaz", "Lion", Guid.NewGuid().ToString("N"));
        using var stream = assembly.GetManifestResourceStream(resource) ?? throw new InvalidOperationException("Payload incorporado indisponível.");
        Extract(stream, destination);
        return destination;
    }

    public static string ExtractWorker(Assembly assembly)
    {
        var resource = assembly.GetManifestResourceNames().Single(name => name.EndsWith("native-install-worker.ps1", StringComparison.Ordinal));
        var directory = Path.Combine(Path.GetTempPath(), "Savannaz", "InstallerWorker", Guid.NewGuid().ToString("N"));
        Directory.CreateDirectory(directory);
        var path = Path.Combine(directory, "native-install-worker.ps1");
        using var source = assembly.GetManifestResourceStream(resource)!;
        using var reader = new StreamReader(source, new UTF8Encoding(encoderShouldEmitUTF8Identifier: false, throwOnInvalidBytes: true));
        File.WriteAllText(path, reader.ReadToEnd(), new UTF8Encoding(encoderShouldEmitUTF8Identifier: true));
        return path;
    }
}
