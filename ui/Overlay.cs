using System;
using System.Collections.Generic;
using System.Globalization;
using System.Text;
using System.Windows;
using System.Windows.Media;

partial class Guide
{
    static class Palette
    {
        internal static readonly Dictionary<string, SolidColorBrush> colors =
            new Dictionary<string, SolidColorBrush>();
    }
    static SolidColorBrush B(string hex)
    {
        SolidColorBrush brush;
        if (Palette.colors.TryGetValue(hex, out brush))
            return brush;
        brush = new SolidColorBrush((Color)ColorConverter.ConvertFromString(hex));
        brush.Freeze();
        Palette.colors.Add(hex, brush);
        return brush;
    }
    static Pen P(string hex, double width)
    {
        var pen = new Pen(B(hex), width) { LineJoin = PenLineJoin.Round, StartLineCap = PenLineCap.Round,
                                           EndLineCap = PenLineCap.Round };
        pen.Freeze();
        return pen;
    }
    static readonly Typeface regular = new Typeface(new FontFamily("Microsoft YaHei UI"), FontStyles.Normal,
                                                    FontWeights.Normal, FontStretches.Normal);
    static readonly Typeface medium = new Typeface(new FontFamily("Microsoft YaHei UI"), FontStyles.Normal,
                                                   FontWeights.DemiBold, FontStretches.Normal);
    static readonly Typeface sans =
        new Typeface(new FontFamily("Segoe UI"), FontStyles.Normal, FontWeights.SemiBold, FontStretches.Normal);
    static readonly string accent = "#195ACD";
    static readonly string ink = "#12213B";
    static readonly Geometry arrow = Geometry.Parse(
        "M1,1 Q0,-.6 2,.1 L24.6,15.8 Q26.3,17.3 24,17.6 L14.3,18.5 8.5,26.6 Q7.1,28.3 6.6,26.4 Z");
    static readonly Pen edge = P("#0E2342", 1.9);
    static readonly Pen ringEdge = P("#DA367CF4", 1.6), ringReverse = P("#FF9D53", 1.8),
                        rim = P("#75FFFFFF", 1.3);
    static readonly Pen line = P("#3F85FF", 2.15), fine = P("#984C98FF", 1.4);
    static readonly Brush focusBrush = B("#20497EFF"), paper = B("#FCFFFFFF");
    static readonly Dictionary<string, Geometry> symbols = new Dictionary<string, Geometry> {
        { "pointer", Geometry.Parse("M2,2 L17,11 10,12.2 6.5,18 Z") },
        { "click", Geometry.Parse("M1,7 L4,8 M7,1 L8,4 M2.5,2.5 L4.6,4.6 M7,7 L18,11 13,12.5 11,18 Z") },
        { "target",
          Geometry.Parse(
              "M3,10 A7,7 0 1 1 17,10 A7,7 0 1 1 3,10 M10,1 V5 M10,15 V19 M1,10 H5 M15,10 H19 M9.5,10 H10.5") },
        { "wheel", Geometry.Parse("M4,7 A6,6 0 0 1 16,7 V13 A6,6 0 0 1 4,13 Z M10,5 V9") },
        { "measure", Geometry.Parse("M2,12 L12,2 18,8 8,18 Z M5,9 L7,11 M8,6 L11,9 M11,3 L13,5") },
        { "drag", Geometry.Parse("M1,10 H19 M6,5 L1,10 6,15 M14,5 L19,10 14,15") },
        { "focus", Geometry.Parse("M2,7 V3 H7 M13,3 H18 V7 M2,13 V17 H7 M13,17 H18 V13 M8,10 H12") },
        { "keys", Geometry.Parse("M1,4 H19 V16 H1 Z M5,8 H5.2 M10,8 H10.2 M15,8 H15.2 M6,12 H14") },
        { "answer", Geometry.Parse("M4,3 H16 Q18,3 18,5 V13 Q18,15 16,15 H9 L4,18 V15 Q2,15 2,13 V5 Q2,3 4,3 " +
                                   "Z M6,7 H14 M6,11 H11") },
        { "done", Geometry.Parse("M2,10 L8,16 18,4") },
        { "review", Geometry.Parse("M2,2 V8 H8 M2,8 A8,8 0 1 1 4,15 M10,6 V11 L13,12.5") }
    };
    static Guide()
    {
        arrow.Freeze();
        foreach (var symbol in symbols.Values)
            symbol.Freeze();
    }

