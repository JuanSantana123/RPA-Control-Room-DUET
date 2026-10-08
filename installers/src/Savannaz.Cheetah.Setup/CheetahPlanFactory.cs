using System.IO;
using System.Net.NetworkInformation;
using System.Windows;
using Savannaz.Installer.Core;
using Savannaz.Installer.UI;

namespace Savannaz.Cheetah.Setup;

public static class CheetahPlanFactory
{
    public static InstallPlan Create(
        string controlRoomUrl,
        string runnerName,
        string enrollmentToken,
        int port = 8000,
        IReadOnlyDictionary<string, string>? overrides = null)
    {
        var options = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase)
        {
            ["controlRoomUrl"] = controlRoomUrl.Trim().TrimEnd('/'),
            ["runnerName"] = runnerName.Trim(),
            ["port"] = port.ToString(),
            ["rpaDirectory"] = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.CommonApplicationData), "Savannaz", "Cheetah", "robots"),
            ["installPath"] = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ProgramFiles), "Savannaz", "Cheetah"),
            ["executionUsername"] = string.Empty,
            ["executionDomain"] = string.Empty,
            ["runtimeVersion"] = "3.12.3",
        };
        foreach (var pair in overrides ?? new Dictionary<string, string>()) options[pair.Key] = pair.Value;
        return InstallPlan.Create(
            InstallerProduct.Cheetah,
            InstallMode.Custom,
            options,
            new Dictionary<string, string> { ["enrollmentToken"] = enrollmentToken.Trim() });
    }

    public static ValidationResult Validate(InstallPlan plan, Func<int, bool> isPortOccupied)
    {
        var url = UrlValidator.ControlRoom(plan.Options.GetValueOrDefault("controlRoomUrl") ?? string.Empty);
        if (!url.IsValid) return url;
        if (string.IsNullOrWhiteSpace(plan.Options.GetValueOrDefault("runnerName")))
            return ValidationResult.Failure("Informe um nome para este Runner.");
        if (!int.TryParse(plan.Options.GetValueOrDefault("port"), out var port))
            return ValidationResult.Failure("Informe uma porta local válida.");
        var portResult = PortValidator.Validate(new[] { port }, isPortOccupied);
        if (!portResult.IsValid) return portResult;
        if (!plan.Secrets.TryGetValue("enrollmentToken", out var token) || token.Trim().Length < 16)
            return ValidationResult.Failure("O token de inscrição está incompleto.");
        return ValidationResult.Success;
    }

    public static bool IsPortOccupied(int port) =>
        IPGlobalProperties.GetIPGlobalProperties().GetActiveTcpListeners().Any(endpoint => endpoint.Port == port);

    public static InstallerViewModel CreateExperience()
    {
        var connection = new InstallerStepViewModel("connection", "Conecte o Runner", "Informe o Control Room e como este computador será identificado.", () => ValidationResult.Success, "1 · CONEXÃO");
        connection.Fields.Add(Field("controlRoomUrl", "URL do SAVANNAZ Lion", "https://", "HTTPS é obrigatório fora do computador local.", true));
        connection.Fields.Add(Field("runnerName", "Nome do Runner", Environment.MachineName, "Use um nome fácil de reconhecer nas filas e execuções.", true));
        connection.Fields.Add(Field("port", "Porta local", "8000", "Canal local usado pelo serviço Cheetah.", true));

        var enrollment = new InstallerStepViewModel("enrollment", "Inscrição protegida", "Cole o token emitido no cadastro do dispositivo. Ele não aparece no resumo, logs ou argumentos.", () => ValidationResult.Success, "2 · CONFIANÇA");
        enrollment.Fields.Add(Field("enrollmentToken", "Token de inscrição", string.Empty, "O valor é limpo da interface assim que o plano é iniciado.", true, true));

        var runtime = new InstallerStepViewModel("runtime", "Runtime e execução", "Confirme o diretório de robôs e, se necessário, a identidade Windows dedicada.", () => ValidationResult.Success, "3 · RUNTIME");
        runtime.Fields.Add(Field("rpaDirectory", "Diretório de robôs", Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.CommonApplicationData), "Savannaz", "Cheetah", "robots"), required: true));
        runtime.Fields.Add(Field("executionUsername", "Usuário Windows (opcional)", string.Empty, "Pode ser associado depois no cofre do Control Room."));
        runtime.Fields.Add(Field("executionDomain", "Domínio (opcional)", string.Empty));
        runtime.Fields.Add(Field("installPath", "Pasta de instalação", Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ProgramFiles), "Savannaz", "Cheetah"), required: true));

        var review = new InstallerStepViewModel("review", "Pronto para conectar", "O instalador validará runtime, Credential Provider, serviço e conectividade, revertendo componentes em caso de falha.", () => ValidationResult.Success, "4 · REVISÃO");
        return new InstallerViewModel(new[] { connection, enrollment, runtime, review }, !SystemParameters.ClientAreaAnimation, "SAVANNAZ Cheetah", "Runner on-premises · rápido, resiliente e conectado ao Lion");
    }

    public static InstallPlan FromViewModel(InstallerViewModel viewModel)
    {
        var captured = viewModel.BuildPlan(InstallerProduct.Cheetah, InstallMode.Custom);
        return Create(
            captured.Options.GetValueOrDefault("controlRoomUrl") ?? string.Empty,
            captured.Options.GetValueOrDefault("runnerName") ?? string.Empty,
            captured.Secrets.GetValueOrDefault("enrollmentToken") ?? string.Empty,
            int.TryParse(captured.Options.GetValueOrDefault("port"), out var port) ? port : 0,
            captured.Options);
    }

    private static InstallerFieldViewModel Field(string key, string label, string value, string description = "", bool required = false, bool secret = false) =>
        new() { Key = key, Label = label, Value = value, Description = description, IsRequired = required, IsSecret = secret };
}

public static class CheetahServicePlan
{
    public static IReadOnlyList<string> StepIds { get; } = new[] { "runtime", "credential-provider", "service", "health" };
}

public static class CheetahArtifactNaming
{
    public static string ForVersion(string version) => $"SAVANNAZ-Cheetah-Setup-{version}-win-x64.exe";
}
