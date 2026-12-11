using System.IO;
using System.Net.NetworkInformation;
using System.Windows;
using Savannaz.Installer.Core;
using Savannaz.Installer.UI;

namespace Savannaz.Cheetah.Setup;

public static class CheetahPlanFactory
{
    private static readonly string DefaultInstallPath = Path.Combine(
        Environment.GetFolderPath(Environment.SpecialFolder.ProgramFiles), "Savannaz", "Cheetah");
    private static readonly string DefaultRpaDirectory = Path.Combine(
        Environment.GetFolderPath(Environment.SpecialFolder.CommonApplicationData), "Savannaz", "Cheetah", "robots");

    public static int FindAvailablePort(Func<int, bool> isPortAvailable, int first = 8000, int last = 8999)
    {
        for (var port = first; port <= last; port++)
            if (isPortAvailable(port)) return port;
        throw new InvalidOperationException("Nenhuma porta local livre foi encontrada entre 8000 e 8999.");
    }

    public static bool IsPortOccupied(int port) =>
        IPGlobalProperties.GetIPGlobalProperties().GetActiveTcpListeners().Any(endpoint => endpoint.Port == port);

    public static InstallerViewModel CreateExperience(
        BootstrapDescriptor descriptor,
        Func<int, bool>? isPortAvailable = null)
    {
        var available = isPortAvailable ?? (port => !IsPortOccupied(port));
        var selectedPort = FindAvailablePort(available);

        var mode = new InstallerStepViewModel(
            "mode", "Como deseja instalar?", "Escolha rapidez ou personalize somente os diretórios locais.",
            () => ValidationResult.Success, "Experiência");
        mode.Fields.Add(Choice("installMode", "Modo de instalação", "Expressa", "Expressa", "Personalizada"));

        var identity = new InstallerStepViewModel(
            "identity", "Dispositivo reconhecido", "Este instalador já conhece o Control Room e a identidade do Cheetah.",
            () => ValidationResult.Success, "Vínculo seguro");
        identity.Fields.Add(ReadOnly("controlRoomUrl", "Control Room", descriptor.ControlRoomUrl));
        identity.Fields.Add(ReadOnly("agentId", "Identidade do dispositivo", descriptor.AgentId));
        identity.Fields.Add(ReadOnly("runnerName", "Nome do Cheetah", descriptor.RunnerName));
        identity.Fields.Add(ReadOnly("port", "Porta local selecionada", selectedPort.ToString(), "Uma porta livre foi reservada automaticamente."));

        var automatic = new InstallerStepViewModel(
            "automatic", "Configuração automática", "Tudo pronto para instalar sem preenchimento.",
            () => ValidationResult.Success, "Padrões seguros", InstallerStepScope.Express);
        automatic.Fields.Add(ReadOnly("installPath", "Local da instalação", DefaultInstallPath));
        automatic.Fields.Add(ReadOnly("rpaDirectory", "Diretório de automações", DefaultRpaDirectory));

        var destination = new InstallerStepViewModel(
            "destination", "Onde instalar?", "Personalize os diretórios; identidade e rede continuam automáticas.",
            () => ValidationResult.Success, "Destino", InstallerStepScope.Custom);
        destination.Fields.Add(Field("installPath", "Pasta de instalação", DefaultInstallPath, "Pasta dos binários e do runtime isolado.", true, InstallerFieldPresentation.Path));
        destination.Fields.Add(Field("rpaDirectory", "Pasta das automações", DefaultRpaDirectory, "Projetos e pacotes executados por este Cheetah.", true, InstallerFieldPresentation.Path));

        var review = new InstallerStepViewModel(
            "review", "Pronto para conectar", "O vínculo será consumido uma única vez antes da instalação.",
            () => ValidationResult.Success, "Revisão");
        var progress = new InstallerStepViewModel(
            "progress", "Conectando o ambiente", "Acompanhe runtime, integração Windows e serviço.",
            () => ValidationResult.Success, "Instalação");
        var completion = new InstallerStepViewModel(
            "completion", "Cheetah preparado", "O Runner já está sincronizado com o Control Room.",
            () => ValidationResult.Success, "Conclusão");

        var viewModel = new InstallerViewModel(
            new[] { mode, identity, automatic, destination, review, progress, completion },
            !SystemParameters.ClientAreaAnimation,
            "SAVANNAZ Cheetah",
            "Runner on-premises · automático, resiliente e conectado ao Lion");
        viewModel.SelectMode(InstallMode.Express);
        return viewModel;
    }