    sealed class Card
    {
        public Point at;
        public string title, body, keys, icon;
        public int step, total;
        public Rect reserve = Rect.Empty;
        public Card(Point p, string heading, string text, string shortcut, string symbol, int current,
                    int count)
        {
            at = p;
            title = heading;
            body = text.Replace("\r", " ").Replace("\n", " ").Replace("\t", " ").Trim();
            keys = shortcut ?? "";
            icon = symbol;
            step = current;
            total = count;
        }
    }
    sealed class Mark
    {
        public Point a, b;
        public string shape;
        public Mark(Point origin, Point end, string type)
        {
            a = origin;
            b = end;
            shape = type;
        }
        public Rect Bounds()
        {
            if (shape != "circle")
                return new Rect(a, b);
            double r = (a - b).Length;
            return new Rect(a.X - r, a.Y - r, 2 * r, 2 * r);
        }
    }

    Point tip, from;
    bool visible, dragging, down, right, physical;
    double ring = -1, reveal = 1;
    string drawing = "";
    Rect area = Rect.Empty;
    Card card, answer;
    readonly List<Card> history = new List<Card>();
    readonly List<Mark> marks = new List<Mark>();
    int reviewIndex = -1;

    void ResetInk()
    {
        visible = dragging = right = physical = false;
        card = answer = null;
        area = Rect.Empty;
        reveal = 1;
        ring = -1;
        drawing = "";
        reviewIndex = -1;
        marks.Clear();
        history.Clear();
        InvalidateVisual();
    }
    void AddCard(Card c)
    {
        card = c;
        if (history.Count >= 40)
            history.RemoveAt(0);
        history.Add(c);
        reviewIndex = -1;
        answer = null;
        RefreshPanel();
        InvalidateVisual();
    }
    FormattedText Format(string value, double size, string color, Typeface face)
    {
        return new FormattedText(value, CultureInfo.CurrentCulture, FlowDirection.LeftToRight, face, size,
                                 B(color), scale);
    }
    static double Limit(double value, double lowerBound, double upperBound)
    {
        return Math.Max(lowerBound, Math.Min(upperBound, value));
    }
    static double Overlap(Rect a, Rect b)
    {
        if (a.IsEmpty || b.IsEmpty)
            return 0;
        var r = Rect.Intersect(a, b);
        if (r.IsEmpty)
            return 0;
        return r.Width * r.Height;
    }

