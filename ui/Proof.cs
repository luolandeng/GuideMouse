#if QA
using System;
using System.Collections.Generic;
using System.IO;
using System.Windows;
using System.Windows.Media;
using System.Windows.Media.Imaging;
using Path = System.IO.Path;

// Offline composition tests exercise exactly the XAML, pointer and placement used by the host.
// This code is not compiled into the installed renderer.
partial class Guide
{
    static void SaveBitmap(Visual visual, int width, int height, double dpi, string file)
    {
        var target = new RenderTargetBitmap(width, height, 96 * dpi, 96 * dpi, PixelFormats.Pbgra32);
        target.Render(visual);
        var encoder = new PngBitmapEncoder();
        encoder.Frames.Add(BitmapFrame.Create(target));
        using (var stream = File.Create(file)) encoder.Save(stream);
    }
    void LayoutProbe()
    {
        bar.UpdateLayout();
        var el = (FrameworkElement)bar.Content;
        el.Measure(new Size(bar.Width, bar.Height));
        el.Arrange(new Rect(0, 0, bar.Width, bar.Height));
        el.UpdateLayout();
    }
    void Plate(string file, bool dark)
    {
        LayoutProbe();
        var visual = new DrawingVisual();
        using (var g = visual.RenderOpen())
        {
            g.DrawRectangle(B(dark ? "#202830" : "#F2F7FF"), null, new Rect(0, 0, wide, tall));
            for (int x = 0; x <= wide; x += 28)
            {
                if (dark)
                    g.DrawLine(P("#202830", 1), new Point(x, 0), new Point(x, tall));
                for (int y = 0; y <= tall; y += 28)
                    g.DrawEllipse(B(dark ? "#414E60" : "#C5D5EB"), null, new Point(x, y), 1, 1);
            }
            var p = new Point(wide * .42, tall * .435);
            if (dark)
            {
                g.DrawEllipse(null, P("#7BA7C6DA", 1.1), p, 182, 182);
                g.DrawLine(P("#F5FEFF", .85), tip + new Vector(-33, 0), tip + new Vector(33, 0));
                g.DrawLine(P("#F5FEFF", .85), tip + new Vector(0, -33), tip + new Vector(0, 33));
            }
            else
            {
                g.DrawLine(P("#657EAE", 1.45), p + new Vector(-13, 0), p + new Vector(13, 0));
                g.DrawLine(P("#657EAE", 1.45), p + new Vector(0, -13), p + new Vector(0, 13));
            }
            OnRender(g);
            if (bar != null)
            {
                var v = (FrameworkElement)bar.Content;
                var brush = new VisualBrush(v) { ViewboxUnits = BrushMappingMode.Absolute,
                                                 Viewbox = new Rect(0, 0, bar.Width, bar.Height),
                                                 Stretch = Stretch.Fill };
                g.DrawRectangle(brush, null, DockRect());
            }
        }
        SaveBitmap(visual, sw, sh, scale, file);
    }
    static void MarkerTests()
    {
        using (var patch = new System.Drawing.Bitmap(31, 31))
        using (var g = System.Drawing.Graphics.FromImage(patch))
        {
            g.Clear(System.Drawing.Color.FromArgb(32, 40, 50));
            g.DrawEllipse(System.Drawing.Pens.CornflowerBlue, 4, 4, 22, 22);
            if (HasMarker(patch)) throw new Exception("Guide ring mistaken for snap");
            g.DrawLine(System.Drawing.Pens.Lime, 1, 15, 29, 15);
            if (HasMarker(patch)) throw new Exception("Green line mistaken for snap");
            g.Clear(System.Drawing.Color.Black);
            g.DrawRectangle(System.Drawing.Pens.Lime, 9, 9, 12, 12);
            if (!HasMarker(patch)) throw new Exception("Endpoint not seen");
            g.Clear(System.Drawing.Color.Black);
            g.DrawEllipse(System.Drawing.Pens.Lime, 9, 9, 12, 12);
            if (!HasMarker(patch)) throw new Exception("Center not seen");
        }
        var cue = new Card(new Point(10, 10), "", "捕捉端点", "", "", 0, 0) { cue = "trace" };
        var trace = ReadingTime(cue);
        cue.cue = "snap";
        if (ReadingTime(cue) <= trace) throw new Exception("Missing snap dwell");
    }
    void CheckLayouts(string[] args)
    {
        MarkerTests();
        var configs = new double[,] { { 1280, 720, 1 },    { 1280, 720, 1.5 }, { 1366, 768, 1.25 },
                                      { 1920, 1080, 1.5 }, { 1920, 1080, 2 },  { 2560, 1600, 1.5 },
                                      { 3840, 2160, 2 },   { 1024, 768, 1 },   { 1500, 854, 2 } };
        int count = 0, outside = 0, covered = 0, onPanel = 0, smaller = 0;
        double minScale = 1;
        var records = new List<string>();
        for (int i = 0; i < configs.GetLength(0); i++)
        {
            sw = (int)configs[i, 0];
            sh = (int)configs[i, 1];
            scale = configs[i, 2];
            wide = sw / scale;
            tall = sh / scale;
            locked = true;
            compact = false;
            ResetMessages();
            ResetInk();
            BuildPanel();
            for (int j = 0; j < 2; j++)
            {
                ResizeDock(j == 1);
                for (int row = 0; row < 9; row++)
                    for (int col = 0; col < 13; col++)
                    {
                        var p = new Point((wide - 1) * col / 12, (tall - 1) * row / 8);
                        foreach (bool input in new[] { false, true })
                            foreach (double h in new[] { 84, 110, 162, 238 })
                            {
                                bar.Top = Math.Max(0, tall - bar.Height - 40);
                                bar.Left = (wide - bar.Width) / 2;
                                displaced = false;
                                var region = new Rect(p, new Size(1, 1));
                                region.Inflate(30, 30);
                                Avoid(region);
                                double w = h >= 200 ? 408 : h >= 160 ? 342 : 312;
                                var r = Place(p, w, h, input);
                                count++;
                                if (r.Width < w - .1)
                                {
                                    smaller++;
                                    minScale = Math.Min(r.Width / w, minScale);
                                }
                                if (r.Top < 0 || r.Left < 0 || r.Right > wide + .1 || r.Bottom > tall + .1)
                                    outside++;
                                var guard = new Rect(p, new Size(1, 1));
                                guard.Inflate(20, 20);
                                if (r.IntersectsWith(guard))
                                {
                                    covered++;
                                    if (covered < 5)
                                        records.Add("covers pointer: " + wide + " x " + tall + " at " + p +
                                                    " card " + r);
                                }
                                var dock = DockRect();
                                dock.Inflate(-18 * dockScale, -15 * dockScale);
                                if (Overlap(r, dock) > 2)
                                {
                                    onPanel++;
                                    if (onPanel < 6)
                                        records.Add("covers dock: " + wide + " x " + tall + " at " + p +
                                                    " card " + r + " dock " + dock);
                                }
                            }
                    }
            }
            if (wide >= 1150 && tall >= 650)
            {
                var corner = new Point(180, 76);
                var tipBox = new Rect(0, 82, 655, 355);
                if (Overlap(Place(corner, 330, 135, true, tipBox), tipBox) > .01)
                    throw new Exception("Expanded tooltip covers caption");
                var title = new Rect(wide * .42, tall - 162, wide * .35, 144);
                bar.Top = tall - bar.Height - 35;
                bar.Left = (wide - bar.Width) / 2;
                Avoid(title);
                if (Overlap(DockRect(), title) > .01 ||
                    Overlap(Place(new Point(wide * .34, tall - 205), 310, 132, true, title), title) > .01)
                    throw new Exception("Obscured drawing title");
            }
            bar.Close();
            bar = null;
            locked = false;
        }
        records.Insert(0, string.Format("cases={0} outside={1} pointer={2} dock={3} scaled={4} minScale={5}",
                                        count, outside, covered, onPanel, smaller, minScale));
        File.WriteAllLines(args[1], records.ToArray());
        app.Shutdown(outside + covered + onPanel > 0 ? 1 : 0);
    }
    void MakeProof(string[] args)
    {
        try
        {
            string folder = args[1];
            Directory.CreateDirectory(folder);
            for (int index = 0; index < 3; index++)
            {
                scale = new double[] { 1.5, 1, 1.75 }[index];
                sw = new int[] { 1620, 1366, 1280 }[index];
                sh = new int[] { 990, 768, 920 }[index];
                wide = sw / scale;
                tall = sh / scale;
                locked = true;
                shared = fast = paused = manual = editing = compact = native = physical = false;
                reveal = 1;
                ResetInk();
                ResetMessages();
                currentStep = 3;
                totalSteps = 6;
                visible = true;
                BuildPanel();
                var p = new Point(wide * .42, tall * .435);
                tip = p;
                marks.Add(new Mark(p, p + new Vector(174, 0), "circle"));
                AddCard(new Card(tip, "画内圆", "回到同一个圆心，这次只拖一半的距离。", "", "target", 3, 6));
                Plate(Path.Combine(folder, index + "-light.png"), false);
                shared = physical = native = true;
                marks.Clear();
                tip = p + new Vector(182, 0);
                AddCard(new Card(tip, "指定半径", "松开鼠标向右移，输入 40，按回车画出外圆。", "40   ↵",
                                 "measure", 3, 6));
                Plate(Path.Combine(folder, index + "-dark.png"), true);
                paused = confirming = manual = fast = true;
                speed = 1.5;
                RefreshPanel();
                Plate(Path.Combine(folder, index + "-pause.png"), true);
                paused = confirming = manual = false;
                speed = 1;
                shared = physical = native = false;
                ResizeDock(true);
                tip = new Point(wide - 4, 5);
                AddCard(new Card(tip, "检查尺寸", "检查圆心坐标。两个圆的半径不同，但它们共用同一个圆心。",
                                 "Ctrl + 1", "keys", 5, 6));
                Plate(Path.Combine(folder, index + "-edge.png"), false);
                ResizeDock(false);
                tip = new Point(4, tall - 4);
                AddCard(
                    new Card(tip, "从这里开始", "在画面最左下方点选选项，继续查看属性。", "", "click", 4, 6));
                Plate(Path.Combine(folder, index + "-bottom.png"), false);
                bar.Close();
                bar = null;
                locked = false;
            }
            app.Shutdown();
        }
        catch (Exception e)
        {
            Console.Error.WriteLine(e);
            app.Shutdown(2);
        }
    }
}
#endif
