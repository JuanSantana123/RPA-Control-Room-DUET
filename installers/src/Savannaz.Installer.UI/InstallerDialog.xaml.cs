using System.Windows;
using System.Windows.Input;
using System.Windows.Media;

namespace Savannaz.Installer.UI;

public enum InstallerDialogTone
{
    Information,
    Success,
    Warning,
    Error,
}

public partial class InstallerDialog : Window
{
    private readonly string _copyText;
    private readonly Action<string> _writeClipboard;

    private InstallerDialog(string title, string message, InstallerDialogTone tone)
        : this(title, message, tone, Clipboard.SetText)
    {
    }

    private InstallerDialog(string title, string message, InstallerDialogTone tone, Action<string> writeClipboard)
    {
        InitializeComponent();
        _copyText = message;
        _writeClipboard = writeClipboard;
        DialogTitle.Text = title;
        DialogMessage.Text = message;
        CopyDetailsButton.Visibility = tone == InstallerDialogTone.Error
            ? Visibility.Visible
            : Visibility.Collapsed;
        FooterBrand.Visibility = tone == InstallerDialogTone.Error
            ? Visibility.Collapsed
            : Visibility.Visible;
        ApplyTone(tone);
    }

    public static void Show(Window owner, string title, string message, InstallerDialogTone tone)
    {
        var dialog = new InstallerDialog(title, message, tone) { Owner = owner };
        dialog.ShowDialog();
    }

    private void ApplyTone(InstallerDialogTone tone)
    {
        var (glyph, foreground, background) = tone switch
        {
            InstallerDialogTone.Success => ("✓", "#5AD8C8", "#173832"),
            InstallerDialogTone.Warning => ("!", "#F2B85B", "#332817"),
            InstallerDialogTone.Error => ("×", "#FF8F94", "#351D20"),
            _ => ("i", "#86C9FF", "#172A35"),
        };
        ToneGlyph.Text = glyph;
        ToneGlyph.Foreground = Brush(foreground);
        ToneMark.Background = Brush(background);
        ToneMark.BorderBrush = Brush(foreground);
    }

    private static SolidColorBrush Brush(string value) =>
        new((Color)ColorConverter.ConvertFromString(value));

    private void Header_MouseLeftButtonDown(object sender, MouseButtonEventArgs e)
    {
        if (e.ButtonState == MouseButtonState.Pressed) DragMove();
    }

    private void Close_Click(object sender, RoutedEventArgs e) => Close();

    private void CopyDetails_Click(object sender, RoutedEventArgs e)
    {
        try
        {
            _writeClipboard(_copyText);
            CopyDetailsButton.Content = "Copiado";
        }
        catch
        {
            CopyDetailsButton.Content = "Tente novamente";
        }
    }
}