    // Evaluate several placements without reading background pixels. Keep the crosshair, CAD fields
    // and highlighted objects clear. Coordinates in this file are DIPs, not screenshot pixels.
    Rect Place(Point at, double w, double h, bool protectInput, Rect? avoid = null)
    {
        // Use the normal type size whenever possible. Only a cramped display or long
        // text can force a smaller caption. Never shrink the dock / real target to fit.
        Rect best = Rect.Empty;
        double cost = double.PositiveInfinity;
        for (int i = 0; i <= 9; i++)
        {
            double factor = 1 - .045 * i;
            var r = FindSlot(at, w * factor, h * factor, protectInput, avoid ?? Rect.Empty);
            var hot = new Rect(at.X - 25, at.Y - 25, 50, 50);
            var dock = bar == null ? Rect.Empty : DockRect();
            if (!dock.IsEmpty)
                dock.Inflate(-10 * dockScale, -8 * dockScale);
            if (Overlap(r, dock) < .1 && Overlap(r, hot) < .1)
                return r;
            double score = Overlap(r, dock) + Overlap(r, hot) * 1000 + i * 10;
            if (score < cost)
            {
                cost = score;
                best = r;
            }
        }
        return best;
    }
    Rect FindSlot(Point at, double w, double h, bool protectInput, Rect reserved)
    {
        const double pad = 18;
        double gap = protectInput ? 68 : 39;
        double below = protectInput ? 82 : 51;
        double best = double.PositiveInfinity;
        Rect result = Rect.Empty, dock = bar == null ? Rect.Empty : DockRect();
        Rect workArea = new Rect(0, 0, wide, tall);
        if (lesson != null && lesson.IsVisible)
        {
            var surface = lesson.Content as FrameworkElement;
            if (surface != null && surface.IsVisible)
            {
                var a = ToDip(surface.PointToScreen(new Point()));
                var b = ToDip(surface.PointToScreen(new Point(surface.ActualWidth, surface.ActualHeight)));
                var client = Rect.Intersect(workArea, new Rect(a, b));
                if (client.Contains(at) && client.Width > w + 2 * pad && client.Height > h + 2 * pad)
                    workArea = client;
            }
        }
        Rect block =
            protectInput ? new Rect(at.X - 164, at.Y - 51, 474, 115) : new Rect(at.X - 23, at.Y - 23, 54, 60);
        var hot = new Rect(at.X - 25, at.Y - 25, 50, 50);
        double topEdge = workArea.Top + pad, bottom = workArea.Bottom - h - pad;
        var vertical = new List<double> { at.Y - h - gap, at.Y + below };
        if (!area.IsEmpty)
        {
            vertical.Add(area.Top - h - 20);
            vertical.Add(area.Bottom + 20);
        }
        vertical.Add(at.Y - h / 2);
        vertical.Add(at.Y - h + 38);
        vertical.Add(at.Y - 38);
        var horizontal = new List<double> { at.X - 39, at.X - w + 39, at.X - w / 2 };
        if (!reserved.IsEmpty)
        {
            vertical.Add(reserved.Top - h - 12);
            vertical.Add(reserved.Bottom + 12);
            horizontal.Add(reserved.Left - w - 15);
            horizontal.Add(reserved.Right + 15);
        }
        if (!dock.IsEmpty)
        {
            vertical.Add(dock.Top - h - 2);
            vertical.Add(dock.Bottom + 2);
            horizontal.Add(dock.Left - w - 2);
            horizontal.Add(dock.Right + 2);
        }
        horizontal.Add(workArea.Left + pad);
        horizontal.Add(workArea.Right - w - pad);
        vertical.Add(topEdge);
        vertical.Add(bottom);
        if (!area.IsEmpty)
        {
            horizontal.Add(area.Right + 14);
            horizontal.Add(area.Left - w - 14);
        }
        horizontal.Add(at.X - w - (protectInput ? 170 : 44));
        horizontal.Add(at.X + (protectInput ? 318 : 52));
        foreach (double y in vertical)
        {
            foreach (double x in horizontal)
            {
                Rect r = new Rect(Limit(x, workArea.Left + pad, workArea.Right - w - pad),
                                  Limit(y, topEdge, bottom), w, h);
                double dy = Math.Min(Math.Abs(r.Bottom - at.Y), Math.Abs(r.Top - at.Y));
                double dx = Math.Max(0, Math.Max(r.Left - at.X, at.X - r.Right));
                bool lateral = at.Y >= r.Top && at.Y <= r.Bottom;
                double score = (lateral ? 64 : dy) + dx * .95 + (at.Y < r.Y ? 10 : 0) +
                               Math.Min(200, Math.Abs(r.X - x) * .12) + Math.Abs(r.Top - y) * .12;
                // A small corner collision is worse than moving the caption to the other side.
                if (Overlap(hot, r) > .01)
                    score += 1.0e9 + Overlap(hot, r) * 1000;
                if (Overlap(dock, r) > .01)
                    score += 1.0e8 + Overlap(dock, r) * 35;
                if (Overlap(reserved, r) > .01)
                    score += 1.0e7 + Overlap(reserved, r) * 24;
                else if (!reserved.IsEmpty && lateral && dx < 425 && at.Y < workArea.Top + 170)
                    score -= 255;
                score += Overlap(area, r) * 2 + Overlap(block, r) * 45;
                for (int j = Math.Max(0, marks.Count - 4); j < marks.Count; j++)
                    score += Overlap(marks[j].Bounds(), r) * .03;
                if (score < best)
                {
                    best = score;
                    result = r;
                }
            }
        }
        return result;
    }

