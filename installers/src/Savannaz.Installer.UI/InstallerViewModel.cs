using System.Collections.ObjectModel;
using System.ComponentModel;
using System.Runtime.CompilerServices;
using System.Windows.Input;
using Savannaz.Installer.Core;

namespace Savannaz.Installer.UI;

public enum InstallerStepState { Pending, Current, Complete }
public enum InstallerStepScope { All, Express, Custom }
public enum InstallerFieldPresentation { Text, Secret, Choice, ReadOnly, Path }
public enum InstallerRunState { Configuring, Installing, ReportPending, Complete, Failed }

public sealed class InstallerFieldViewModel : ObservableObject
{
    private string _value = string.Empty;

    public required string Key { get; init; }
    public required string Label { get; init; }
    public string Description { get; init; } = string.Empty;
    public string Placeholder { get; init; } = string.Empty;
    public bool IsSecret { get; init; }
    public bool IsRequired { get; init; }
    public InstallerFieldPresentation Presentation { get; init; } = InstallerFieldPresentation.Text;
    public ObservableCollection<string> Choices { get; } = [];
    public bool HasChoices => Choices.Count > 0;

    public string Value
    {
        get => _value;
        set => SetField(ref _value, value);
    }

    public void ClearSecret()
    {
        if (IsSecret) Value = string.Empty;
    }
}

public sealed class InstallerStepViewModel : ObservableObject
{
    private InstallerStepState _state;
    private readonly Func<ValidationResult> _validate;

    public InstallerStepViewModel(
        string id,
        string title,
        string description,
        Func<ValidationResult> validate,
        string eyebrow = "Configuração",
        InstallerStepScope scope = InstallerStepScope.All)
    {
        Id = id;
        Title = title;
        Description = description;
        Eyebrow = eyebrow;
        Scope = scope;
        _validate = validate;
    }

    public string Id { get; }
    public string Title { get; }
    public string Description { get; }
    public string Eyebrow { get; }
    public InstallerStepScope Scope { get; }
    public ObservableCollection<InstallerFieldViewModel> Fields { get; } = [];

    public InstallerStepState State
    {
        get => _state;
        internal set => SetField(ref _state, value);
    }

    public ValidationResult Validate()
    {
        var missing = Fields.FirstOrDefault(field => field.IsRequired && string.IsNullOrWhiteSpace(field.Value));
        return missing is not null
            ? ValidationResult.Failure($"Preencha {missing.Label.ToLowerInvariant()} para continuar.")
            : _validate();
    }
}

public sealed class InstallerViewModel : ObservableObject
{
    private readonly Dictionary<string, string> _options = new(StringComparer.OrdinalIgnoreCase);
    private readonly Dictionary<string, string> _secrets = new(StringComparer.OrdinalIgnoreCase);
    private int _currentStepIndex;
    private string _validationMessage = string.Empty;
    private bool _isBusy;
    private int _progress;
    private string _progressMessage = string.Empty;
    private InstallMode? _selectedMode;
    private InstallerRunState _runState = InstallerRunState.Configuring;
    private string _installPath = string.Empty;
    private string _applicationUrl = string.Empty;
    private string _summaryPath = string.Empty;
    private string _installationReference = string.Empty;
    private string _initialUsername = string.Empty;
    private string _initialPassword = string.Empty;
    private bool _initialPasswordGenerated;
    private bool _initialPasswordVisible;
    private bool _credentialsAcknowledged;
    private string _databaseUsername = string.Empty;
    private string _databasePassword = string.Empty;
    private bool _databasePasswordGenerated;
    private bool _databasePasswordVisible;
    private bool _databaseCredentialsAcknowledged;

    public InstallerViewModel(
        IEnumerable<InstallerStepViewModel> steps,
        bool reducedMotion,
        string productName = "SAVANNAZ",
        string productSubtitle = "Instalação segura e assistida")
    {
        Steps = new ObservableCollection<InstallerStepViewModel>(steps);
        if (Steps.Count == 0) throw new ArgumentException("Informe ao menos uma etapa.", nameof(steps));
        VisibleSteps = new ObservableCollection<InstallerStepViewModel>(Steps);
        ReducedMotion = reducedMotion;
        ProductName = productName;
        ProductSubtitle = productSubtitle;
        NextCommand = new RelayCommand(Next, () => !IsBusy);
        BackCommand = new RelayCommand(Back, () => CurrentStepIndex > 0 && !IsBusy);
        RefreshStates();
    }