    public static InstallPlan FromViewModel(
        InstallerViewModel viewModel,
        BootstrapDescriptor descriptor,
        EnrollmentBootstrap bootstrap,
        bool clearSecrets = true)
    {
        var modeValue = viewModel.Steps.SelectMany(step => step.Fields)
            .First(field => field.Key == "installMode").Value;
        var mode = viewModel.SelectedMode ??
                   (modeValue.Equals("Personalizada", StringComparison.OrdinalIgnoreCase)
                       ? InstallMode.Custom
                       : InstallMode.Express);
        var captured = viewModel.BuildPlan(InstallerProduct.Cheetah, mode, clearSecrets);
        var options = captured.Options.ToDictionary(pair => pair.Key, pair => pair.Value, StringComparer.OrdinalIgnoreCase);
        options["controlRoomUrl"] = descriptor.ControlRoomUrl;
        options["controlRoomTlsSha256"] = descriptor.ControlRoomTlsSha256 ?? string.Empty;
        options["agentId"] = descriptor.AgentId;
        options["runnerName"] = descriptor.RunnerName;
        options["port"] = bootstrap.Port.ToString();
        options["executionUsername"] = bootstrap.ExecutionUsername ?? string.Empty;
        options["executionDomain"] = bootstrap.ExecutionDomain ?? string.Empty;
        options["runtimeVersion"] = "3.12.3";
        return InstallPlan.Create(
            InstallerProduct.Cheetah,
            mode,
            options,
            new Dictionary<string, string> { ["agentToken"] = bootstrap.AgentToken });
    }

    public static InstallPlan EnsureAvailablePort(InstallPlan plan, Func<int, bool> isPortOccupied)
    {
        if (int.TryParse(plan.Options.GetValueOrDefault("port"), out var selected) && !isPortOccupied(selected))
            return plan;
        var options = plan.Options.ToDictionary(pair => pair.Key, pair => pair.Value, StringComparer.OrdinalIgnoreCase);
        options["port"] = FindAvailablePort(port => !isPortOccupied(port)).ToString();
        return InstallPlan.Create(plan.Product, plan.Mode, options, plan.Secrets);
    }

    public static ValidationResult Validate(InstallPlan plan, Func<int, bool> isPortOccupied)
    {
        var url = UrlValidator.ControlRoom(plan.Options.GetValueOrDefault("controlRoomUrl") ?? string.Empty);
        if (!url.IsValid) return url;
        if (BootstrapDescriptor.NormalizeFingerprint(plan.Options.GetValueOrDefault("controlRoomTlsSha256")) is null)
            return ValidationResult.Failure("Este instalador não traz a identidade HTTPS do Control Room. Gere um novo instalador.");
        if (string.IsNullOrWhiteSpace(plan.Options.GetValueOrDefault("agentId")) ||
            string.IsNullOrWhiteSpace(plan.Options.GetValueOrDefault("runnerName")))
            return ValidationResult.Failure("A identidade personalizada deste Cheetah está incompleta.");
        if (!int.TryParse(plan.Options.GetValueOrDefault("port"), out var port))
            return ValidationResult.Failure("Não foi possível selecionar uma porta local.");
        var portResult = PortValidator.Validate(new[] { port }, isPortOccupied);
        if (!portResult.IsValid) return portResult;
        if (!plan.Secrets.TryGetValue("agentToken", out var token) || token.Trim().Length < 16)
            return ValidationResult.Failure("O Control Room não entregou a credencial definitiva do dispositivo.");
        if (string.IsNullOrWhiteSpace(plan.Options.GetValueOrDefault("installPath")) ||
            string.IsNullOrWhiteSpace(plan.Options.GetValueOrDefault("rpaDirectory")))
            return ValidationResult.Failure("Escolha diretórios locais válidos.");
        return ValidationResult.Success;
    }

    private static InstallerFieldViewModel Field(
        string key,
        string label,
        string value,
        string description = "",
        bool required = false,
        InstallerFieldPresentation presentation = InstallerFieldPresentation.Text) =>
        new() { Key = key, Label = label, Value = value, Description = description, IsRequired = required, Presentation = presentation };

    private static InstallerFieldViewModel ReadOnly(string key, string label, string value, string description = "") =>
        Field(key, label, value, description, presentation: InstallerFieldPresentation.ReadOnly);

    private static InstallerFieldViewModel Choice(string key, string label, string value, params string[] choices)
    {
        var field = Field(key, label, value, required: true, presentation: InstallerFieldPresentation.Choice);
        foreach (var choice in choices) field.Choices.Add(choice);
        return field;
    }
}

public static class CheetahServicePlan
{
    public static IReadOnlyList<string> StepIds { get; } = new[] { "runtime", "credential-provider", "service", "health" };
}

public static class CheetahArtifactNaming
{
    public static string ForVersion(string version) => $"SAVANNAZ-Cheetah-Setup-{version}-win-x64.exe";
}
