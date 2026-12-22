using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Runtime.InteropServices;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Media;
using System.Windows.Shapes;

partial class Guide
{
    bool standalone, practicing, chosen;
    IntPtr passiveOwner;
    Window lesson;
    Canvas board, snap;
    Border readout;
    Line radiusGuide;
    TextBlock valueLabel;
    Button circle, startButton, undo, clear;
    TextBlock boardHint, note, measure;
    Point center, origin;
    Ellipse current;
    readonly List<Tuple<Point, double>> drawn = new List<Tuple<Point, double>>();
    T Find<T>(string id)
        where T : class
    {
        return lesson.FindName(id) as T;
    }

    object PracticeStatus()
    {
        if (lesson == null || !lesson.IsVisible)
            return null;
        int n = drawn.Count;
        double? delta = null;
        bool success = false;
        if (n >= 2)
        {
            var first = drawn[n - 2];
            var second = drawn[n - 1];
            double distance = (first.Item1 - second.Item1).Length;
            double ratio = Math.Min(first.Item2, second.Item2) / Math.Max(first.Item2, second.Item2);
            delta = Math.Round(distance, 2);
            success = distance < .05 && Math.Abs(ratio - .5) <= .035;
        }
        return new { running = practicing,
                     circle_tool = chosen,
                     count = n,
                     radii = drawn.Skip(Math.Max(0, n - 2)).Select(t => Math.Round(t.Item2, 2)).ToArray(),
                     center_offset = delta,
                     goal_met = success };
    }
    void Wipe()
    {
        ClearGuides();
        board.Children.Clear();
        drawn.Clear();
        undo.IsEnabled = false;
        current = null;
        chosen = false;
        circle.Background = B("#E9EFF8");
        measure.Text = "";
        center = new Point(board.ActualWidth * .5, board.ActualHeight * .5);
        foreach (int i in new[] { 0, 1 })
            board.Children.Add(new Line { X1 = center.X - 12 * i, Y1 = center.Y - 12 * (1 - i),
                                          X2 = center.X + 12 * i, Y2 = center.Y + 12 * (1 - i),
                                          Stroke = B("#587BB0"), StrokeThickness = 1.5,
                                          IsHitTestVisible = false });
        boardHint.Text = "先选「圆」，在十字中心按住左键向外拖。";
        note.Text = "演示时用独立指针。自己练习时，靠近十字中心会自动吸附。";
        LessonStep(0);
    }
    void LessonStep(int n)
    {
        int i = 0;
        foreach (var label in new[] { "First", "Second", "Third" })
        {
            var item = Find<TextBlock>(label);
            i++;
            item.Foreground = B(i < n ? "#0B826C" : i == n ? "#235EDF" : "#4D6280");
            item.FontWeight = i == n ? FontWeights.DemiBold : FontWeights.Normal;
        }
    }
    void SelectCircle()
    {
        chosen = true;
        circle.Background = B("#D5E6FE");
        boardHint.Text = "从十字中心按住左键，向外拖动。";
        LessonStep(2);
    }
    void StartCircle(Point p)
    {
        origin = p;
        current = new Ellipse { Stroke = B("#2D68EC"), StrokeThickness = 2.25, Fill = B("#09296BFA"),
                                IsHitTestVisible = false };
        board.Children.Add(current);
    }
    void SizeCircle(double radius)
    {
        if (current == null)
            return;
        current.Width = current.Height = 2 * radius;
        Canvas.SetLeft(current, origin.X - radius);
        Canvas.SetTop(current, origin.Y - radius);
        measure.Text = "R   " + Math.Round(radius).ToString(CultureInfo.InvariantCulture);
    }
    void CommitCircle()
    {
        if (current == null)
            return;
        ClearGuides();
        double radius = current.Width / 2;
        if (double.IsNaN(radius) || radius < 2)
            board.Children.Remove(current);
        else
            drawn.Add(Tuple.Create(origin, radius));
        current = null;
        undo.IsEnabled = drawn.Count > 0;
        if (!practicing)
            Assess();
    }
    void Assess()
    {
        int n = drawn.Count;
        undo.IsEnabled = n > 0;
        if (n == 0)
        {
            LessonStep(chosen ? 2 : 0);
            measure.Text = "";
            boardHint.Text =
                chosen ? "从十字中心按住左键，向外拖动。" : "先选「圆」，在十字中心按住左键向外拖。";
            note.Text = "把指针靠近十字中心，起点会自动吸附。";
            return;
        }
        if (n == 1)
        {
            LessonStep(3);
            measure.Text = "R   " + Math.Round(drawn[0].Item2);
            note.Text = "第一个圆的半径约为 " + Math.Round(drawn[0].Item2) + "。从同一位置再画一个小圆。";
            boardHint.Text = "再次对准原来的圆心。";
            return;
        }
        var a = drawn[n - 2];
        var b = drawn[n - 1];
        measure.Text = "R   " + Math.Round(a.Item2) + "   /   " + Math.Round(b.Item2);
        double ratio = Math.Min(a.Item2, b.Item2) / Math.Max(a.Item2, b.Item2);
        bool same = (a.Item1 - b.Item1).Length < .05;
        if (!same)
        {
            GuideLine(a.Item1, b.Item1, "#C06433");
            Pin(a.Item1);
        }
        else
            Pin(a.Item1);
        bool half = Math.Abs(ratio - .5) <= .035;
        note.Text = !same  ? "圆心相差约 " + Math.Round((a.Item1 - b.Item1).Length, 1) +
                                 " 个单位。点撤销，再吸附到第一个圆心。"
                    : half ? "圆心重合，内圆半径约为外圆的一半。练习完成！"
                           : "两个圆已经同心。点撤销，试试把内圆半径调到外圆的一半。";
        boardHint.Text = same ? "圆心重合" : "圆心还没对齐";
        LessonStep(same && half ? 4 : 3);
    }
    void UpdatePracticeCircle()
    {
        if (lesson != null && board != null)
            SizeCircle((board.PointFromScreen(Physical(tip)) - center).Length);
    }
    void Pin(Point p)
    {
        Canvas.SetLeft(snap, p.X);
        Canvas.SetTop(snap, p.Y);
        snap.Visibility = Visibility.Visible;
    }
    void ClearGuides()
    {
        readout.Visibility = snap.Visibility = radiusGuide.Visibility = Visibility.Hidden;
    }
    void GuideLine(Point a, Point b, string color)
    {
        radiusGuide.Stroke = B(color);
        radiusGuide.X1 = a.X;
        radiusGuide.Y1 = a.Y;
        radiusGuide.X2 = b.X;
        radiusGuide.Y2 = b.Y;
        radiusGuide.Visibility = Visibility.Visible;
    }
    void ShowValue(Point p, string value, bool aligned)
    {
        readout.Background = B(aligned ? "#076E59" : "#203D6A");
        valueLabel.Text = value;
        readout.Visibility = Visibility.Visible;
        readout.Measure(new Size(double.PositiveInfinity, double.PositiveInfinity));
        double w = readout.DesiredSize.Width, h = readout.DesiredSize.Height;
        double x = p.X + w + 27 <= board.ActualWidth ? p.X + 18 : p.X - w - 18;
        Canvas.SetLeft(readout, Limit(x, 6, board.ActualWidth - w - 6));
        Canvas.SetTop(readout, Limit(p.Y - h - 12, 6, board.ActualHeight - h - 6));
    }
    Point? Attractor(Point p)
    {
        if (drawn.Count > 0 && (p - drawn[drawn.Count - 1].Item1).Length <= 14)
            return drawn[drawn.Count - 1].Item1;
        if ((p - center).Length <= 14)
            return center;
        return null;
    }
    void UndoCircle()
    {
        if (practicing || current != null || drawn.Count == 0)
            return;
        ClearGuides();
        board.Children.RemoveAt(board.Children.Count - 1);
        drawn.RemoveAt(drawn.Count - 1);
        Assess();
    }
    void ManualMove(Point p)
    {
        if (practicing || !chosen)
            return;
        if (current == null)
        {
            var at = Attractor(p);
            if (!at.HasValue)
            {
                readout.Visibility = Visibility.Hidden;
                if (drawn.Count < 2)
                    snap.Visibility = Visibility.Hidden;
                return;
            }
            Pin(at.Value);
            ShowValue(at.Value, "圆心", true);
            return;
        }
        double radius = (p - origin).Length;
        SizeCircle(radius);
        GuideLine(origin, p, "#4777BB");
        Pin(origin);
        bool good = false;
        if (drawn.Count > 0)
        {
            var other = drawn[drawn.Count - 1];
            good = (origin - other.Item1).Length < .05 && Math.Abs(radius / other.Item2 - .5) < .035;
        }
        ShowValue(p, "R   " + Math.Round(radius) + (good ? "   ·   一半" : ""), good);
    }
    void MakeLesson()
    {
        if (lesson != null && lesson.IsVisible)
        {
            lesson.Activate();
            return;
        }
        lesson = Load<Window>("Practice.xaml");
        var work = SystemParameters.WorkArea;
        double reserve = Math.Min(1, (work.Width - 4) / 776.0) * (work.Height < 480 ? SmallHeight : FullHeight);
        var k = Math.Min(1, Math.Min((work.Width - 18) / 984, (work.Height - reserve) / 594));
        k = Math.Max(.42, k);
        lesson.Width = 984 * k;
        lesson.Height = 594 * k;
        lesson.Left = (work.Width - lesson.Width) / 2 + work.X;
        lesson.Top = work.Y + Math.Max(2, (work.Height - lesson.Height - reserve + 12) / 2);
        board = Find<Canvas>("Board");
        circle = Find<Button>("Circle");
        startButton = Find<Button>("Start");
        boardHint = Find<TextBlock>("Hint");
        note = Find<TextBlock>("Note");
        measure = Find<TextBlock>("Measure");
        undo = Find<Button>("Undo");
        clear = Find<Button>("Clear");
        readout = Find<Border>("Readout");
        valueLabel = Find<TextBlock>("ValueLabel");
        snap = Find<Canvas>("Snap");
        radiusGuide = Find<Line>("RadiusGuide");
        circle.Click += delegate
        {
            if (!practicing)
                SelectCircle();
        };
        clear.Click += delegate
        {
            if (!practicing)
                Wipe();
        };
        undo.Click += delegate
        {
            UndoCircle();
        };
        lesson.PreviewKeyDown += (s, e) =>
        {
            if (practicing)
                return;
            if (e.Key == Key.Z && Keyboard.Modifiers == ModifierKeys.Control)
            {
                e.Handled = true;
                UndoCircle();
            }
            if (e.Key == Key.Escape && current != null)
            {
                e.Handled = true;
                board.Children.Remove(current);
                current = null;
                board.ReleaseMouseCapture();
                ClearGuides();
                Assess();
            }
        };
        board.MouseLeftButtonDown += (s, e) =>
        {
            if (!chosen || practicing || current != null)
                return;
            var p = e.GetPosition(board);
            var target = Attractor(p);
            ClearGuides();
            StartCircle(target ?? p);
            board.CaptureMouse();
        };
        board.MouseMove += (s, e) => ManualMove(e.GetPosition(board));
        board.MouseLeave += delegate
        {
            if (!practicing && current == null)
            {
                readout.Visibility = Visibility.Hidden;
                if (drawn.Count < 2)
                    snap.Visibility = Visibility.Hidden;
            }
        };
        board.MouseLeftButtonUp += (s, e) =>
        {
            if (!practicing)
            {
                ManualMove(e.GetPosition(board));
                CommitCircle();
                board.ReleaseMouseCapture();
            }
        };
        board.LostMouseCapture += delegate
        {
            if (!practicing && current != null)
                CommitCircle();
        };
        startButton.Click += async delegate
        {
            if (practicing)
            {
                Stop("演示已停止");
                return;
            }
            if (!standalone)
            {
                Wipe();
                SelectCircle();
                return;
            }
            await LocalLesson(false);
        };
        lesson.Activated += delegate
        {
            if (locked && practicing)
                Dispatcher.BeginInvoke(new Action(() =>
                                                  {
                                                      if (locked && practicing && lesson != null)
                                                          StackPractice();
                                                  }));
        };
        lesson.Closed += delegate
        {
            if (practicing)
                Stop("已关闭练习");
            lesson = null;
            if (standalone)
                Exit();
        };
        if (!standalone)
        {
            lesson.ShowActivated = false;
            lesson.Topmost = true;
        }
        lesson.Show();
        if (standalone)
            lesson.Activate();
        lesson.UpdateLayout();
        Wipe();
    }
    [DllImport(U)]
    static extern bool SetWindowPos(IntPtr window, IntPtr after, int x, int y, int cx, int cy, uint flags);
    void StackPractice()
    {
        // Create the practice window topmost on first show. When the foreground lock
        // prevents activation, stack only our three HWNDs, preserving the user's focus.
        var topmost = new IntPtr(-1);
        foreach (var w in new[] { lesson, layer, bar })
            SetWindowPos(H(w), topmost, 0, 0, 0, 0, 0x13);
    }
    bool PracticeOnScreen()
    {
        if (lesson == null || board == null || !lesson.IsVisible || lesson.WindowState == WindowState.Minimized)
            return false;
        var p = board.PointToScreen(center);
        return Target(p) == H(lesson);
    }
    async Task Practice()
    {
        if (shared)
            throw new InvalidOperationException("练习仅使用独立指针。");
        if (SystemParameters.WorkArea.Height < 480 && !compact)
            ResizeDock(true);
        MakeLesson();
        await Task.Delay(250);
        if (lesson == null)
            throw new InvalidOperationException("练习窗口已关闭。");
        CheckStop();
        var prior = GetForegroundWindow();
        passiveOwner = IntPtr.Zero;
        // A focus-stealing lock is normal when an MCP client launches a practice sheet.
        // A virtual lesson requires no input on another app, so leave the existing focus alone.
        if (prior != H(lesson))
        {
            passiveOwner = prior;
            lesson.Topmost = true;
            StackPractice();
            await Task.Delay(90);
            CheckStop();
        }
        StackPractice();
        await Task.Delay(65);
        CheckStop();
        if (!PracticeOnScreen())
            throw new InvalidOperationException("练习画布被遮挡，请先选中练习窗口。");
        observed = front = new Surface(GetForegroundWindow());
        returnWindow = H(lesson);
        Wipe();
        startButton.Content = "停止演示";
        note.Text = "看蓝色光圈移动。想多看一会儿，可以按暂停。";
        practicing = true;
        totalSteps = 3;
        try
        {
            for (int i = 1; i <= 3; i++)
            {
                Check();
                currentStep = i;
                LessonStep(i);
                var p = i == 1
                            ? circle.PointToScreen(new Point(circle.ActualWidth / 2, circle.ActualHeight / 2))
                            : board.PointToScreen(center);
                var q = board.PointToScreen(center + new Vector(i == 2 ? 134 : 67, 0));
                if (i > 1)
                    StartCircle(center);
                await Execute(new Request { op = i == 1 ? "click" : "drag", x = (int)Math.Round(p.X),
                                            y = (int)Math.Round(p.Y), x2 = (int)Math.Round(q.X),
                                            y2 = (int)Math.Round(q.Y), shape = "line",
                                            title = i == 1   ? "选择工具"
                                                    : i == 2 ? "画外圆"
                                                             : "画内圆",
                                            text = i == 1   ? "先选「圆」，用圆心和半径来画。"
                                                   : i == 2 ? "从十字中心按住左键，向右拖出外圆。"
                                                            : "回到同一个圆心，这次只拖一半的距离。" });
                if (i == 1)
                    SelectCircle();
                else
                    CommitCircle();
                if (!chosen || drawn.Count != i - 1 ||
                    i > 1 && Math.Abs(drawn[i - 2].Item2 - (i == 2 ? 134 : 67)) > 2)
                    throw new Exception("练习图形校验失败。");
                completed = i;
            }
            LessonStep(4);
            Pin(center);
            visible = false;
            InvalidateVisual();
            note.Text = "两个圆共用一个圆心。清空画布后，换你来画一遍。";
            boardHint.Text = "同心圆绘制完成";
            measure.Text = "R   134   /   67";
        }
        finally
        {
            practicing = false;
            if (standalone && lesson != null)
            {
                lesson.Topmost = false;
                SetWindowPos(H(lesson), new IntPtr(-2), 0, 0, 0, 0, 0x13);
            }
            passiveOwner = IntPtr.Zero;
            if (current != null && board != null)
            {
                board.Children.Remove(current);
                current = null;
            }
            if (startButton != null)
                startButton.Content = standalone ? "重新演示" : "自己试一试";
        }
    }
    async Task LocalLesson(bool test)
    {
        if (busy)
            return;
        var original = Pos();
        try
        {
            Start(new Request { op = "start", pointer = "virtual", speed = 1 });
            busy = true;
            await Practice();
            if (test)
                File.WriteAllText("test-result.txt",
                                  "PASS: 134 / 67, cursor delta " + (Pos() - original).Length);
        }
        catch (Exception ex)
        {
            if (note != null)
                note.Text = ex.Message;
            if (test)
                File.WriteAllText("test-result.txt", ex.ToString());
        }
        finally
        {
            busy = false;
            End();
            if (test)
                Exit();
        }
    }
    async void ShowPractice(string[] args)
    {
        standalone = true;
        MakeLesson();
        if (args.Contains("--test"))
        {
            await Task.Delay(340);
            await LocalLesson(true);
        }
    }
}