    public string ProductName { get; }
    public string ProductSubtitle { get; }
    public string CompletionTitle => $"O {ProductName} está pronto para operar.";
    public string OpenApplicationLabel => $"Abrir {ProductName}";
    public ObservableCollection<InstallerStepViewModel> Steps { get; }
    public ObservableCollection<InstallerStepViewModel> VisibleSteps { get; }
    public InstallerStepViewModel CurrentStep => VisibleSteps[CurrentStepIndex];
    public bool ReducedMotion { get; }
    public bool UseMotion => !ReducedMotion;
    public IReadOnlyDictionary<string, string> Options => _options;
    public IReadOnlyCollection<string> SecretKeys => _secrets.Keys;
    public ICommand NextCommand { get; }
    public ICommand BackCommand { get; }
    public bool IsLastStep => CurrentStepIndex == VisibleSteps.Count - 1;
    public bool IsReadyToInstall => CurrentStep.Id.Equals("review", StringComparison.OrdinalIgnoreCase);
    public bool CanNavigate => RunState is InstallerRunState.Configuring or InstallerRunState.Failed;
    public string NextLabel => IsReadyToInstall
        ? _options.GetValueOrDefault("operation") switch
        {
            "update" => "Atualizar",
            "repair" => "Reparar",
            _ => "Instalar",
        }
        : "Avançar";

    public int CurrentStepIndex
    {
        get => _currentStepIndex;
        private set
        {
            if (!SetField(ref _currentStepIndex, value)) return;
            OnPropertyChanged(nameof(CurrentStep));
            OnPropertyChanged(nameof(IsLastStep));
            OnPropertyChanged(nameof(IsReadyToInstall));
            OnPropertyChanged(nameof(NextLabel));
            RefreshStates();
            CommandManager.InvalidateRequerySuggested();
        }
    }

    public string ValidationMessage
    {
        get => _validationMessage;
        private set => SetField(ref _validationMessage, value);
    }

    public bool IsBusy
    {
        get => _isBusy;
        set
        {
            if (SetField(ref _isBusy, value)) CommandManager.InvalidateRequerySuggested();
        }
    }

    public int Progress { get => _progress; set => SetField(ref _progress, value); }
    public string ProgressMessage { get => _progressMessage; set => SetField(ref _progressMessage, value); }
    public string InstallPath { get => _installPath; private set => SetField(ref _installPath, value); }
    public string ApplicationUrl { get => _applicationUrl; private set => SetField(ref _applicationUrl, value); }
    public string SummaryPath { get => _summaryPath; private set => SetField(ref _summaryPath, value); }
    public string InstallationReference { get => _installationReference; private set => SetField(ref _installationReference, value); }
    public string InitialUsername { get => _initialUsername; private set => SetField(ref _initialUsername, value); }
    public string DisplayedInitialPassword => InitialPasswordVisible
        ? _initialPassword
        : new string('•', Math.Clamp(_initialPassword.Length, 8, 18));
    public bool HasInitialAccess => !string.IsNullOrWhiteSpace(_initialUsername) && !string.IsNullOrEmpty(_initialPassword);
    public bool InitialPasswordGenerated { get => _initialPasswordGenerated; private set => SetField(ref _initialPasswordGenerated, value); }
    public bool InitialPasswordVisible
    {
        get => _initialPasswordVisible;
        private set
        {
            if (!SetField(ref _initialPasswordVisible, value)) return;
            OnPropertyChanged(nameof(DisplayedInitialPassword));
        }
    }
    public bool CredentialsAcknowledged
    {
        get => _credentialsAcknowledged;
        set
        {
            if (!SetField(ref _credentialsAcknowledged, value)) return;
            OnPropertyChanged(nameof(CanFinish));
        }
    }
    public string DatabaseUsername { get => _databaseUsername; private set => SetField(ref _databaseUsername, value); }
    public string DisplayedDatabasePassword => DatabasePasswordVisible
        ? _databasePassword
        : new string('•', Math.Clamp(_databasePassword.Length, 8, 18));
    public bool HasDatabaseAccess => !string.IsNullOrWhiteSpace(_databaseUsername) && !string.IsNullOrEmpty(_databasePassword);
    public bool DatabasePasswordGenerated { get => _databasePasswordGenerated; private set => SetField(ref _databasePasswordGenerated, value); }
    public bool DatabasePasswordVisible
    {
        get => _databasePasswordVisible;
        private set
        {
            if (!SetField(ref _databasePasswordVisible, value)) return;
            OnPropertyChanged(nameof(DisplayedDatabasePassword));
        }
    }
    public bool DatabaseCredentialsAcknowledged
    {
        get => _databaseCredentialsAcknowledged;
        set
        {
            if (!SetField(ref _databaseCredentialsAcknowledged, value)) return;
            OnPropertyChanged(nameof(CanFinish));
        }
    }
    public InstallMode? SelectedMode => _selectedMode;
    public InstallerRunState RunState
    {
        get => _runState;
        set
        {
            if (!SetField(ref _runState, value)) return;
            OnPropertyChanged(nameof(CanFinish));
            OnPropertyChanged(nameof(CanNavigate));
        }
    }
    public bool CanFinish => RunState == InstallerRunState.Complete &&
        (!HasInitialAccess || !InitialPasswordGenerated || CredentialsAcknowledged) &&
        (!HasDatabaseAccess || !DatabasePasswordGenerated || DatabaseCredentialsAcknowledged);

