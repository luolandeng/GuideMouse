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
    Brush paper { get { return B(PanelSurface); } }
    static readonly Brush white = B("#FFFFFF"), activeBlue = B("#426A9D");
    static readonly Brush brushPointer = B("#232325");
    static readonly Geometry arrow = Geometry.Parse(
        "M1,1 Q0,-.6 2,.1 L24.6,15.8 Q26.3,17.3 24,17.6 L14.3,18.5 8.5,26.6 Q7.1,28.3 6.6,26.4 Z");
    static readonly Pen edge = P("#FFFFFF", 2.2);
    static readonly Pen ringEdge = P("#CC386BA4", 1.6), ringReverse = P("#A87332", 1.8),
                        rim = P("#75FFFFFF", 1.3);
    static readonly Pen line = P("#537FB6", 2.15), fine = P("#985580AD", 1.4);
    static readonly Brush focusBrush = B("#0E537FB6");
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
        public string title, body, keys, icon, cue;
        public int step, total;
        public Rect reserve = Rect.Empty;
        public Rect focusFrame = Rect.Empty;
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
        if (card != null && (card == inspectionCard || actionTarget!=null))
        {
            var bounds = actionTarget!=null ? front.rect : presentation.rect;
            var owner = Rect.Intersect(workArea, new Rect(ToDip(new Point(bounds.x,bounds.y)),
                ToDip(new Point(bounds.right,bounds.bottom))));
            if (owner.Contains(at) && owner.Width > w + 2*pad && owner.Height > h + 2*pad)
                workArea = owner;
        }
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
        // Keep the balloon attached to the target when a previous mark
        // occupies most of the canvas. Offer both sides of the mark before
        // resorting to a distant corner.
        for (int j = Math.Max(0, marks.Count - 4); j < marks.Count; j++)
        {
            var extent = marks[j].Bounds();
            vertical.Add(extent.Top - h - 16);
            vertical.Add(extent.Bottom + 16);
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
        if (!physical || !visible || card == null || reviewIndex >= 0 ||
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
            if (kind != "swBalloonTip" && kind != "tooltips_class32" &&
                !(kind.StartsWith("HwndWrapper") && source.cue == "tool"))
                return true;
            Bounds box;
            if (!GetWindowRect(h, out box) || box.right <= box.x || box.bottom <= box.y)
                return true;
            Rect area = new Rect(ToDip(new Point(box.x, box.y)), ToDip(new Point(box.right, box.bottom)));
            if (!area.IntersectsWith(new Rect(source.at.X - 76, source.at.Y - 76, 152, 152)))
                return true;
            area.Inflate(5, 5);
            if (area.Width > wide * .65 || area.Height > tall * .7) return true;
            if (!source.reserve.Contains(area))
            {
                source.reserve.Union(area);
                InvalidateVisual();
            }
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
        var title = Format(header, 15.5, Ink, medium);
        title.MaxTextWidth = Math.Max(48, Math.Min(230, wide-260));
        title.MaxLineCount = 1;
        title.Trimming = TextTrimming.CharacterEllipsis;
        double size = fontSize == "large" ? 21 : fontSize == "small" ? 15 : 17;
        double lineHeight = fontSize == "large" ? 31 : fontSize == "small" ? 24 : 27;
        var body = Format(c.body, size, Ink, regular);
        double maxText = Math.Max(60, Math.Min(Math.Max(305, size * 18.5), wide - 96));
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
        if (string.IsNullOrEmpty(chip) && c.total > 1)
            chip = string.Format("{0:00} / {1:00}", c.step, c.total);
        var shortcut = Format(chip, c.keys.Length > 0 ? 13.5 : 13, c.keys.Length > 0 ? Ink : Muted, sans);
        shortcut.MaxTextWidth = 132;
        shortcut.MaxLineCount = 1;
        shortcut.Trimming = TextTrimming.CharacterEllipsis;
        double rightWidth = chip.Length == 0 ? 0 : shortcut.Width + 32;
        double w = Math.Ceiling(Math.Max(218, Math.Max(title.Width + 38 + rightWidth, textWidth) + 40));
        double h = Math.Ceiling(body.Height + 68);
        var at = c.at;
        var r = Place(at, w, h, native || physical, replay ? Rect.Empty : c.reserve);
        lastCardRect=r;
        double x = r.Left, y = r.Top;
        double factor = r.Width / w;
        at = new Point(x + (at.X - x) / factor, y + (at.Y - y) / factor);
        r = new Rect(x, y, w, h);
        g.PushTransform(new ScaleTransform(factor, factor, x, y));
        bool above = r.Bottom <= at.Y;
        double side = above ? 1 : -1;
        if (lessMotion) opacity = 1;
        g.PushOpacity(opacity);
        g.PushTransform(new TranslateTransform(0, side * (1 - opacity) * 8));
        double tailX = Limit(at.X, x + 25, r.Right - 25), tailY = above ? r.Bottom : y;
        if ((above || r.Top > at.Y) && Math.Abs(at.X - tailX) < 76)
        {
            var triangle = new StreamGeometry();
            double t = Limit(at.X - tailX, -8, 8);
            using (var p = triangle.Open())
            {
                p.BeginFigure(new Point(tailX - 15, tailY - side), true, true);
                p.BezierTo(new Point(tailX - 6, tailY), new Point(tailX + t - 4, tailY + 9 * side),
                           new Point(tailX + t, tailY + 13 * side), true, true);
                p.BezierTo(new Point(tailX + t + 4, tailY + 9 * side), new Point(tailX + 6, tailY),
                           new Point(tailX + 15, tailY - side), true, true);
            }
            if (!native && !physical && c.reserve.IsEmpty && area.IsEmpty &&
                Math.Abs(tailY - at.Y) > 100 && Math.Abs(at.X - tailX) < 12)
            {
                var a = new Point(at.X, at.Y - side * 32);
                var b = new Point(tailX + t, tailY + side * 12);
                var connector = new Pen(B("#93686B73"), 1.2) { DashStyle = DashStyles.Dot };
                g.DrawLine(connector, a, b);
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
                    g.DrawLine(P("#C4637A99", 1.5), a, b);
                    g.DrawEllipse(B("#496B94"), rim, a, 2.7, 2.7);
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
        // The icon and position marker repeat the dock's circular motif.
        string tone = icon == "done" ? Ready : Ink;
        g.DrawEllipse(B(Well), null, new Point(x+33, y+29), 14, 14);
        g.PushTransform(new TranslateTransform(x+25, y+21));
        g.PushTransform(new ScaleTransform(.8, .8));
        Geometry shape;
        if (!symbols.TryGetValue(icon, out shape)) shape = symbols["pointer"];
        g.DrawGeometry(null, P(tone, 2.1), shape);
        g.Pop();
        g.Pop();
        g.DrawText(title, new Point(x + 56, y + 29 - title.Height / 2));
        if (chip.Length > 0)
        {
            double end = r.Right - 19;
            if (c.keys.Length > 0)
            {
                var key = new Rect(end-shortcut.Width-18, y+16, shortcut.Width+18, 25);
                g.DrawRoundedRectangle(B(EdgeColor), null, new Rect(key.X,key.Y+2,key.Width,key.Height),7,7);
                g.DrawRoundedRectangle(B(Well), P(EdgeColor,1), key,7,7);
                end -= 9;
            }
            g.DrawText(shortcut, new Point(end - shortcut.Width, y + 29 - shortcut.Height/2));
        }
        g.DrawText(body, new Point(x + 20, y + 51));
        g.Pop();
        g.Pop();
        g.Pop();
    }

    void DrawPaper(DrawingContext g, Rect r)
    {
        for (int i = 14; i >= 1; i--)
        {
            double a = i * .92;
            g.DrawRoundedRectangle(B(i > 9 ? "#01111114" : i > 4 ? "#02111114" : "#03111114"),
                null, new Rect(r.X-a, r.Y-a+4, r.Width+a*2, r.Height+a*2), 21+a, 21+a);
        }
        g.DrawRoundedRectangle(paper, P(EdgeColor,1), r, 21, 21);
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
            g.DrawRoundedRectangle(B("#11426591"), line, area, 8, 8);
        if (dragging && !physical)
        {
            if (drawing.Length > 0)
                DrawMark(g, new Mark(from, tip, drawing));
            if (drawing != "line" && drawing != "arrow")
                g.DrawLine(fine, from, tip);
            g.DrawEllipse(activeBlue, rim, from, 3.5, 3.5);
        }
        bool quiet = card != null && (card.cue == "snap" || card.cue == "read");
        if (quiet) g.PushOpacity(card.cue == "read" ? .09 : .14);
        var radius = down ? 12 : native ? 15 : 16;
        bool tab=card!=null && card==inspectionCard && !card.focusFrame.IsEmpty && !native && !down;
        if(tab)
            g.DrawRoundedRectangle(null,ringEdge,card.focusFrame,7,7);
        else
        {
            g.DrawEllipse(focusBrush, rim, tip, radius + 1, radius + 1);
            g.DrawEllipse(null, right ? ringReverse : ringEdge, tip, radius, radius);
        }
        if (ring >= 0 && !lessMotion)
        {
            g.PushOpacity(Math.Max(0, 1 - ring));
            double wave = 8 + ring * 21;
            g.DrawEllipse(null, right ? ringReverse : line, tip, wave, wave);
            g.Pop();
        }
        if (quiet) g.Pop();
        if (!physical && !native)
        {
            // Leave the small glyph readable under the virtual teaching ring.
            // The actual pointer and every physical action keep their exact hotspot.
            bool beside=card!=null && card==inspectionCard && !down &&
                !card.reserve.IsEmpty && card.reserve.Width<98 && card.reserve.Height<80;
            double inset=tab?Math.Min(16,card.focusFrame.Width*.28):beside?radius*.69:0;
            g.PushTransform(new TranslateTransform(tip.X+(tip.X>wide-39?-inset:inset),
                tab?card.focusFrame.Bottom+1:tip.Y+(tip.Y>tall-41?-inset:inset)));
            // Flip only the cursor body when an edge would cut it off. The hotspot never moves.
            g.PushTransform(new ScaleTransform(tip.X > wide - 29-inset ? -1 : 1, tip.Y > tall - 31-inset ? -1 : 1));
            if (down)
                g.PushTransform(new ScaleTransform(.86, .86));
            g.PushTransform(new TranslateTransform(1.4, 2));
            g.DrawGeometry(B("#30111215"), P("#15111215", 3), arrow);
            g.Pop();
            g.DrawGeometry(brushPointer, edge, arrow);
            if (down)
                g.Pop();
            g.Pop();
            g.Pop();
        }
        DrawCard(g, card, false, reveal);
    }
}
