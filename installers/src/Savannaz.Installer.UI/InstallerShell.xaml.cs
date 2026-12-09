using System.Diagnostics;
using System.IO;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;
using Microsoft.Win32;

namespace Savannaz.Installer.UI;

public partial class InstallerShell : Window
{
    public InstallerShell(InstallerViewModel viewModel)
    {
        InitializeComponent();
        DataContext = viewModel;
    }

    public event EventHandler? InstallRequested;
    public event EventHandler<InstallerPathSelectedEventArgs>? InstallPathSelected;
    public event EventHandler? OpenApplicationRequested;
    public event EventHandler? OpenInstallFolderRequested;
    public event EventHandler? OpenSummaryRequested;
    public event EventHandler? RetrySummaryRequested;
    public event EventHandler? FinishRequested;

    private InstallerViewModel ViewModel => (InstallerViewModel)DataContext;

    private void Header_MouseLeftButtonDown(object sender, MouseButtonEventArgs e)
    {
        if (e.ButtonState == MouseButtonState.Pressed) DragMove();
    }

    private void Minimize_Click(object sender, RoutedEventArgs e) => WindowState = WindowState.Minimized;
    private void Close_Click(object sender, RoutedEventArgs e)
    {
        if (ViewModel.IsBusy)
        {
            InstallerDialog.Show(
                this,
                "Instalação protegida em andamento",
                "Aguarde a conclusão ou a reversão segura antes de fechar o instalador.",
                InstallerDialogTone.Warning);
            return;
        }
        if (ViewModel.RunState == InstallerRunState.ReportPending)
        {
            InstallerDialog.Show(
                this,
                "Resumo da instalação pendente",
                "Gere o resumo técnico antes de finalizar. O ambiente já está operacional e não será revertido.",
                InstallerDialogTone.Warning);
            return;
        }
        if (ViewModel.HasInitialAccess && ViewModel.InitialPasswordGenerated && !ViewModel.CredentialsAcknowledged)
        {
            InstallerDialog.Show(
                this,
                "Salve a credencial inicial",
                "Copie a senha gerada e confirme que ela foi salva antes de fechar. Ela não consta no PDF nem nos logs.",
                InstallerDialogTone.Warning);
            return;
        }
        if (ViewModel.HasDatabaseAccess && ViewModel.DatabasePasswordGenerated && !ViewModel.DatabaseCredentialsAcknowledged)
        {
            InstallerDialog.Show(
                this,
                "Salve a credencial do PostgreSQL",
                "Copie a senha do banco e confirme que ela foi salva antes de fechar. Ela não consta no PDF nem nos logs.",
                InstallerDialogTone.Warning);
            return;
        }

        Close();
    }

    private void Next_Click(object sender, RoutedEventArgs e)
    {
        if (ViewModel.IsReadyToInstall)
        {
            InstallRequested?.Invoke(this, EventArgs.Empty);
            return;
        }
        if (!ViewModel.IsLastStep)
        {
            ViewModel.Next();
            return;
        }
    }

    private void BrowsePath_Click(object sender, RoutedEventArgs e)
    {
        if (sender is not FrameworkElement { DataContext: InstallerFieldViewModel field }) return;
        var dialog = new OpenFolderDialog
        {
            Title = $"Escolha o destino do {ViewModel.ProductName}",
            InitialDirectory = field.Value,
            Multiselect = false,
        };
        if (dialog.ShowDialog(this) != true) return;
        field.Value = dialog.FolderName;
        InstallPathSelected?.Invoke(this, new InstallerPathSelectedEventArgs(dialog.FolderName));
    }

    private void OpenApplication_Click(object sender, RoutedEventArgs e)
    {
        if (OpenKnownTarget(ViewModel.ApplicationUrl, CompletionTarget.Application))
            OpenApplicationRequested?.Invoke(this, EventArgs.Empty);
    }

    private void OpenInstallFolder_Click(object sender, RoutedEventArgs e)
    {
        if (OpenKnownTarget(ViewModel.InstallPath, CompletionTarget.InstallFolder))
            OpenInstallFolderRequested?.Invoke(this, EventArgs.Empty);
    }

    private void OpenSummary_Click(object sender, RoutedEventArgs e)
    {
        if (OpenKnownTarget(ViewModel.SummaryPath, CompletionTarget.Summary))
            OpenSummaryRequested?.Invoke(this, EventArgs.Empty);
    }
    private void RetrySummary_Click(object sender, RoutedEventArgs e) => RetrySummaryRequested?.Invoke(this, EventArgs.Empty);
    private void ToggleInitialPassword_Click(object sender, RoutedEventArgs e) => ViewModel.ToggleInitialPasswordVisibility();
    private void CopyInitialPassword_Click(object sender, RoutedEventArgs e)
    {
        var password = ViewModel.CopyInitialPassword();
        if (string.IsNullOrEmpty(password)) return;
        Clipboard.SetText(password);
        if (sender is Button button) button.Content = "Copiada";
    }
    private void ToggleDatabasePassword_Click(object sender, RoutedEventArgs e) => ViewModel.ToggleDatabasePasswordVisibility();
    private void CopyDatabasePassword_Click(object sender, RoutedEventArgs e)
    {
        var password = ViewModel.CopyDatabasePassword();
        if (string.IsNullOrEmpty(password)) return;
        Clipboard.SetText(password);
        if (sender is Button button) button.Content = "Copiada";
    }
    private void Finish_Click(object sender, RoutedEventArgs e)
    {
        if (!ViewModel.CanFinish) return;
        FinishRequested?.Invoke(this, EventArgs.Empty);
        ViewModel.ClearInitialAccess();
        ViewModel.ClearDatabaseAccess();
        Close();
    }

    private bool OpenKnownTarget(string target, CompletionTarget kind)
    {
        try
        {
            if (string.IsNullOrWhiteSpace(target)) return false;
            string normalized;
            if (kind == CompletionTarget.Application)
            {
                if (!Uri.TryCreate(target, UriKind.Absolute, out var uri) ||
                    !uri.IsLoopback ||
                    uri.Scheme is not ("http" or "https")) return false;
                normalized = uri.AbsoluteUri;
            }
            else
            {
                normalized = Path.GetFullPath(target);
                var installRoot = Path.GetFullPath(ViewModel.InstallPath);
                if (kind == CompletionTarget.InstallFolder)
                {
                    if (!PathEquals(normalized, installRoot) || !Directory.Exists(normalized)) return false;
                }
                else
                {
                    var relative = Path.GetRelativePath(installRoot, normalized);
                    if (relative.StartsWith("..", StringComparison.Ordinal) ||
                        Path.IsPathRooted(relative) ||
                        !Path.GetExtension(normalized).Equals(".pdf", StringComparison.OrdinalIgnoreCase) ||
                        !File.Exists(normalized)) return false;
                }
            }

            Process.Start(new ProcessStartInfo(normalized) { UseShellExecute = true });
            return true;
        }
        catch (Exception exception) when (exception is IOException or UnauthorizedAccessException or System.ComponentModel.Win32Exception or ArgumentException)
        {
            InstallerDialog.Show(
                this,
                "Não foi possível abrir",
                "Confirme se o destino ainda existe e tente novamente.",
                InstallerDialogTone.Warning);
            return false;
        }
    }

    private static bool PathEquals(string first, string second) =>
        string.Equals(
            Path.TrimEndingDirectorySeparator(first),
            Path.TrimEndingDirectorySeparator(second),
            StringComparison.OrdinalIgnoreCase);

    private enum CompletionTarget { Application, InstallFolder, Summary }
}

public sealed record InstallerPathSelectedEventArgs(string Path);
