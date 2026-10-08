using System.IO;
using System.Reflection;
using System.Windows;
using Savannaz.Installer.UI;

namespace Savannaz.Lion.Setup;

public partial class App : Application
{
    protected override void OnStartup(StartupEventArgs e)
    {
        base.OnStartup(e);
        var viewModel = LionPlanFactory.CreateExperience();
        var shell = new InstallerShell(viewModel);
        shell.InstallRequested += async (_, _) => await InstallAsync(shell, viewModel, e.Args);
        MainWindow = shell;
        shell.Show();
    }

    private static async Task InstallAsync(InstallerShell shell, InstallerViewModel viewModel, string[] arguments)
    {
        if (viewModel.IsBusy) return;
        var plan = LionPlanFactory.FromViewModel(viewModel);
        var validation = LionPlanFactory.Validate(plan, LionPlanFactory.IsPortOccupied);
        if (!validation.IsValid)
        {
            InstallerDialog.Show(shell, "Revise a configuração", validation.Message, InstallerDialogTone.Warning);
            return;
        }

        viewModel.IsBusy = true;
        viewModel.Progress = 12;
        viewModel.ProgressMessage = "Preparando payload verificado…";
        string? temporaryPayload = null;
        string? temporaryWorkerDirectory = null;
        try
        {
            var explicitBundle = ReadArgument(arguments, "--bundle");
            var bundle = explicitBundle is not null
                ? Path.GetFullPath(explicitBundle)
                : temporaryPayload = EmbeddedPayload.ExtractFromAssembly(Assembly.GetExecutingAssembly());
            var worker = EmbeddedPayload.ExtractWorker(Assembly.GetExecutingAssembly());
            temporaryWorkerDirectory = Path.GetDirectoryName(worker);
            viewModel.Progress = 36;
            viewModel.ProgressMessage = "Validando ambiente e configurando serviços…";
            var result = await LionWorker.RunAsync(worker, bundle, plan, CancellationToken.None);
            viewModel.Progress = result.Succeeded ? 100 : 0;
            viewModel.ProgressMessage = result.SafeMessage;
            InstallerDialog.Show(
                shell,
                result.Succeeded ? "Ambiente pronto" : "Instalação não concluída",
                result.Succeeded ? "SAVANNAZ Lion instalado e validado com sucesso." : $"{result.SafeMessage}\n\nReferência: {result.DiagnosticReference}",
                result.Succeeded ? InstallerDialogTone.Success : InstallerDialogTone.Error);
            if (result.Succeeded) shell.Close();
        }
        catch (Exception)
        {
            viewModel.Progress = 0;
            viewModel.ProgressMessage = "Não foi possível preparar o instalador. Nenhum segredo foi registrado.";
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