    void CheckNativeHint()
    {
        // Standard Win32 tips and SOLIDWORKS' animated balloons can appear a moment
        // after the cursor has landed. Reserve the real rectangle while this card lives.
        if (!physical || !visible || card == null || !card.reserve.IsEmpty || reviewIndex >= 0 ||
            answer != null)
            return;
        if (front.window != GetForegroundWindow() || dragging || down)
            return;
        var source = card;
        var label = new StringBuilder(80);
        EnumWindows(delegate(IntPtr h, IntPtr data) {
            if (!IsWindowVisible(h))
                return true;
            uint pid;
            GetWindowThreadProcessId(h, out pid);
            if (pid != front.pid)
                return true;
            GetClassName(h, label, label.Capacity);
            var kind = label.ToString();
            if (kind != "swBalloonTip" && kind != "tooltips_class32")
                return true;
            Bounds box;
            if (!GetWindowRect(h, out box) || box.right <= box.x || box.bottom <= box.y)
                return true;
            Rect area = new Rect(ToDip(new Point(box.x, box.y)), ToDip(new Point(box.right, box.bottom)));
            if (!area.IntersectsWith(new Rect(source.at.X - 76, source.at.Y - 76, 152, 152)))
                return true;
            area.Inflate(5, 5);
            source.reserve = area;
            InvalidateVisual();
            return false;
        }, IntPtr.Zero);
    }

