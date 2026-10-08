using System.IO;
using System.Reflection;
using System.Windows;
using Savannaz.Installer.UI;

namespace Savannaz.Cheetah.Setup;

public partial class App : Application
{
    protected override void OnStartup(StartupEventArgs e)
    {
        base.OnStartup(e);
        var viewModel = CheetahPlanFactory.CreateExperience();
        var shell = new InstallerShell(viewModel);
        shell.InstallRequested += async (_, _) => await InstallAsync(shell, viewModel, e.Args);
        MainWindow = shell;
        shell.Show();
    }

    private static async Task InstallAsync(InstallerShell shell, InstallerViewModel viewModel, string[] arguments)
    {
        if (viewModel.IsBusy) return;
        var plan = CheetahPlanFactory.FromViewModel(viewModel);
        var validation = CheetahPlanFactory.Validate(plan, CheetahPlanFactory.IsPortOccupied);
        if (!validation.IsValid)
        {
            InstallerDialog.Show(shell, "Revise a configuração", validation.Message, InstallerDialogTone.Warning);
            return;
        }

        viewModel.IsBusy = true;
        viewModel.Progress = 15;
        viewModel.ProgressMessage = "Verificando runtime e identidade…";
        string? temporaryPayload = null;
        string? temporaryWorkerDirectory = null;
        try
        {
            var explicitPayload = ReadArgument(arguments, "--payload");
            var payload = explicitPayload is not null
                ? Path.GetFullPath(explicitPayload)
                : temporaryPayload = EmbeddedPayload.ExtractFromAssembly(Assembly.GetExecutingAssembly());
            var worker = EmbeddedPayload.ExtractWorker(Assembly.GetExecutingAssembly());
            temporaryWorkerDirectory = Path.GetDirectoryName(worker);
            viewModel.Progress = 42;
            viewModel.ProgressMessage = "Instalando runtime, integração Windows e serviço…";
            var result = await CheetahWorker.RunAsync(worker, payload, plan, CancellationToken.None);
            viewModel.Progress = result.Succeeded ? 100 : 0;
            viewModel.ProgressMessage = result.SafeMessage;
            InstallerDialog.Show(
                shell,
                result.Succeeded ? "Runner pronto" : "Instalação não concluída",
                result.Succeeded ? "SAVANNAZ Cheetah instalado e conectado com sucesso." : $"{result.SafeMessage}\n\nReferência: {result.DiagnosticReference}",
                result.Succeeded ? InstallerDialogTone.Success : InstallerDialogTone.Error);
            if (result.Succeeded) shell.Close();
        }
        catch (Exception)
        {
            viewModel.Progress = 0;
            viewModel.ProgressMessage = "Não foi possível preparar o payload do Runner. O token foi descartado.";
            InstallerDialog.Show(shell, "Falha segura", viewModel.ProgressMessage, InstallerDialogTone.Error);
        }
        finally
        {
            viewModel.IsBusy = false;
            SafeDeleteDirectory(temporaryPayload);
            SafeDeleteDirectory(temporaryWorkerDirectory);
        }
    }

    private static string? ReadArgument(string[] arguments, string name)
    {
        var index = Array.FindIndex(arguments, item => item.Equals(name, StringComparison.OrdinalIgnoreCase));
        return index >= 0 && index + 1 < arguments.Length ? arguments[index + 1] : null;
    }

    private static void SafeDeleteDirectory(string? path)
    {
        if (string.IsNullOrWhiteSpace(path) || !Directory.Exists(path)) return;
        try { Directory.Delete(path, recursive: true); }
        catch (IOException) { }
        catch (UnauthorizedAccessException) { }
    }
}
