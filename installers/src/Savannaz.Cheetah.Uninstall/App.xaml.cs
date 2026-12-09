using System.Diagnostics;
using System.IO;
using System.Windows;

namespace Savannaz.Cheetah.Uninstall;

public partial class App : Application
{
    protected override void OnStartup(StartupEventArgs e)
    {
        base.OnStartup(e);
        if (!e.Args.Contains("--staged", StringComparer.OrdinalIgnoreCase) && TryStage(out var staged))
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
        var directory = Path.Combine(Path.GetTempPath(), "Savannaz", "Uninstall", "Cheetah", Guid.NewGuid().ToString("N"));
        Directory.CreateDirectory(directory);
        stagedExecutable = Path.Combine(directory, Path.GetFileName(executable));
        File.Copy(executable, stagedExecutable, overwrite: false);
        return true;
    }
}
