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
            ["operation"] = "install",
            ["httpPort"] = "9000",
            ["databaseMode"] = "local",
            ["databaseHost"] = "127.0.0.1",
            ["databasePort"] = "5432",
            ["databaseName"] = "savannaz",
            ["databaseUser"] = "savannaz",
            ["databaseSslMode"] = "disable",
            ["serviceAccount"] = "LocalSystem",
            ["adminUsername"] = "superadmin",
            ["databasePasswordMode"] = "automatic",
            ["installPath"] = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ProgramFiles), "Savannaz", "Lion"),
        };
        foreach (var pair in overrides ?? new Dictionary<string, string>()) options[pair.Key] = pair.Value;
        if (mode == InstallMode.Express && options["operation"].Equals("install", StringComparison.OrdinalIgnoreCase))
        {
            options["databaseMode"] = "local";
            options["databaseHost"] = "127.0.0.1";
            options["databaseSslMode"] = "disable";
        }
        else if (options["databaseMode"].Equals("external", StringComparison.OrdinalIgnoreCase) &&
            (overrides is null || !overrides.ContainsKey("databaseSslMode"))) options["databaseSslMode"] = "require";

        var protectedValues = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase)
        {
            ["agentTokenKey"] = NewUrlSafeSecret(32),
            ["identityKey"] = NewUrlSafeSecret(32),
            ["adminPassword"] = "Sv!9-" + NewUrlSafeSecret(20),
            ["databasePassword"] = string.Empty,
        };
        var suppliedPassword = secrets?.GetValueOrDefault("adminPassword") ?? string.Empty;
        var confirmation = secrets?.GetValueOrDefault("adminPasswordConfirmation") ?? string.Empty;
        var generatedPassword = options["operation"].Equals("install", StringComparison.OrdinalIgnoreCase) && string.IsNullOrWhiteSpace(suppliedPassword);
        var confirmationValid = generatedPassword || string.Equals(suppliedPassword, confirmation, StringComparison.Ordinal);
        foreach (var pair in secrets ?? new Dictionary<string, string>())
        {
            if (pair.Key.Equals("adminPasswordConfirmation", StringComparison.OrdinalIgnoreCase)) continue;
            if (pair.Key.Equals("adminPassword", StringComparison.OrdinalIgnoreCase) && generatedPassword) continue;
            protectedValues[pair.Key] = pair.Value;
        }
        if (!options["operation"].Equals("install", StringComparison.OrdinalIgnoreCase))
            protectedValues["adminPassword"] = string.Empty;
        options["adminPasswordGenerated"] = generatedPassword ? "true" : "false";
        options["mustChangePassword"] = generatedPassword ? "true" : "false";
        options["adminPasswordConfirmationValid"] = confirmationValid ? "true" : "false";

        var suppliedDatabasePassword = secrets?.GetValueOrDefault("databasePassword") ?? string.Empty;
        var databaseConfirmation = secrets?.GetValueOrDefault("databasePasswordConfirmation") ?? string.Empty;
        var operationPreservesCredentials = !options["operation"].Equals("install", StringComparison.OrdinalIgnoreCase);
        var externalDatabase = options["databaseMode"].Equals("external", StringComparison.OrdinalIgnoreCase);
        var manualDatabasePassword = IsManualDatabasePassword(options["databasePasswordMode"]) || externalDatabase;
        var generatedDatabasePassword = !operationPreservesCredentials && !manualDatabasePassword;
        protectedValues["databasePassword"] = generatedDatabasePassword
            ? "Db!9-" + NewUrlSafeSecret(24)
            : suppliedDatabasePassword;
        protectedValues.Remove("databasePasswordConfirmation");
        options["databasePasswordGenerated"] = generatedDatabasePassword ? "true" : "false";
        options["databasePasswordConfirmationValid"] = (!manualDatabasePassword ||
            string.Equals(suppliedDatabasePassword, databaseConfirmation, StringComparison.Ordinal)) ? "true" : "false";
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
        var operation = plan.Options.GetValueOrDefault("operation", "install");
        var isNewInstall = operation.Equals("install", StringComparison.OrdinalIgnoreCase);
        if (isNewInstall && !plan.Options.GetValueOrDefault("adminPasswordConfirmationValid", "true").Equals("true", StringComparison.OrdinalIgnoreCase))
            return ValidationResult.Failure("A confirmação da senha inicial não confere.");
        if (isNewInstall && plan.Options.GetValueOrDefault("adminPasswordGenerated")?.Equals("false", StringComparison.OrdinalIgnoreCase) == true &&
            !PasswordMeetsPolicy(plan.Secrets.GetValueOrDefault("adminPassword") ?? string.Empty))
            return ValidationResult.Failure("A senha inicial deve ter 12 caracteres, maiúscula, minúscula, número e símbolo.");
        var databasePassword = plan.Secrets.GetValueOrDefault("databasePassword") ?? string.Empty;
        var manualDatabasePassword = IsManualDatabasePassword(plan.Options.GetValueOrDefault("databasePasswordMode", "automatic")) ||
            string.Equals(plan.Options.GetValueOrDefault("databaseMode"), "external", StringComparison.OrdinalIgnoreCase);
        if (isNewInstall && manualDatabasePassword && string.IsNullOrWhiteSpace(databasePassword))
            return ValidationResult.Failure("Informe a senha do PostgreSQL.");
        if (isNewInstall && manualDatabasePassword &&
            !plan.Options.GetValueOrDefault("databasePasswordConfirmationValid", "false").Equals("true", StringComparison.OrdinalIgnoreCase))
            return ValidationResult.Failure("A confirmação da senha do PostgreSQL não confere.");
        if (isNewInstall && manualDatabasePassword && !PasswordMeetsPolicy(databasePassword))
            return ValidationResult.Failure("A senha do PostgreSQL deve ter 12 caracteres, maiúscula, minúscula, número e símbolo.");
        if (LionTlsMaterial.IsCompanyMode(plan.Options.GetValueOrDefault("tlsCertificateMode")))
        {
            try
            {
                LionTlsMaterial.FromPfx(
                    plan.Options.GetValueOrDefault("tlsPfxPath") ?? string.Empty,
                    plan.Secrets.GetValueOrDefault("tlsPfxPassword") ?? string.Empty,
                    DateTimeOffset.UtcNow);
            }
            catch (LionTlsException error)
            {
                return ValidationResult.Failure(error.Message);
            }
            catch (CryptographicException)
            {
                return ValidationResult.Failure("Não foi possível ler o certificado da empresa.");
            }
        }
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

    public static ValidationResult ValidateBeforeInstallation(InstallPlan plan) =>
        plan.Mode == InstallMode.Express
            ? Validate(plan, _ => false)
            : ValidateForMachine(plan);

    public static ValidationResult ValidateBeforeInstallation(InstallPlan plan, Func<int, bool> isPortOccupied) =>
        plan.Mode == InstallMode.Express
            ? Validate(plan, _ => false)
            : Validate(plan, isPortOccupied);

    public static InstallerViewModel CreateExperience(
        Func<int, bool>? isPortAvailable = null,
        LionInstalledState? installedState = null)
    {
        var availability = isPortAvailable ?? (port => !IsPortOccupied(port));
        var resolutionResult = LionPortAllocator.Resolve(availability);
        var resolvedPorts = resolutionResult.Resolution ?? new LionPortResolution(
            new PortSelection(9000, 9000),
            new PortSelection(5432, 5432));
        var availabilityNotice = resolutionResult.Succeeded
            ? string.Empty
            : "A disponibilidade será confirmada novamente antes da instalação.";
        var defaultPath = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ProgramFiles), "Savannaz", "Lion");
        var isLifecycleOperation = installedState is { IsExisting: true };

        var mode = new InstallerStepViewModel("mode", "Como deseja instalar?", "Escolha rapidez ou controle detalhado.", () => ValidationResult.Success, "Experiência");
        mode.Fields.Add(Choice("installMode", "Modo de instalação", "Expressa", "Expressa", "Personalizada"));

        var automatic = new InstallerStepViewModel("automatic", "Configuração automática", "Tudo pronto para instalar sem preenchimento.", () => ValidationResult.Success, "Padrões seguros", InstallerStepScope.Express);
        automatic.Fields.Add(ReadOnly("installPath", "Local da instalação", defaultPath));
        automatic.Fields.Add(ReadOnly("databaseMode", "Banco de dados", "PostgreSQL local gerenciado"));
        automatic.Fields.Add(ReadOnly("httpPort", "Porta do SAVANNAZ Lion", resolvedPorts.Http.EffectivePort.ToString(), availabilityNotice.Length > 0 ? availabilityNotice : PortDescription(resolvedPorts.Http)));
        automatic.Fields.Add(ReadOnly("databasePort", "Porta do PostgreSQL", resolvedPorts.Database.EffectivePort.ToString(), availabilityNotice.Length > 0 ? availabilityNotice : PortDescription(resolvedPorts.Database)));
        automatic.Fields.Add(ReadOnly("adminUsername", "Usuário inicial", "superadmin"));
        automatic.Fields.Add(ReadOnly("tlsCertificateMode", "Comunicação segura", "HTTPS com certificado automático"));
        automatic.Fields.Add(Field("adminPassword", "Senha inicial personalizada (opcional)", string.Empty, "Deixe vazia para gerar uma senha forte automaticamente.", secret: true));
        automatic.Fields.Add(Field("adminPasswordConfirmation", "Confirmar senha personalizada", string.Empty, "Preencha somente quando definir sua própria senha.", secret: true));

        var destination = new InstallerStepViewModel("destination", "Onde instalar?", "Escolha uma pasta local segura para os binários do SAVANNAZ Lion.", () => ValidationResult.Success, "Destino", InstallerStepScope.Custom);
        destination.Fields.Add(Field("installPath", "Pasta de instalação", defaultPath, "São necessários pelo menos 2 GB livres.", required: true, presentation: InstallerFieldPresentation.Path));

        var network = new InstallerStepViewModel("network", "Rede e acesso", "Defina as portas locais usadas pelo Control Room e pelo banco gerenciado.", () => ValidationResult.Success, "Conectividade", InstallerStepScope.Custom);
        network.Fields.Add(Field("httpPort", "Porta do SAVANNAZ Lion", "9000", "Disponibiliza a interface e a API na rede autorizada.", required: true));
        network.Fields.Add(Field("databasePort", "Porta PostgreSQL", "5432", "Usada pelo banco local ou pela conexão externa.", required: true));

        var security = new InstallerStepViewModel("security", "Comunicação segura (HTTPS)", "Toda a comunicação do Lion com navegadores e Devices é criptografada.", () => ValidationResult.Success, "Certificado", InstallerStepScope.Custom);
        security.Fields.Add(Choice("tlsCertificateMode", "Certificado HTTPS", "Automático (autoassinado)", "Automático (autoassinado)", "Certificado da empresa (.pfx)"));
        security.Fields.Add(Field("tlsPfxPath", "Arquivo .pfx da empresa", string.Empty, "Caminho completo, por exemplo C:\\Certificados\\lion.pfx. Usado somente com certificado da empresa (CA do Active Directory)."));
        security.Fields.Add(Field("tlsPfxPassword", "Senha do .pfx", string.Empty, "Usada apenas durante a instalação; não é gravada.", secret: true));

        var database = new InstallerStepViewModel("database", "Dados e credenciais", "Use PostgreSQL gerenciado neste servidor ou conecte uma instância existente.", () => ValidationResult.Success, "Persistência", InstallerStepScope.Custom);
        database.Fields.Add(Choice("databaseMode", "Origem do banco", "local", "local", "external"));
        database.Fields.Add(Field("databaseHost", "Servidor", "127.0.0.1", "Para banco local, mantenha o endereço de loopback.", required: true));
        database.Fields.Add(Field("databaseName", "Banco", "savannaz", required: true));
        database.Fields.Add(Field("databaseUser", "Usuário", "savannaz", required: true));
        database.Fields.Add(Choice("databasePasswordMode", "Credencial do PostgreSQL", "Gerar automaticamente", "Gerar automaticamente", "Definir agora"));
        database.Fields.Add(Field("databasePassword", "Senha do PostgreSQL", string.Empty, "No modo automático, o instalador gera e apresenta a senha ao concluir.", secret: true));
        database.Fields.Add(Field("databasePasswordConfirmation", "Confirmar senha do PostgreSQL", string.Empty, "Obrigatória ao definir a senha manualmente.", secret: true));

        var identity = new InstallerStepViewModel("identity", "Administração inicial", "Configure o primeiro acesso ao ambiente.", () => ValidationResult.Success, "Identidade", InstallerStepScope.Custom);
        identity.Fields.Add(Field("adminUsername", "Usuário superadministrador", "superadmin", required: true));
        identity.Fields.Add(Field("adminPassword", "Senha inicial personalizada (opcional)", string.Empty, "Se ficar vazia, o instalador gera uma credencial forte e a exibe uma única vez.", secret: true));
        identity.Fields.Add(Field("adminPasswordConfirmation", "Confirmar senha personalizada", string.Empty, "Repita a senha escolhida ou mantenha ambos os campos vazios.", secret: true));

        var steps = new List<InstallerStepViewModel>();
        if (isLifecycleOperation)
        {
            var actionTitle = installedState!.Action switch
            {
                LionLifecycleAction.Update => "Atualização encontrada",
                LionLifecycleAction.Repair => "Reparar instalação",
                LionLifecycleAction.DowngradeBlocked => "Versão mais recente instalada",
                _ => "Instalações conflitantes",
            };
            var actionDescription = installedState.Action switch
            {
                LionLifecycleAction.Update => "Atualize os componentes preservando dados, portas e credenciais.",
                LionLifecycleAction.Repair => "Restaure os componentes desta versão preservando todos os dados.",
                _ => installedState.SafeMessage,
            };
            var lifecycle = new InstallerStepViewModel(
                "lifecycle",
                actionTitle,
                actionDescription,
                () => installedState.IsBlocked ? ValidationResult.Failure(installedState.SafeMessage) : ValidationResult.Success,
                "Ciclo de vida");
            lifecycle.Fields.Add(ReadOnly("installedVersion", "Versão instalada", installedState.InstalledVersion?.ToString() ?? "Não identificada"));
            lifecycle.Fields.Add(ReadOnly("packageVersion", "Versão deste pacote", installedState.PackageVersion.ToString()));
            lifecycle.Fields.Add(ReadOnly("lifecycleAction", "Ação", installedState.Action == LionLifecycleAction.Update ? "Atualizar preservando dados" : installedState.Action == LionLifecycleAction.Repair ? "Reparar preservando dados" : "Operação bloqueada"));
            steps.Add(lifecycle);

            automatic = new InstallerStepViewModel("automatic", "Configuração preservada", "A operação usa o ambiente existente sem criar uma segunda instalação.", () => ValidationResult.Success, "Topologia existente", InstallerStepScope.Express);
            automatic.Fields.Add(ReadOnly("installPath", "Local da instalação", installedState.InstallPath));
            automatic.Fields.Add(ReadOnly("databaseMode", "Banco de dados", installedState.DatabaseMode));
            automatic.Fields.Add(ReadOnly("httpPort", "Porta do SAVANNAZ Lion", installedState.HttpPort.ToString()));
            automatic.Fields.Add(ReadOnly("databasePort", "Porta do PostgreSQL", installedState.DatabasePort.ToString()));
            automatic.Fields.Add(ReadOnly("databaseUser", "Usuário do PostgreSQL", installedState.DatabaseUser));
            steps.Add(automatic);
        }
        else
        {
            steps.AddRange(new[] { mode, automatic, destination, network, security, database, identity });
        }

        InstallerViewModel? viewModel = null;
        var review = new InstallerStepViewModel("review", isLifecycleOperation ? "Pronto para continuar" : "Pronto para implantar", "As configurações serão validadas novamente antes de qualquer alteração. Dados existentes são preservados.", () =>
        {
            var plan = FromViewModel(viewModel!, clearSecrets: false);
            return ValidateForMachine(plan);
        }, "Revisão");
        steps.Add(review);
        steps.Add(new InstallerStepViewModel("progress", isLifecycleOperation ? "Atualizando o ambiente" : "Implantando o ambiente", "Acompanhe cada validação e serviço configurado.", () => ValidationResult.Success, "Instalação"));
        steps.Add(new InstallerStepViewModel("completion", "Ambiente preparado", "Consulte os acessos e o resumo técnico da instalação.", () => ValidationResult.Success, "Conclusão"));
        viewModel = new InstallerViewModel(steps, !SystemParameters.ClientAreaAnimation, "SAVANNAZ Lion", "Control Room on-premises · seguro, observável e sob seu controle");
        if (isLifecycleOperation)
        {
            viewModel.SetOption("operation", installedState!.Operation);
            viewModel.SetOption("databaseHost", "127.0.0.1");
            viewModel.SetOption("databaseName", "savannaz");
            viewModel.SetOption("databaseSslMode", installedState.DatabaseMode.Equals("local", StringComparison.OrdinalIgnoreCase) ? "disable" : "require");
            viewModel.SetOption("serviceAccount", "LocalSystem");
            viewModel.SetOption("adminUsername", "superadmin");
            viewModel.SetOption("databasePasswordMode", "preserve");
            viewModel.SetSecret("databasePassword", installedState.DatabasePassword);
            viewModel.SetSecret("adminPassword", string.Empty);
        }
        viewModel.SelectMode(InstallMode.Express);
        return viewModel;
    }

    public static InstallPlan FromViewModel(InstallerViewModel viewModel, bool clearSecrets = true)
    {
        var modeValue = viewModel.Steps.SelectMany(step => step.Fields).FirstOrDefault(field => field.Key == "installMode")?.Value ?? "Expressa";
        var mode = viewModel.SelectedMode ??
                   (modeValue.Equals("Personalizada", StringComparison.OrdinalIgnoreCase) ? InstallMode.Custom : InstallMode.Express);
        var captured = viewModel.BuildPlan(InstallerProduct.Lion, mode, clearSecrets);
        var options = captured.Options.ToDictionary(pair => pair.Key, pair => pair.Value, StringComparer.OrdinalIgnoreCase);
        if (mode == InstallMode.Custom && !string.IsNullOrWhiteSpace(options.GetValueOrDefault("installPath")))
        {
            try { options["installPath"] = Path.GetFullPath(options["installPath"]).TrimEnd(Path.DirectorySeparatorChar); }
            catch (Exception error) when (error is ArgumentException or NotSupportedException or PathTooLongException) { }
        }
        return Create(mode, options, captured.Secrets);
    }

    private static InstallerFieldViewModel Field(string key, string label, string value, string description = "", bool required = false, bool secret = false, InstallerFieldPresentation presentation = InstallerFieldPresentation.Text) =>
        new() { Key = key, Label = label, Value = value, Description = description, IsRequired = required, IsSecret = secret, Presentation = secret ? InstallerFieldPresentation.Secret : presentation };

    private static InstallerFieldViewModel ReadOnly(string key, string label, string value, string description = "") =>
        Field(key, label, value, description, presentation: InstallerFieldPresentation.ReadOnly);

    private static InstallerFieldViewModel Choice(string key, string label, string value, params string[] choices)
    {
        var field = Field(key, label, value, required: true, presentation: InstallerFieldPresentation.Choice);
        foreach (var choice in choices) field.Choices.Add(choice);
        return field;
    }

    private static string PortDescription(PortSelection selection) => selection.Changed
        ? $"A porta {selection.PreferredPort} está ocupada; o instalador utilizará {selection.EffectivePort}."
        : "Porta recomendada disponível.";

    private static bool TryPort(InstallPlan plan, string key, out int value) =>
        int.TryParse(plan.Options.GetValueOrDefault(key), out value);

    private static bool PasswordMeetsPolicy(string value) =>
        value.Length >= 12 &&
        System.Text.Encoding.UTF8.GetByteCount(value) <= 72 &&
        value.Any(char.IsUpper) && value.Any(char.IsLower) &&
        value.Any(char.IsDigit) && value.Any(character => !char.IsLetterOrDigit(character));

    private static bool IsManualDatabasePassword(string? value) =>
        value?.Equals("manual", StringComparison.OrdinalIgnoreCase) == true ||
        value?.Equals("Definir agora", StringComparison.OrdinalIgnoreCase) == true;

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
