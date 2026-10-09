using System.IO;

namespace Savannaz.Lion.Setup;

public sealed record InstallDestinationProbe(
    string NormalizedPath,
    DriveType DriveType,
    long AvailableBytes,
    bool CanWrite);

public sealed record DestinationValidationResult(
    bool Succeeded,
    string NormalizedPath,
    long AvailableBytes,
    string Message);

public static class LionInstallDestinationValidator
{
    public const long RequiredBytes = 2L * 1024 * 1024 * 1024;

    public static DestinationValidationResult Validate(
        string path,
        long requiredBytes,
        Func<string, InstallDestinationProbe> probe)
    {
        ArgumentNullException.ThrowIfNull(probe);
        if (string.IsNullOrWhiteSpace(path) || !Path.IsPathFullyQualified(path))
            return Failure("Informe um caminho absoluto para a instalação.");

        string normalized;
        try { normalized = Path.GetFullPath(path).TrimEnd(Path.DirectorySeparatorChar); }
        catch (Exception error) when (error is ArgumentException or NotSupportedException or PathTooLongException)
        {
            return Failure("O caminho de instalação não é válido.");
        }

        if (string.Equals(normalized, Path.GetPathRoot(normalized)?.TrimEnd(Path.DirectorySeparatorChar), StringComparison.OrdinalIgnoreCase))
            return Failure("Escolha uma pasta dentro do disco, não a raiz do volume.");
        if (IsForbiddenLocation(normalized))
            return Failure("Escolha uma pasta permanente; localizações temporárias ou do sistema não são permitidas.");

        InstallDestinationProbe inspected;
        try { inspected = probe(normalized); }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException or ArgumentException)
        {
            return Failure("Não foi possível validar a pasta de instalação.");
        }

        if (inspected.DriveType != DriveType.Fixed)
            return Failure("A instalação exige um disco local fixo.", normalized, inspected.AvailableBytes);
        if (inspected.AvailableBytes < requiredBytes)
            return Failure("Não há espaço disponível suficiente para instalar e atualizar o SAVANNAZ Lion.", normalized, inspected.AvailableBytes);
        if (!inspected.CanWrite)
            return Failure("A pasta selecionada não permite gravação com os privilégios atuais.", normalized, inspected.AvailableBytes);

        return new(true, normalized, inspected.AvailableBytes, string.Empty);
    }

    public static InstallDestinationProbe ProbeMachine(string normalizedPath)
    {
        var root = Path.GetPathRoot(normalizedPath) ?? throw new IOException("Volume não identificado.");
        var drive = new DriveInfo(root);
        var existing = FindNearestExistingDirectory(normalizedPath);
        var canWrite = CanCreateProbe(existing);
        return new(normalizedPath, drive.DriveType, drive.AvailableFreeSpace, canWrite);
    }

    private static string FindNearestExistingDirectory(string path)
    {
        var current = path;
        while (!Directory.Exists(current))
        {
            current = Path.GetDirectoryName(current) ?? throw new DirectoryNotFoundException(path);
        }
        return current;
    }

    private static bool CanCreateProbe(string directory)
    {
        var probePath = Path.Combine(directory, $".savannaz-write-{Guid.NewGuid():N}.tmp");
        try
        {
            using (File.Create(probePath, 1, FileOptions.DeleteOnClose)) { }
            return true;
        }
        catch (UnauthorizedAccessException) { return false; }
        catch (IOException) { return false; }
        finally { try { File.Delete(probePath); } catch (IOException) { } catch (UnauthorizedAccessException) { } }
    }

    private static bool IsForbiddenLocation(string normalizedPath)
    {
        var forbiddenRoots = new[]
        {
            Path.GetFullPath(Path.GetTempPath()).TrimEnd(Path.DirectorySeparatorChar),
            Environment.GetFolderPath(Environment.SpecialFolder.Windows).TrimEnd(Path.DirectorySeparatorChar),
        };
        return forbiddenRoots
            .Where(root => !string.IsNullOrWhiteSpace(root))
            .Any(root => IsSameOrChild(normalizedPath, root));
    }

    private static bool IsSameOrChild(string path, string root) =>
        path.Equals(root, StringComparison.OrdinalIgnoreCase) ||
        path.StartsWith(root + Path.DirectorySeparatorChar, StringComparison.OrdinalIgnoreCase);

    private static DestinationValidationResult Failure(string message, string path = "", long availableBytes = 0) =>
        new(false, path, availableBytes, message);
}