    void DrawCard(DrawingContext g, Card c, bool review, double opacity)
    {
        if (c == null || opacity <= 0)
            return;
        bool replay = review && answer == null;
        string icon = replay ? "review" : c.icon;
        string header = replay ? "回看  ·  " + c.title : c.title;
        var title = Format(header, 13.3, accent, medium);
        title.MaxTextWidth = 176;
        title.MaxLineCount = 1;
        title.Trimming = TextTrimming.CharacterEllipsis;
        double size = fontSize == "large" ? 20 : fontSize == "small" ? 14.5 : 16.5;
        double lineHeight = fontSize == "large" ? 30 : fontSize == "small" ? 23 : 26;
        var body = Format(c.body, size, ink, regular);
        double maxText = Math.Min(Math.Max(305, size * 18.5), wide - 96);
        body.MaxTextWidth = maxText;
        body.LineHeight = lineHeight;
        double textWidth = Math.Ceiling(body.Width);
        // Avoid leaving one or two Chinese characters alone on a line.
        int lines = (int)Math.Round(body.Height / lineHeight);
        if (lines > 1 && lines < 6)
        {
            double left = maxText * .55, hi = maxText;
            for (int j = 0; j < 6; j++)
            {
                double mid = (left + hi) / 2;
                body.MaxTextWidth = mid;
                if (body.Height > lines * lineHeight + .5)
                    left = mid;
                else
                    hi = mid;
            }
            body.MaxTextWidth = Math.Min(maxText, Math.Ceiling(hi + 10));
            textWidth = Math.Ceiling(body.Width);
        }
        string chip = c.keys;
        if (string.IsNullOrEmpty(chip) && c.total > 0)
            chip = string.Format("{0:00} / {1:00}", c.step, c.total);
        var shortcut = Format(chip, 12.2, c.keys.Length > 0 ? "#355583" : "#415F82", sans);
        shortcut.MaxTextWidth = 132;
        shortcut.MaxLineCount = 1;
        shortcut.Trimming = TextTrimming.CharacterEllipsis;
        double rightWidth = chip.Length == 0 ? 0 : shortcut.Width + 34;
        double w = Math.Ceiling(Math.Max(214, Math.Max(title.Width + 32 + rightWidth, textWidth) + 38));
        double h = Math.Ceiling(body.Height + 58);
        var at = c.at;
        var r = Place(at, w, h, native || physical, replay ? Rect.Empty : c.reserve);
        double x = r.Left, y = r.Top;
        double factor = r.Width / w;
        at = new Point(x + (at.X - x) / factor, y + (at.Y - y) / factor);
        r = new Rect(x, y, w, h);
        g.PushTransform(new ScaleTransform(factor, factor, x, y));
        bool above = r.Bottom <= at.Y;
        double side = above ? 1 : -1;
        g.PushOpacity(opacity);
        g.PushTransform(new TranslateTransform(0, side * (1 - opacity) * 5));
        double tailX = Limit(at.X, x + 25, r.Right - 25), tailY = above ? r.Bottom : y;
        if ((above || r.Top > at.Y) && Math.Abs(at.X - tailX) < 76)
        {
            var triangle = new StreamGeometry();
            double t = Limit(at.X - tailX, -8, 8);
            using (var p = triangle.Open())
            {
                p.BeginFigure(new Point(tailX - 12, tailY - side), true, true);
                p.BezierTo(new Point(tailX - 6, tailY), new Point(tailX + t - 4, tailY + 9 * side),
                           new Point(tailX + t, tailY + 10 * side), true, true);
                p.BezierTo(new Point(tailX + t + 4, tailY + 9 * side), new Point(tailX + 6, tailY),
                           new Point(tailX + 12, tailY - side), true, true);
            }
            DrawPaper(g, r);
            g.DrawGeometry(paper, null, triangle);
        }
        else
        {
            DrawPaper(g, r);
            if (at.Y >= r.Top && at.Y <= r.Bottom && (at.X < r.Left || at.X > r.Right))
            {
                double direction = at.X < r.Left ? -1 : 1;
                double edgeX = direction < 0 ? r.Left : r.Right;
                double edgeY = Limit(at.Y, r.Top + 22, r.Bottom - 22);
                if (Math.Abs(edgeX - at.X) > 100 && Math.Abs(edgeY - at.Y) < 29)
                {
                    var a = new Point(at.X - direction * 24, at.Y);
                    var b = new Point(edgeX + direction * 9, edgeY);
                    g.DrawLine(P("#DEFFFFFF", 3.35), a, b);
                    g.DrawLine(P("#DB326BF1", 1.5), a, b);
                    g.DrawEllipse(B("#326BF1"), rim, a, 2.7, 2.7);
                }
                var sideTail = new StreamGeometry();
                using (var p = sideTail.Open())
                {
                    p.BeginFigure(new Point(edgeX - direction, edgeY - 11), true, true);
                    p.BezierTo(new Point(edgeX, edgeY - 7), new Point(edgeX + 10 * direction, edgeY - 3),
                               new Point(edgeX + 10 * direction, edgeY), true, true);
                    p.BezierTo(new Point(edgeX + 10 * direction, edgeY + 3), new Point(edgeX, edgeY + 7),
                               new Point(edgeX - direction, edgeY + 11), true, true);
                }
                g.DrawGeometry(paper, null, sideTail);
            }
        }
        g.DrawRoundedRectangle(B("#EAF2FF"), null, new Rect(x + 17, y + 13, 23, 23), 7, 7);
        g.PushTransform(new TranslateTransform(x + 20.5, y + 16.5));
        g.PushTransform(new ScaleTransform(.79, .79));
        Geometry shape;
        if (!symbols.TryGetValue(icon, out shape))
            shape = symbols["pointer"];
        g.DrawGeometry(null, P(accent, 2), shape);
        g.Pop();
        g.Pop();
        g.DrawText(title, new Point(x + 48, y + 24.5 - title.Height / 2));
        if (!string.IsNullOrEmpty(chip))
        {
            if (c.keys.Length == 0)
            {
                // Keep progress visible even when the dock is folded.
                double left = r.Right - shortcut.Width - 18;
                double frac = Limit((double)c.step / Math.Max(1, c.total), 0, 1);
                g.DrawRoundedRectangle(B("#DFE9F6"), null, new Rect(left, y+34, shortcut.Width, 2.5), 1.25, 1.25);
                g.DrawRoundedRectangle(B("#286AE9"), null, new Rect(left, y+34, shortcut.Width*frac, 2.5), 1.25, 1.25);
            }
            else
                g.DrawRoundedRectangle(B("#F1F5FB"), P("#D9E3EF", .8),
                                       new Rect(r.Right - shortcut.Width - 32, y + 14, shortcut.Width + 14, 21),
                                       6, 6);
            g.DrawText(shortcut, new Point(r.Right - shortcut.Width - (c.keys.Length > 0 ? 25 : 18),
                                           y + 24.5 - shortcut.Height / 2));
        }
        g.DrawText(body, new Point(x + 18, y + 42));
        g.Pop();
        g.Pop();
        g.Pop();
    }