    public void SetInitialAccess(string username, string password, bool generated)
    {
        _initialPassword = password;
        InitialUsername = username;
        InitialPasswordGenerated = generated;
        InitialPasswordVisible = false;
        CredentialsAcknowledged = !generated;
        OnPropertyChanged(nameof(DisplayedInitialPassword));
        OnPropertyChanged(nameof(HasInitialAccess));
        OnPropertyChanged(nameof(CanFinish));
    }

    public void ToggleInitialPasswordVisibility() => InitialPasswordVisible = !InitialPasswordVisible;

    public string CopyInitialPassword() => _initialPassword;

    public void SetDatabaseAccess(string username, string password, bool generated)
    {
        _databasePassword = password;
        DatabaseUsername = username;
        DatabasePasswordGenerated = generated;
        DatabasePasswordVisible = false;
        DatabaseCredentialsAcknowledged = !generated;
        OnPropertyChanged(nameof(DisplayedDatabasePassword));
        OnPropertyChanged(nameof(HasDatabaseAccess));
        OnPropertyChanged(nameof(CanFinish));
    }

    public void ToggleDatabasePasswordVisibility() => DatabasePasswordVisible = !DatabasePasswordVisible;

    public string CopyDatabasePassword() => _databasePassword;

    public void ClearInitialAccess()
    {
        _initialPassword = string.Empty;
        InitialUsername = string.Empty;
        InitialPasswordVisible = false;
        CredentialsAcknowledged = false;
        OnPropertyChanged(nameof(DisplayedInitialPassword));
        OnPropertyChanged(nameof(HasInitialAccess));
        OnPropertyChanged(nameof(CanFinish));
    }

    public void ClearDatabaseAccess()
    {
        _databasePassword = string.Empty;
        DatabaseUsername = string.Empty;
        DatabasePasswordVisible = false;
        DatabaseCredentialsAcknowledged = false;
        OnPropertyChanged(nameof(DisplayedDatabasePassword));
        OnPropertyChanged(nameof(HasDatabaseAccess));
        OnPropertyChanged(nameof(CanFinish));
    }

    public void SetOption(string key, string value)
    {
        _options[key] = value;
        if (key.Equals("operation", StringComparison.OrdinalIgnoreCase)) OnPropertyChanged(nameof(NextLabel));
    }
    public void SetSecret(string key, string value) => _secrets[key] = value;

    public void SelectMode(InstallMode mode)
    {
        _selectedMode = mode;
        OnPropertyChanged(nameof(SelectedMode));
        VisibleSteps.Clear();
        foreach (var step in Steps.Where(step => AppliesTo(step.Scope, mode))) VisibleSteps.Add(step);
        CurrentStepIndex = 0;
        OnPropertyChanged(nameof(CurrentStep));
        OnPropertyChanged(nameof(IsLastStep));
        OnPropertyChanged(nameof(IsReadyToInstall));
        OnPropertyChanged(nameof(NextLabel));
        RefreshStates();
    }

