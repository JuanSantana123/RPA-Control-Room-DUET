using System.Diagnostics;
using System.IO;
using System.Reflection;
using System.Text;
using System.Text.Json;
using System.Windows;
using System.Windows.Input;

namespace Savannaz.Lion.Uninstall;

public partial class UninstallWindow : Window
{
    private bool _running;

    public UninstallWindow() => InitializeComponent();

    private void Header_MouseLeftButtonDown(object sender, MouseButtonEventArgs e)
    {
        if (e.ButtonState == MouseButtonState.Pressed) DragMove();
    }

    private void Close_Click(object sender, RoutedEventArgs e)
    {
        if (!_running) Close();
    }

    private void ModeChanged(object sender, RoutedEventArgs e)
    {
        if (!IsLoaded) return;
        if (ReferenceEquals(sender, WipeMode) && WipeMode.IsChecked == true)
            PreserveMode.IsChecked = false;
        else if (ReferenceEquals(sender, PreserveMode) && PreserveMode.IsChecked == true)
            WipeMode.IsChecked = false;
        DangerConfirmation.Visibility = WipeMode.IsChecked == true ? Visibility.Visible : Visibility.Collapsed;
        if (WipeMode.IsChecked != true)
        {
            DangerCheck.IsChecked = false;
            DangerPhrase.Clear();
        }
        UpdateConfirmation();
    }

    private void ConfirmationChanged(object sender, RoutedEventArgs e) => UpdateConfirmation();
    private void ConfirmationChanged(object sender, System.Windows.Controls.TextChangedEventArgs e) => UpdateConfirmation();

    private void UpdateConfirmation()
    {
        var fullWipeReady = WipeMode.IsChecked != true ||
            DangerCheck.IsChecked == true && DangerPhrase.Text.Equals("EXCLUIR SAVANNAZ", StringComparison.Ordinal);
        RemoveButton.IsEnabled = !_running && fullWipeReady;
    }

    private async void Remove_Click(object sender, RoutedEventArgs e)
    {
        if (_running || !RemoveButton.IsEnabled) return;
        _running = true;
        UpdateConfirmation();
        ProgressPanel.Visibility = Visibility.Visible;
        ProgressMessage.Text = "Parando serviços e validando os destinos pertencentes ao produto.";
        try
        {
            var installRoot = ResolveInstallRoot();
            var result = await RunWorkerAsync(installRoot, WipeMode.IsChecked == true);
            Progress.IsIndeterminate = false;
            Progress.Value = 100;
            ProgressTitle.Text = result.Success ? "Remoção concluída" : "Remoção parcial";
            ProgressMessage.Text = string.IsNullOrWhiteSpace(result.TechnicalDetail)
                ? result.Message
                : $"{result.Message}\n\nDetalhes: {result.TechnicalDetail}";
            CopyResultButton.Visibility = result.Success ? Visibility.Collapsed : Visibility.Visible;
            RemoveButton.Content = result.Success ? "Fechar" : "Tentar novamente";
            if (result.Success)
            {
                _running = false;
                RemoveButton.IsEnabled = true;
                RemoveButton.Click -= Remove_Click;
                RemoveButton.Click += (_, _) => Close();
            }
            else
            {
                _running = false;
                UpdateConfirmation();
            }
        }
        catch (Exception error)
        {
            _running = false;
            Progress.IsIndeterminate = false;
            ProgressTitle.Text = "Remoção não concluída";
            ProgressMessage.Text = $"Não foi possível concluir a remoção. Nenhum caminho não validado foi excluído.\n\nDetalhes: {error.Message}";
            CopyResultButton.Visibility = Visibility.Visible;
            UpdateConfirmation();
        }
    }

    private void CopyResult_Click(object sender, RoutedEventArgs e)
    {
        if (!string.IsNullOrWhiteSpace(ProgressMessage.Text)) Clipboard.SetText(ProgressMessage.Text);
        CopyResultButton.Content = "Detalhes copiados";
    }

    private static string ResolveInstallRoot()
    {
        var config = Path.Combine(
            Environment.GetFolderPath(Environment.SpecialFolder.CommonApplicationData),
            "Savannaz", "Lion", "config", "uninstall-input.json");
        if (File.Exists(config))
        {
            using var document = JsonDocument.Parse(File.ReadAllText(config));
            if (document.RootElement.TryGetProperty("installPath", out var property))
                return Path.GetFullPath(property.GetString() ?? string.Empty);
        }
        return Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ProgramFiles), "Savannaz", "Lion");
    }

    private static async Task<WorkerResult> RunWorkerAsync(string installRoot, bool removeData)
    {
        var work = Path.Combine(Path.GetTempPath(), "Savannaz", "UninstallWorker", Guid.NewGuid().ToString("N"));
        Directory.CreateDirectory(work);
        var worker = Path.Combine(work, "native-uninstall-worker.ps1");
        var resultPath = Path.Combine(work, "result.json");
        await using (var resource = Assembly.GetExecutingAssembly().GetManifestResourceStream("Savannaz.Lion.Uninstall.native-uninstall-worker.ps1")
            ?? throw new InvalidOperationException("Worker de remoção indisponível."))
        using (var reader = new StreamReader(resource, Encoding.UTF8, true))
            await File.WriteAllTextAsync(worker, await reader.ReadToEndAsync(), new UTF8Encoding(true));

        var start = new ProcessStartInfo("powershell.exe")
        {
            UseShellExecute = false,
            CreateNoWindow = true,
        };
        start.ArgumentList.Add("-NoProfile");
        start.ArgumentList.Add("-NonInteractive");
        start.ArgumentList.Add("-ExecutionPolicy");
        start.ArgumentList.Add("Bypass");
        start.ArgumentList.Add("-File");
        start.ArgumentList.Add(worker);
        start.ArgumentList.Add("-InstallRoot");
        start.ArgumentList.Add(installRoot);
        start.ArgumentList.Add("-RemoveData");
        start.ArgumentList.Add(removeData ? "true" : "false");
        start.ArgumentList.Add("-ResultPath");
        start.ArgumentList.Add(resultPath);
        using var process = Process.Start(start) ?? throw new InvalidOperationException("Não foi possível iniciar a remoção.");
        await process.WaitForExitAsync();
        if (!File.Exists(resultPath)) return new(false, "O worker não produziu um resultado verificável.", string.Empty);
        using var document = JsonDocument.Parse(await File.ReadAllBytesAsync(resultPath));
        var root = document.RootElement;
        return new(
            process.ExitCode == 0 && root.GetProperty("success").GetBoolean(),
            root.GetProperty("message").GetString() ?? "Remoção finalizada.",
            root.TryGetProperty("technicalDetail", out var detail) ? detail.GetString() ?? string.Empty : string.Empty);
    }

    private sealed record WorkerResult(bool Success, string Message, string TechnicalDetail);
}
