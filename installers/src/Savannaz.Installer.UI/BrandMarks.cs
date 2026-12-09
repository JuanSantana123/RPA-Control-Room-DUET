using System.Windows;
using System.Windows.Media;
using System.Windows.Media.Imaging;

namespace Savannaz.Installer.UI;

public static class SavannazBrandAssets
{
    public const string Master = "Assets/savannaz-mark.png";
    public const string Lion = "Assets/lion-mark.png";
    public const string Cheetah = "Assets/cheetah-mark.png";

    public static ImageSource Load(string asset)
    {
        var image = new BitmapImage();
        image.BeginInit();
        image.UriSource = new Uri($"pack://application:,,,/Savannaz.Installer.UI;component/{asset}", UriKind.Absolute);
        image.CacheOption = BitmapCacheOption.OnLoad;
        image.CreateOptions = BitmapCreateOptions.PreservePixelFormat;
        image.EndInit();
        image.Freeze();
        return image;
    }
}

public abstract class SavannazBrandImageBase : FrameworkElement
{
    protected SavannazBrandImageBase()
    {
        SnapsToDevicePixels = true;
        UseLayoutRounding = true;
        RenderOptions.SetBitmapScalingMode(this, BitmapScalingMode.HighQuality);
    }

    protected abstract ImageSource Source { get; }

    protected override void OnRender(DrawingContext drawingContext)
    {
        base.OnRender(drawingContext);
        var side = Math.Min(ActualWidth, ActualHeight);
        var target = new Rect((ActualWidth - side) / 2d, (ActualHeight - side) / 2d, side, side);
        drawingContext.DrawImage(Source, target);
    }
}

public sealed class SavannazBrandMark : SavannazBrandImageBase
{
    private static readonly ImageSource MasterSource = SavannazBrandAssets.Load(SavannazBrandAssets.Master);

    protected override ImageSource Source => MasterSource;
}

public sealed class ProductBrandMark : SavannazBrandImageBase
{
    public static readonly DependencyProperty ProductNameProperty = DependencyProperty.Register(
        nameof(ProductName),
        typeof(string),
        typeof(ProductBrandMark),
        new FrameworkPropertyMetadata("SAVANNAZ Lion", FrameworkPropertyMetadataOptions.AffectsRender));

    private static readonly ImageSource LionSource = SavannazBrandAssets.Load(SavannazBrandAssets.Lion);
    private static readonly ImageSource CheetahSource = SavannazBrandAssets.Load(SavannazBrandAssets.Cheetah);

    public string ProductName
    {
        get => (string)GetValue(ProductNameProperty);
        set => SetValue(ProductNameProperty, value);
    }

    protected override ImageSource Source => ProductName.Contains("Cheetah", StringComparison.OrdinalIgnoreCase)
        ? CheetahSource
        : LionSource;
}