    static void DrawPaper(DrawingContext g, Rect r)
    {
        for (int i = 12; i >= 1; i--)
        {
            double a = i * 1.4;
            g.DrawRoundedRectangle(B(i > 8   ? "#01102446"
                                     : i > 4 ? "#03102446"
                                             : "#06102446"),
                                   null, new Rect(r.X - a, r.Y - a + 4, r.Width + a * 2, r.Height + a * 2),
                                   16 + a, 16 + a);
        }
        g.DrawRoundedRectangle(paper, P("#E4EBF5", .9), r, 16, 16);
    }
    static void DrawMark(DrawingContext g, Mark m)
    {
        if (m.shape == "circle")
        {
            var r = (m.a - m.b).Length;
            g.DrawEllipse(null, line, m.a, r, r);
        }
        else if (m.shape == "rectangle")
            g.DrawRoundedRectangle(null, line, m.Bounds(), 2, 2);
        else
        {
            g.DrawLine(line, m.a, m.b);
            if (m.shape == "arrow" && (m.a - m.b).Length > 6)
            {
                Vector v = m.a - m.b;
                v.Normalize();
                var n = new Vector(-v.Y, v.X);
                g.DrawLine(line, m.b, m.b + v * 11 + n * 5);
                g.DrawLine(line, m.b, m.b + v * 11 - n * 5);
            }
        }
    }
    protected override void OnRender(DrawingContext g)
    {
        if (!locked || stopped || hiddenBySwitch)
            return;
        if (answer != null)
        {
            DrawCard(g, answer, true, 1);
            return;
        }
        if (reviewIndex >= 0 && history.Count > reviewIndex)
        {
            var item = history[history.Count - 1 - reviewIndex];
            g.DrawEllipse(focusBrush, ringEdge, item.at, 17, 17);
            DrawCard(g, item, true, 1);
            return;
        }
        if (!visible)
            return;
        foreach (var m in marks)
            DrawMark(g, m);
        if (!area.IsEmpty)
            g.DrawRoundedRectangle(B("#113675FF"), line, area, 8, 8);
        if (dragging && !physical)
        {
            if (drawing.Length > 0)
                DrawMark(g, new Mark(from, tip, drawing));
            if (drawing != "line" && drawing != "arrow")
                g.DrawLine(fine, from, tip);
            g.DrawEllipse(activeBlue, rim, from, 3.5, 3.5);
        }
        var radius = down ? 14.5 : native ? 16.5 : 18.5;
        if (phase == "moving" && !native && !down)
        {
            // A short tapered tail indicates direction without covering the destination.
            var end = tip;
            for (int i = 0; i < trailCount; i++)
            {
                var prev = trail[(trailIndex + trail.Length - 1 - i) % trail.Length];
                var delta = prev - end;
                if (delta.Length > 110) break;
                g.DrawLine(trailPens[i], end, prev);
                end = prev;
            }
        }
        g.DrawEllipse(B("#182568F8"), null, tip, radius + 4, radius + 4);
        g.DrawEllipse(focusBrush, rim, tip, radius + 1, radius + 1);
        g.DrawEllipse(null, right ? ringReverse : ringEdge, tip, radius, radius);
        if (ring >= 0)
        {
            g.PushOpacity(Math.Max(0, 1 - ring));
            double wave = 9 + ring * 27;
            g.DrawEllipse(null, right ? ringReverse : line, tip, wave, wave);
            g.Pop();
        }
        if (!physical && !native)
        {
            g.PushTransform(new TranslateTransform(tip.X, tip.Y));
            // Flip only the cursor body when an edge would cut it off. The hotspot never moves.
            g.PushTransform(new ScaleTransform(tip.X > wide - 29 ? -1 : 1, tip.Y > tall - 31 ? -1 : 1));
            if (down)
                g.PushTransform(new ScaleTransform(.86, .86));
            g.PushTransform(new TranslateTransform(1.4, 2));
            g.DrawGeometry(B("#40142B51"), P("#21142B51", 3), arrow);
            g.Pop();
            g.DrawGeometry(white, edge, arrow);
            if (down)
                g.Pop();
            g.Pop();
            g.Pop();
        }
        DrawCard(g, card, false, reveal);
    }
}
