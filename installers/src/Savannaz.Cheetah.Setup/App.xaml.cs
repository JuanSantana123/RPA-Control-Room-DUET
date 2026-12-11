using System.IO;
using System.Reflection;
using System.Windows;
using System.Windows.Threading;
using Savannaz.Cheetah.Setup;
using Savannaz.Installer.Core;
using Savannaz.Installer.UI;

namespace Savannaz.Cheetah.Setup;

public partial class App : Application
{
    protected override void OnStartup(StartupEventArgs e)
    {
        var verificationTarget = ReadArgument(e.Args, "--verify-personalization");
        var verificationResult = PersonalizationVerification.TryHandle(
            e.Args,
            () => verificationTarget is null
                ? BootstrapDescriptor.LoadFromAssembly(Assembly.GetExecutingAssembly())
                : BootstrapDescriptor.LoadFromExecutable(Path.GetFullPath(verificationTarget)),
            Console.Out);
        if (verificationResult.HasValue)
        {
            Environment.ExitCode = verificationResult.Value;
            Shutdown(verificationResult.Value);
            return;
        }

        base.OnStartup(e);
        BootstrapDescriptor descriptor;
        try
        {
            descriptor = BootstrapDescriptor.LoadFromAssembly(Assembly.GetExecutingAssembly());
        }
        catch (Exception)
        {
            ShowDescriptorFailure();
            return;
        }

        var viewModel = CheetahPlanFactory.CreateExperience(descriptor);
        var shell = new InstallerShell(viewModel);
        shell.InstallRequested += async (_, _) => await InstallAsync(shell, viewModel, descriptor, e.Args);
        MainWindow = shell;
        shell.Show();
    }

    private void ShowDescriptorFailure()
    {
        var step = new InstallerStepViewModel(
            "invalid", "Instalador não personalizado", "Baixe novamente o instalador a partir do Device no SAVANNAZ Lion.",
            () => ValidationResult.Failure("Vínculo ausente."), "Proteção");
        var viewModel = new InstallerViewModel(
            new[] { step },
            !SystemParameters.ClientAreaAnimation,
            "SAVANNAZ Cheetah",
            "Runner on-premises · vínculo seguro obrigatório");
        var shell = new InstallerShell(viewModel);
        MainWindow = shell;
        shell.Show();
        Dispatcher.BeginInvoke(() =>
        {
            InstallerDialog.Show(
                shell,
                "Instalador não personalizado",
                "Este arquivo não contém um vínculo válido. Baixe um novo instalador na página Devices do Control Room.",
                InstallerDialogTone.Error);
            shell.Close();
        }, DispatcherPriority.ApplicationIdle);
    }

    private static async Task InstallAsync(
        InstallerShell shell,
        InstallerViewModel viewModel,
        BootstrapDescriptor descriptor,
        string[] arguments)
    {
        if (viewModel.IsBusy) return;

        var previewBootstrap = new EnrollmentBootstrap(
            descriptor.AgentId,
            "preview-credential-not-persisted",
            descriptor.ControlRoomUrl,
            8000,
            string.Empty,
            null,
            null);
        var preview = CheetahPlanFactory.FromViewModel(viewModel, descriptor, previewBootstrap, clearSecrets: false);
        preview = CheetahPlanFactory.EnsureAvailablePort(preview, CheetahPlanFactory.IsPortOccupied);
        var previewValidation = CheetahPlanFactory.Validate(preview, CheetahPlanFactory.IsPortOccupied);
        if (!previewValidation.IsValid)
        {
            InstallerDialog.Show(shell, "Revise a configuração", previewValidation.Message, InstallerDialogTone.Warning);
            return;
        }
        var selectedPort = int.Parse(preview.Options["port"]);

        viewModel.BeginInstallation("Validando o pacote personalizado…");
        viewModel.Progress = 12;
        string? temporaryPayload = null;
        string? temporaryWorkerDirectory = null;
        try
        {
            var explicitPayload = ReadArgument(arguments, "--payload");
            var payload = explicitPayload is not null
                ? Path.GetFullPath(explicitPayload)
                : temporaryPayload = EmbeddedPayload.ExtractFromAssembly(Assembly.GetExecutingAssembly());
            var assembly = Assembly.GetExecutingAssembly();
            EmbeddedPayload.ExtractUninstaller(assembly, payload);
            var worker = EmbeddedPayload.ExtractWorker(assembly);
            temporaryWorkerDirectory = Path.GetDirectoryName(worker);

            viewModel.Progress = 28;
            viewModel.ProgressMessage = "Conectando este Device ao Control Room…";
            // O certificado do Device existe antes do resgate: o Control Room
            // grava a impressão digital dele junto com a credencial definitiva.
            var tls = await Task.Run(() => CheetahTlsMaterial.Prepare());
            var bootstrap = await EnrollmentClient.RedeemAsync(descriptor, selectedPort, tls.Sha256, CancellationToken.None);
            var plan = CheetahPlanFactory.FromViewModel(viewModel, descriptor, bootstrap);
            var validation = CheetahPlanFactory.Validate(plan, CheetahPlanFactory.IsPortOccupied);
            if (!validation.IsValid)
                throw new InvalidOperationException(validation.Message);

            viewModel.Progress = 46;
            viewModel.ProgressMessage = "Instalando runtime, integração Windows e serviço…";
            var result = await CheetahWorker.RunAsync(worker, payload, plan, tls, CancellationToken.None);
            viewModel.ApplyInstallationOutcome(
                result.Succeeded ? InstallerRunState.Complete : InstallerRunState.Failed,
                plan.Options["installPath"],
                descriptor.ControlRoomUrl,
                string.Empty,
                result.DiagnosticReference,
                result.Succeeded
                    ? $"Cheetah conectado como {descriptor.RunnerName} na porta {plan.Options["port"]}."
                    : result.SafeMessage);
            InstallerDialog.Show(
                shell,
                result.Succeeded ? "Runner pronto" : "Instalação não concluída",
                result.Succeeded
                    ? $"SAVANNAZ Cheetah conectado como {descriptor.RunnerName} na porta {plan.Options["port"]}."
                    : $"{result.SafeMessage}\n\nReferência: {result.DiagnosticReference}\nGere um novo instalador antes de tentar novamente.",
                result.Succeeded ? InstallerDialogTone.Success : InstallerDialogTone.Error);
        }
        catch (InvalidOperationException error)
        {
            viewModel.ApplyInstallationOutcome(
                InstallerRunState.Failed, string.Empty, string.Empty, string.Empty, string.Empty, error.Message);
            InstallerDialog.Show(shell, "Vínculo não concluído", error.Message, InstallerDialogTone.Error);
        }
        catch (Exception)
        {
            var message = "Não foi possível preparar o Runner. Gere um novo instalador no Control Room.";
            viewModel.ApplyInstallationOutcome(
                InstallerRunState.Failed, string.Empty, string.Empty, string.Empty, string.Empty, message);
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
