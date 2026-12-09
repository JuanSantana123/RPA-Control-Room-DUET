using System.Diagnostics;
using System.IO;
using System.Reflection;
using System.Windows;

namespace Savannaz.Lion.Uninstall;

public partial class App : Application
{
    protected override void OnStartup(StartupEventArgs e)
    {
        base.OnStartup(e);
        var arguments = e.Args;
        if (!arguments.Contains("--staged", StringComparer.OrdinalIgnoreCase) && TryStage(out var staged))
        {
            Process.Start(new ProcessStartInfo(staged, "--staged") { UseShellExecute = true });
            Shutdown();
            return;
        }
        var window = new UninstallWindow();
        MainWindow = window;
        window.Show();
    }

    private static bool TryStage(out string stagedExecutable)
    {
        stagedExecutable = string.Empty;
        var executable = Environment.ProcessPath;
        if (string.IsNullOrWhiteSpace(executable)) return false;
        var current = Path.GetFullPath(executable);
        var directory = Path.Combine(Path.GetTempPath(), "Savannaz", "Uninstall", Guid.NewGuid().ToString("N"));
        Directory.CreateDirectory(directory);
        stagedExecutable = Path.Combine(directory, Path.GetFileName(current));
        File.Copy(current, stagedExecutable, overwrite: false);
        return true;
    }
}
