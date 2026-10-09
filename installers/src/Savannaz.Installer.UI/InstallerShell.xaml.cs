using System.Windows;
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
            Title = "Escolha onde instalar o SAVANNAZ Lion",
            InitialDirectory = field.Value,
            Multiselect = false,
        };
        if (dialog.ShowDialog(this) != true) return;
        field.Value = dialog.FolderName;
        InstallPathSelected?.Invoke(this, new InstallerPathSelectedEventArgs(dialog.FolderName));
    }

    private void OpenApplication_Click(object sender, RoutedEventArgs e) => OpenApplicationRequested?.Invoke(this, EventArgs.Empty);
    private void OpenInstallFolder_Click(object sender, RoutedEventArgs e) => OpenInstallFolderRequested?.Invoke(this, EventArgs.Empty);
    private void OpenSummary_Click(object sender, RoutedEventArgs e) => OpenSummaryRequested?.Invoke(this, EventArgs.Empty);
    private void RetrySummary_Click(object sender, RoutedEventArgs e) => RetrySummaryRequested?.Invoke(this, EventArgs.Empty);
    private void Finish_Click(object sender, RoutedEventArgs e)
    {
        if (!ViewModel.CanFinish) return;
        FinishRequested?.Invoke(this, EventArgs.Empty);
        Close();
    }
}

public sealed record InstallerPathSelectedEventArgs(string Path);
