using System.Windows;
using System.Windows.Media;

namespace Savannaz.Installer.UI;

public sealed class HorizonCircuit : FrameworkElement
{
    protected override void OnRender(DrawingContext drawingContext)
    {
        base.OnRender(drawingContext);
        var teal = new SolidColorBrush(Color.FromArgb(110, 90, 216, 200));
        var amber = new SolidColorBrush(Color.FromArgb(170, 242, 184, 91));
        teal.Freeze(); amber.Freeze();
        var line = new Pen(teal, 1.25); line.Freeze();
        var width = ActualWidth;
        var height = ActualHeight;
        var points = new[]
        {
            new Point(width * .08, height * .72), new Point(width * .26, height * .72),
            new Point(width * .39, height * .42), new Point(width * .62, height * .42),
            new Point(width * .74, height * .22), new Point(width * .93, height * .22),
        };
        var geometry = new StreamGeometry();
        using (var context = geometry.Open())
        {
            context.BeginFigure(points[0], false, false);
            context.PolyLineTo(points.Skip(1).ToArray(), true, false);
        }
        geometry.Freeze();
        drawingContext.DrawGeometry(null, line, geometry);
        foreach (var point in points) drawingContext.DrawEllipse(point == points[^1] ? amber : teal, null, point, 3.5, 3.5);
    }
}
