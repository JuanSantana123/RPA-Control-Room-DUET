using System.IO;
using System.Net.NetworkInformation;
using System.Security.Cryptography;
using System.Text.Json;
using Microsoft.Win32;
using System.Windows;
using Savannaz.Installer.Core;
using Savannaz.Installer.UI;

namespace Savannaz.Lion.Setup;

public static class LionPlanFactory
{
    public static (InstallPlan Plan, LionPortResolution Ports) CreateExpressResolved(Func<int, bool> isPortAvailable)
    {
        var result = LionPortAllocator.Resolve(isPortAvailable);
        if (!result.Succeeded || result.Resolution is null)
            throw new InvalidOperationException(result.Error);

        var resolution = result.Resolution;
        var plan = Create(InstallMode.Express, new Dictionary<string, string>
        {
            ["httpPort"] = resolution.Http.EffectivePort.ToString(),
            ["databasePort"] = resolution.Database.EffectivePort.ToString(),
        });
        return (plan, resolution);
    }

    public static InstallPlan Create(
        InstallMode mode,
        IReadOnlyDictionary<string, string>? overrides = null,
        IReadOnlyDictionary<string, string>? secrets = null)
    {
        var options = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase)
        {
            ["httpPort"] = "9000",
            ["databaseMode"] = "local",
            ["databaseHost"] = "127.0.0.1",
            ["databasePort"] = "5432",
            ["databaseName"] = "savannaz",
            ["databaseUser"] = "savannaz",
            ["databaseSslMode"] = "disable",
            ["serviceAccount"] = "LocalSystem",
            ["adminUsername"] = "superadmin",
            ["installPath"] = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ProgramFiles), "Savannaz", "Lion"),
        };
        foreach (var pair in overrides ?? new Dictionary<string, string>()) options[pair.Key] = pair.Value;
        if (options["databaseMode"].Equals("external", StringComparison.OrdinalIgnoreCase) &&
            (overrides is null || !overrides.ContainsKey("databaseSslMode"))) options["databaseSslMode"] = "require";

        var protectedValues = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase)
        {
            ["agentTokenKey"] = NewUrlSafeSecret(32),
            ["adminPassword"] = NewUrlSafeSecret(20),
        };
        foreach (var pair in secrets ?? new Dictionary<string, string>()) protectedValues[pair.Key] = pair.Value;
        return InstallPlan.Create(InstallerProduct.Lion, mode, options, protectedValues);
    }

    public static ValidationResult Validate(
        InstallPlan plan,
        Func<int, bool> isPortOccupied,
        Func<int, bool>? isManagedPort = null,
        Func<string, InstallDestinationProbe>? destinationProbe = null)
    {
        if (!TryPort(plan, "httpPort", out var http) || !TryPort(plan, "databasePort", out var database))
            return ValidationResult.Failure("As portas devem ser números inteiros válidos.");
        var ports = PortValidator.Validate(
            new[] { http, database },
            port => isPortOccupied(port) && !(isManagedPort?.Invoke(port) ?? false));
        if (!ports.IsValid) return ports;
        if (plan.Options.GetValueOrDefault("databaseMode") == "external" &&
            string.IsNullOrWhiteSpace(plan.Options.GetValueOrDefault("databaseHost")))
            return ValidationResult.Failure("Informe o servidor PostgreSQL externo.");
        if (string.IsNullOrWhiteSpace(plan.Options.GetValueOrDefault("installPath")))
            return ValidationResult.Failure("Informe a pasta de instalação.");
        if (plan.Mode == InstallMode.Custom && destinationProbe is not null)
        {
            var destination = LionInstallDestinationValidator.Validate(
                plan.Options["installPath"],
                LionInstallDestinationValidator.RequiredBytes,
                destinationProbe);
            if (!destination.Succeeded) return ValidationResult.Failure(destination.Message);
        }
        return ValidationResult.Success;
    }

    public static bool IsPortOccupied(int port) =>
        IPGlobalProperties.GetIPGlobalProperties().GetActiveTcpListeners().Any(endpoint => endpoint.Port == port);

    public static ValidationResult ValidateForMachine(InstallPlan plan) =>
        Validate(
            plan,
            IsPortOccupied,
            port => IsManagedSavannazPort(plan, port),
            LionInstallDestinationValidator.ProbeMachine);

    public static InstallerViewModel CreateExperience()
    {
        var mode = new InstallerStepViewModel("mode", "Como deseja instalar?", "Escolha rapidez ou controle detalhado.", () => ValidationResult.Success, "1 · EXPERIÊNCIA");
        mode.Fields.Add(Choice("installMode", "Modo de instalação", "Expressa", "Expressa", "Personalizada"));

        var network = new InstallerStepViewModel("network", "Rede e acesso", "Defina as portas locais usadas pelo Control Room e pelo banco gerenciado.", () => ValidationResult.Success, "2 · CONECTIVIDADE");
        network.Fields.Add(Field("httpPort", "Porta do SAVANNAZ Lion", "9000", "Disponibiliza a interface e a API na rede autorizada.", required: true));
        network.Fields.Add(Field("databasePort", "Porta PostgreSQL", "5432", "Usada pelo banco local ou pela conexão externa.", required: true));

        var database = new InstallerStepViewModel("database", "Dados e credenciais", "Use PostgreSQL gerenciado neste servidor ou conecte uma instância existente.", () => ValidationResult.Success, "3 · PERSISTÊNCIA");
        database.Fields.Add(Choice("databaseMode", "Origem do banco", "local", "local", "external"));
        database.Fields.Add(Field("databaseHost", "Servidor", "127.0.0.1", "Para banco local, mantenha o endereço de loopback.", required: true));
        database.Fields.Add(Field("databaseName", "Banco", "savannaz", required: true));
        database.Fields.Add(Field("databaseUser", "Usuário", "savannaz", required: true));
        database.Fields.Add(Field("databasePassword", "Senha do banco", string.Empty, "Se ficar vazia no modo local, será gerada com segurança.", secret: true));

        var identity = new InstallerStepViewModel("identity", "Administração inicial", "Configure o primeiro acesso e o destino dos binários.", () => ValidationResult.Success, "4 · IDENTIDADE");
        identity.Fields.Add(Field("adminUsername", "Usuário superadministrador", "superadmin", required: true));
        identity.Fields.Add(Field("adminPassword", "Senha inicial", string.Empty, "Se ficar vazia, o instalador gera uma credencial e informa onde recuperá-la.", secret: true));
        identity.Fields.Add(Field("installPath", "Pasta de instalação", Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ProgramFiles), "Savannaz", "Lion"), required: true));

        var steps = new List<InstallerStepViewModel> { mode, network, database, identity };
        InstallerViewModel? viewModel = null;
        var review = new InstallerStepViewModel("review", "Pronto para implantar", "As configurações serão validadas novamente antes de qualquer alteração. Dados existentes são preservados.", () =>
        {
            var plan = FromViewModel(viewModel!);
            return ValidateForMachine(plan);
        }, "5 · REVISÃO");
        steps.Add(review);
        viewModel = new InstallerViewModel(steps, !SystemParameters.ClientAreaAnimation, "SAVANNAZ Lion", "Control Room on-premises · seguro, observável e sob seu controle");
        return viewModel;
    }

    public static InstallPlan FromViewModel(InstallerViewModel viewModel)
    {
        var modeValue = viewModel.Steps.SelectMany(step => step.Fields).First(field => field.Key == "installMode").Value;
        var mode = modeValue.Equals("Personalizada", StringComparison.OrdinalIgnoreCase) ? InstallMode.Custom : InstallMode.Express;
        var captured = viewModel.BuildPlan(InstallerProduct.Lion, mode);
        return Create(mode, captured.Options, captured.Secrets);
    }

    private static InstallerFieldViewModel Field(string key, string label, string value, string description = "", bool required = false, bool secret = false) =>
        new() { Key = key, Label = label, Value = value, Description = description, IsRequired = required, IsSecret = secret };

    private static InstallerFieldViewModel Choice(string key, string label, string value, params string[] choices)
    {
        var field = Field(key, label, value, required: true);
        foreach (var choice in choices) field.Choices.Add(choice);
        return field;
    }

    private static bool TryPort(InstallPlan plan, string key, out int value) =>
        int.TryParse(plan.Options.GetValueOrDefault(key), out value);

    private static bool IsManagedSavannazPort(InstallPlan plan, int port)
    {
        try
        {
            var installPath = Path.GetFullPath(plan.Options.GetValueOrDefault("installPath") ?? string.Empty);
            if (!File.Exists(Path.Combine(installPath, "bundle-manifest.json"))) return false;
            var settingsPath = Path.Combine(
                Environment.GetFolderPath(Environment.SpecialFolder.CommonApplicationData),
                "Savannaz", "Lion", "config", "settings.json");
            if (!File.Exists(settingsPath)) return false;
            using var settings = JsonDocument.Parse(File.ReadAllText(settingsPath));
            var root = settings.RootElement;
            var httpPort = root.GetProperty("httpPort").GetInt32();
            var databasePort = root.GetProperty("databasePort").GetInt32();
            if (port == httpPort)
                return ServicePointsTo("SavannazLion", Path.Combine(installPath, "services", "SavannazLion.exe"));
            if (port == databasePort &&
                plan.Options.GetValueOrDefault("databaseMode")?.Equals("local", StringComparison.OrdinalIgnoreCase) == true)
                return ServicePointsTo("SavannazPostgreSQL", Path.Combine(installPath, "postgres", "bin", "pg_ctl.exe"));
        }
        catch (IOException) { }
        catch (UnauthorizedAccessException) { }
        catch (JsonException) { }
        catch (ArgumentException) { }
        return false;
    }

    private static bool ServicePointsTo(string serviceName, string expectedExecutable)
    {
        using var key = Registry.LocalMachine.OpenSubKey($@"SYSTEM\CurrentControlSet\Services\{serviceName}");
        var imagePath = key?.GetValue("ImagePath") as string;
        return imagePath?.IndexOf(Path.GetFullPath(expectedExecutable), StringComparison.OrdinalIgnoreCase) >= 0;
    }

    private static string NewUrlSafeSecret(int bytes) =>
        Convert.ToBase64String(RandomNumberGenerator.GetBytes(bytes)).Replace('+', '-').Replace('/', '_');
}

public static class LionArtifactNaming
{
    public static string ForVersion(string version) => $"SAVANNAZ-Lion-Setup-{version}-win-x64.exe";
}
