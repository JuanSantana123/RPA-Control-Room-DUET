using System.Windows;
using System.Windows.Input;

namespace Savannaz.Installer.UI;

public partial class InstallerShell : Window
{
    public InstallerShell(InstallerViewModel viewModel)
    {
        InitializeComponent();
        DataContext = viewModel;
    }

    public event EventHandler? InstallRequested;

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
        if (!ViewModel.IsLastStep)
        {
            ViewModel.Next();
            return;
        }
        InstallRequested?.Invoke(this, EventArgs.Empty);
    }
}
