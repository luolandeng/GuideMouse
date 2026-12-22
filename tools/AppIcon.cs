// Build-time generator for the GuideMouse vector mark used by the WPF dock and the practice window.
using System;
using System.IO;
using System.Collections.Generic;
using System.Windows;
using System.Windows.Media;
using System.Windows.Media.Imaging;

class AppIcon
{
    [STAThread]
    static void Main(string[] args)
    {
        var sizes = new[] { 16, 20, 24, 32, 40, 48, 64, 96 };
        var frames = new List<byte[]>();
        foreach (var n in sizes)
        {
            var icon = new DrawingVisual();
            using (var g = icon.RenderOpen())
            {
                double k = n / 40.0;
                g.PushTransform(new ScaleTransform(k, k));
                g.PushTransform(new TranslateTransform(1, 1));
                var fill =
                    new LinearGradientBrush { StartPoint = new Point(0, 0), EndPoint = new Point(.75, 1) };
                fill.GradientStops.Add(new GradientStop(Color.FromRgb(131, 224, 255), 0));
                fill.GradientStops.Add(new GradientStop(Color.FromRgb(82, 139, 255), .5));
                fill.GradientStops.Add(new GradientStop(Color.FromRgb(64, 88, 243), 1));
                g.DrawRoundedRectangle(fill, null, new Rect(0, 0, 38, 38), 11, 11);
                g.DrawGeometry(Brushes.White, null,
                               Geometry.Parse("M9,8.5 Q8.5,7 10.5,7.8 L30,18.1 Q32,19.2 29.4,19.9 L20,22.3 " +
                                              "15.7,30.1 Q14.7,31.9 14.1,29.5Z"));
                g.DrawGeometry(new SolidColorBrush(Color.FromRgb(205, 231, 255)), null,
                               Geometry.Parse("M10,9 L20,22.3 15.2,30 Z"));
                g.Pop();
                g.Pop();
            }
            var pixels = new RenderTargetBitmap(n, n, 96, 96, PixelFormats.Pbgra32);
            pixels.Render(icon);
            var png = new PngBitmapEncoder();
            png.Frames.Add(BitmapFrame.Create(pixels));
            using (var stream = new MemoryStream())
            {
                png.Save(stream);
                frames.Add(stream.ToArray());
            }
        }
        using (var file = new BinaryWriter(File.Create(args[0])))
        {
            file.Write((short)0);
            file.Write((short)1);
            file.Write((short)sizes.Length);
            int offset = 6 + 16 * frames.Count;
            for (int i = 0; i < frames.Count; i++)
            {
                file.Write((byte)(sizes[i] % 256));
                file.Write((byte)(sizes[i] % 256));
                file.Write((short)0);
                file.Write((short)1);
                file.Write((short)32);
                file.Write(frames[i].Length);
                file.Write(offset);
                offset += frames[i].Length;
            }
            foreach (var bytes in frames)
                file.Write(bytes);
        }
    }
}