    public void BeginInstallation(string message)
    {
        RunState = InstallerRunState.Installing;
        IsBusy = true;
        Progress = 0;
        ProgressMessage = message;
        MoveToStep("progress");
    }

    public void ApplyInstallationOutcome(
        InstallerRunState state,
        string installPath,
        string applicationUrl,
        string summaryPath,
        string reference,
        string message)
    {
        InstallPath = installPath;
        ApplicationUrl = applicationUrl;
        SummaryPath = summaryPath;
        InstallationReference = reference;
        ProgressMessage = message;
        Progress = state == InstallerRunState.Complete ? 100 : Progress;
        RunState = state;
        IsBusy = false;
        if (state is InstallerRunState.Complete or InstallerRunState.ReportPending)
            MoveToStep("completion");
        else if (state == InstallerRunState.Failed)
            MoveToStep("review");
    }

    public void Next()
    {
        var validation = CurrentStep.Validate();
        if (!validation.IsValid)
        {
            ValidationMessage = validation.Message;
            return;
        }
        ValidationMessage = string.Empty;
        CaptureFields();
        if (CurrentStep.Id.Equals("mode", StringComparison.OrdinalIgnoreCase) &&
            _options.TryGetValue("installMode", out var selected))
            SelectMode(selected.Equals("Personalizada", StringComparison.OrdinalIgnoreCase) ? InstallMode.Custom : InstallMode.Express);
        if (!IsLastStep) CurrentStepIndex++;
    }

    public void Back()
    {
        ValidationMessage = string.Empty;
        CaptureFields();
        if (CurrentStepIndex > 0) CurrentStepIndex--;
    }

    public InstallPlan BuildPlan(InstallerProduct product, InstallMode mode, bool clearSecrets = true)
    {
        CaptureFields();
        var plan = InstallPlan.Create(product, mode, _options, _secrets);
        if (clearSecrets)
        {
            _secrets.Clear();
            foreach (var field in Steps.SelectMany(step => step.Fields)) field.ClearSecret();
            OnPropertyChanged(nameof(SecretKeys));
        }
        return plan;
    }

    private void CaptureFields()
    {
        foreach (var field in VisibleSteps.SelectMany(step => step.Fields))
        {
            if (field.IsSecret) _secrets[field.Key] = field.Value;
            else _options[field.Key] = field.Value;
        }
    }

    private void MoveToStep(string id)
    {
        var index = VisibleSteps
            .Select((step, index) => new { step.Id, Index = index })
            .FirstOrDefault(candidate => candidate.Id.Equals(id, StringComparison.OrdinalIgnoreCase))?.Index;
        if (index is not null) CurrentStepIndex = index.Value;
    }

    private void RefreshStates()
    {
        for (var index = 0; index < VisibleSteps.Count; index++)
            VisibleSteps[index].State = index < CurrentStepIndex
                ? InstallerStepState.Complete
                : index == CurrentStepIndex ? InstallerStepState.Current : InstallerStepState.Pending;
    }

    private static bool AppliesTo(InstallerStepScope scope, InstallMode mode) =>
        scope == InstallerStepScope.All ||
        scope == InstallerStepScope.Express && mode == InstallMode.Express ||
        scope == InstallerStepScope.Custom && mode == InstallMode.Custom;
}

public abstract class ObservableObject : INotifyPropertyChanged
{
    public event PropertyChangedEventHandler? PropertyChanged;

    protected bool SetField<T>(ref T field, T value, [CallerMemberName] string? name = null)
    {
        if (EqualityComparer<T>.Default.Equals(field, value)) return false;
        field = value;
        OnPropertyChanged(name);
        return true;
    }

    protected void OnPropertyChanged([CallerMemberName] string? name = null) =>
        PropertyChanged?.Invoke(this, new PropertyChangedEventArgs(name));
}

internal sealed class RelayCommand(Action execute, Func<bool>? canExecute = null) : ICommand
{
    public bool CanExecute(object? parameter) => canExecute?.Invoke() ?? true;
    public void Execute(object? parameter) => execute();
    public event EventHandler? CanExecuteChanged
    {
        add => CommandManager.RequerySuggested += value;
        remove => CommandManager.RequerySuggested -= value;
    }
}
