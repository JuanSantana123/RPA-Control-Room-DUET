using System.Windows;
using System.Windows.Media;

namespace Savannaz.Installer.UI;

public static class HorizonBrandGeometry
{
    public const string MasterPrimaryPath = "M39 10C32 6 22 6 15 10 8 14 8 20 14 23c5 3 14-1 21 3 7 4 5 11-2 14-8 4-18 1-24-3";
    public const string MasterSignalPath = "M9 11c7 6 15 7 24 3M15 35c8-5 17-4 25 2";
    public const string MasterCorePath = "m24 20 4 4-4 4-4-4 4-4Z";
    public const string LionPrimaryPath = "M9 31V17l15-8 15 8v14l-15 8L9 31Zm15-22v30M9 17l15 8 15-8";
    public const string LionSignalPath = "M16 31 24 25l8 6";
    public const string CheetahPrimaryPath = "M7 35c9-16 19-23 34-23l-8 8 8 5c-13 0-21 4-28 14L7 35Z";
    public const string CheetahSignalPath = "M10 28h12M16 21h12M24 15h11";
}

public abstract class HorizonBrandMarkBase : FrameworkElement
{
    protected static readonly Brush MasterTeal = FrozenBrush("#0D6F73");
    protected static readonly Brush MasterAmber = FrozenBrush("#C68528");
    protected static readonly Brush LionOlive = FrozenBrush("#687548");
    protected static readonly Brush InstallerTeal = FrozenBrush("#5AD8C8");
    protected static readonly Brush CoreInk = FrozenBrush("#20241F");

    protected static Geometry Geometry(string path)
    {
        var geometry = System.Windows.Media.Geometry.Parse(path);
        geometry.Freeze();
        return geometry;
    }

    protected static Pen Pen(Brush brush, double thickness)
    {
        var pen = new Pen(brush, thickness)
        {
            StartLineCap = PenLineCap.Round,
            EndLineCap = PenLineCap.Round,
            LineJoin = PenLineJoin.Round,
        };
        pen.Freeze();
        return pen;
    }

    protected IDisposable PushViewBox(DrawingContext context)
    {
        var scale = Math.Min(ActualWidth / 48d, ActualHeight / 48d);
        var offsetX = (ActualWidth - 48d * scale) / 2d;
        var offsetY = (ActualHeight - 48d * scale) / 2d;
        var transform = new TransformGroup();
        transform.Children.Add(new ScaleTransform(scale, scale));
        transform.Children.Add(new TranslateTransform(offsetX, offsetY));
        context.PushTransform(transform);
        return new DrawingContextScope(context);
    }

    private static SolidColorBrush FrozenBrush(string color)
    {
        var brush = new SolidColorBrush((Color)ColorConverter.ConvertFromString(color));
        brush.Freeze();
        return brush;
    }

    private sealed class DrawingContextScope(DrawingContext context) : IDisposable
    {
        public void Dispose() => context.Pop();
    }
}

public sealed class SavannazBrandMark : HorizonBrandMarkBase
{
    private static readonly Geometry Primary = Geometry(HorizonBrandGeometry.MasterPrimaryPath);
    private static readonly Geometry Signal = Geometry(HorizonBrandGeometry.MasterSignalPath);
    private static readonly Geometry Core = Geometry(HorizonBrandGeometry.MasterCorePath);
    private static readonly Pen PrimaryPen = Pen(MasterTeal, 4.2);
    private static readonly Pen SignalPen = Pen(MasterAmber, 2);

    protected override void OnRender(DrawingContext drawingContext)
    {
        base.OnRender(drawingContext);
        using var _ = PushViewBox(drawingContext);
        drawingContext.DrawGeometry(null, PrimaryPen, Primary);
        drawingContext.DrawGeometry(null, SignalPen, Signal);
        drawingContext.DrawGeometry(CoreInk, null, Core);
        drawingContext.DrawEllipse(MasterAmber, null, new Point(39, 10), 2.4, 2.4);
        drawingContext.DrawEllipse(MasterTeal, null, new Point(9, 37), 2.4, 2.4);
    }
}

public sealed class ProductBrandMark : HorizonBrandMarkBase
{
    public static readonly DependencyProperty ProductNameProperty = DependencyProperty.Register(
        nameof(ProductName),
        typeof(string),
        typeof(ProductBrandMark),
        new FrameworkPropertyMetadata("SAVANNAZ Lion", FrameworkPropertyMetadataOptions.AffectsRender));

    private static readonly Geometry LionPrimary = Geometry(HorizonBrandGeometry.LionPrimaryPath);
    private static readonly Geometry LionSignal = Geometry(HorizonBrandGeometry.LionSignalPath);
    private static readonly Geometry CheetahPrimary = Geometry(HorizonBrandGeometry.CheetahPrimaryPath);
    private static readonly Geometry CheetahSignal = Geometry(HorizonBrandGeometry.CheetahSignalPath);

    public string ProductName
    {
        get => (string)GetValue(ProductNameProperty);
        set => SetValue(ProductNameProperty, value);
    }

    protected override void OnRender(DrawingContext drawingContext)
    {
        base.OnRender(drawingContext);
        using var _ = PushViewBox(drawingContext);
        var cheetah = ProductName.Contains("Cheetah", StringComparison.OrdinalIgnoreCase);
        var primary = cheetah ? CheetahPrimary : LionPrimary;
        var signal = cheetah ? CheetahSignal : LionSignal;
        var primaryBrush = cheetah ? MasterAmber : LionOlive;
        var signalBrush = cheetah ? MasterTeal : MasterAmber;
        drawingContext.DrawGeometry(null, Pen(primaryBrush, 2.8), primary);
        drawingContext.DrawGeometry(null, Pen(signalBrush, 2), signal);
        drawingContext.DrawEllipse(cheetah ? MasterTeal : MasterAmber, null, new Point(39, 9), 2.4, 2.4);
    }
}
