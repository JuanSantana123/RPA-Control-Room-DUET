using System.Globalization;
using System.Windows;
using System.Windows.Data;

namespace Savannaz.Installer.UI;

public sealed class StringVisibilityConverter : IValueConverter
{
    public static StringVisibilityConverter Instance { get; } = new();
    public object Convert(object value, Type targetType, object parameter, CultureInfo culture) =>
        string.IsNullOrWhiteSpace(value as string) ? Visibility.Collapsed : Visibility.Visible;
    public object ConvertBack(object value, Type targetType, object parameter, CultureInfo culture) =>
        throw new NotSupportedException();
}
