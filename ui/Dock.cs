using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Media;
using System.Windows.Shapes;
using System.Windows.Threading;
using ShapePath = System.Windows.Shapes.Path;

partial class Guide
{
    static readonly Brush activeBlue = B("#3B71F3"), inactive = B("#B3C4DC"), white = B("#FAFCFF"),
                          calm = B("#C2D2E7"), live = B("#82E8CB"), gold = B("#FFCE8B");
    TextBlock kind, hint, pauseText, pauseLabel, stopLabel;
    Button pauseButton, tempo, teach, fastButton, replayButton, sendButton, foldButton;
    TextBox entry;
    Border track, rail, field, progress;
    Ellipse knob, dot;
    ShapePath glyph, foldGlyph;
    Grid root, lower;
    int noteId;
    string feedback = "", pauseKey = "F8", stopKey = "F9";
    readonly List<string> notes = new List<string>();
    double dockScale = 1;
    DispatcherTimer watch, notify;
    bool displaced, hiddenBySwitch, positionedByUser;
    long lastDockTouch = -10000;
    Point dockHome;
    const double FullHeight = 156, SmallHeight = 102;
    T Part<T>(string name)
        where T : class
    {
        return bar.FindName(name) as T;
    }

    void BuildPanel()
    {
        bar = Load<Window>("Dock.xaml");
        kind = Part<TextBlock>("Kind");
        hint = Part<TextBlock>("Hint");
        entry = Part<TextBox>("Entry");
        entry.ToolTip = "回车提交，Esc 取消。可输入「高速」「大字」「上一步」「逐步」或「连续」。";
        field = Part<Border>("Field");
        sendButton = Part<Button>("Send");
        dot = Part<Ellipse>("Dot");
        pauseText = Part<TextBlock>("PauseText");
        pauseLabel = Part<TextBlock>("PauseKey");
        stopLabel = Part<TextBlock>("StopKey");
        glyph = Part<ShapePath>("PauseGlyph");
        foldGlyph = Part<ShapePath>("FoldGlyph");
        pauseButton = Part<Button>("Pause");
        tempo = Part<Button>("Tempo");
        teach = Part<Button>("Teach");
        fastButton = Part<Button>("Fast");
        foldButton = Part<Button>("Fold");
        replayButton = Part<Button>("Repeat");
        track = Part<Border>("ToggleTrack");
        knob = Part<Ellipse>("ToggleDot");
        rail = Part<Border>("Rail");
        progress = Part<Border>("Progress");
        root = Part<Grid>("Root");
        lower = Part<Grid>("Lower");
        Part<Button>("SelectApp").Click += delegate
        {
            if (waitingFor != IntPtr.Zero && IsWindow(waitingFor))
            {
                if (IsIconic(waitingFor))
                    ShowWindowAsync(waitingFor, 9);
                SetForegroundWindow(waitingFor);
            }
        };
        teach.Click += delegate
        {
            fast = false;
            RefreshPanel();
        };
        fastButton.Click += delegate
        {
            fast = true;
            RefreshPanel();
        };
        pauseButton.Click += delegate
        {
            SetPaused(!(paused || deferPause), "user");
        };
        Part<Button>("Stop").Click += delegate
        {
            Stop("用户已停止");
        };
        tempo.Click += delegate
        {
            ChangeSpeed(speed >= 2 ? .5 : speed + .5);
        };
        tempo.PreviewMouseRightButtonDown += (s, e) =>
        {
            e.Handled = true;
            ChangeSpeed(speed <= .5 ? 2 : speed - .5);
        };
        tempo.MouseWheel += (s, e) =>
        {
            e.Handled = true;
            ChangeSpeed(speed + (e.Delta > 0 ? .5 : -.5));
        };
        replayButton.Click += delegate
        {
            if (history.Count > 0)
                Review(reviewIndex < 0 ? 0 : (reviewIndex + 1) % history.Count);
        };
        Part<Button>("Step").Click += delegate
        {
            ToggleManual(!manual);
        };
        foldButton.Click += delegate
        {
            ResizeDock(!compact);
        };
        Part<StackPanel>("Grip").MouseLeftButtonDown += (s, e) =>
        {
            if (Mouse.LeftButton == MouseButtonState.Pressed)
            {
                try
                {
                    bar.DragMove();
                }
                catch (InvalidOperationException)
                {
                }
                if (locked && bar != null)
                {
                    ClampDock();
                    displaced = false;
                    positionedByUser = true;
                }
            }
        };
        bar.PreviewMouseDown += delegate
        {
            lastDockTouch = sessionClock.ElapsedMilliseconds;
        };
        bar.PreviewMouseUp += delegate
        {
            Dispatcher.BeginInvoke(DispatcherPriority.Background, new Action(RestoreFromDock));
        };
        entry.TextChanged += delegate
        {
            bool empty = entry.Text.Length == 0;
            hint.Visibility = empty ? Visibility.Visible : Visibility.Hidden;
            sendButton.Background = empty ? B("#2D405A") : activeBlue;
        };
        entry.GotKeyboardFocus += delegate
        {
            Edit();
        };
        entry.PreviewMouseLeftButtonDown += delegate
        {
            Edit();
        };
        entry.PreviewKeyDown += (s, e) =>
        {
            if (e.Key == Key.Enter)
            {
                e.Handled = true;
                Submit();
            }
            if (e.Key == Key.Escape)
            {
                e.Handled = true;
                entry.Clear();
                LeavePanel();
                RefreshPanel();
            }
        };
        field.MouseLeftButtonDown += delegate
        {
            entry.Focus();
            Keyboard.Focus(entry);
            Edit();
        };
        sendButton.Click += delegate
        {
            Submit();
        };
        bar.Closing += (s, e) =>
        {
            if (locked && !ending)
            {
                e.Cancel = true;
                Dispatcher.BeginInvoke(new Action(() => Stop("用户已关闭")));
            }
        };
        var work = SystemParameters.WorkArea;
        dockScale = Math.Min(1, (wide - 4) / 776);
        bar.Width = 776 * dockScale;
        bar.Left = (wide - bar.Width) / 2;
        bar.Top = Math.Min(tall, work.Bottom) - FullHeight * dockScale;
        ResizeDock(compact);
    }

    void Edit()
    {
        if (!locked || editing || stopped)
            return;
        editing = true;
        if (!paused && !deferPause)
            SetPaused(true, "editing");
        RefreshPanel();
    }
    void RestoreFromDock()
    {
        if (!locked || bar == null || stopped || ending || editing || waitingFor != IntPtr.Zero || Held(1) ||
            Held(2))
            return;
        if (sessionClock.ElapsedMilliseconds - lastDockTouch > 700)
            return;
        IntPtr fg = GetForegroundWindow();
        if (fg != IntPtr.Zero && fg != H(bar))
            return;
        if (returnWindow != IntPtr.Zero && IsWindow(returnWindow))
            SetForegroundWindow(returnWindow);
    }
    void LeavePanel()
    {
        if (!locked)
            return;
        editing = false;
        if (Keyboard.FocusedElement == entry)
            Keyboard.ClearFocus();
        if (GetForegroundWindow() == H(bar) && returnWindow != IntPtr.Zero && IsWindow(returnWindow))
            SetForegroundWindow(returnWindow);
    }
    void ChangeSpeed(double value)
    {
        speed = Math.Max(.5, Math.Min(2, value));
        RefreshPanel();
    }
    void ToggleManual(bool value)
    {
        manual = value;
        if (!manual && confirming && pauseReason == "step")
            SetPaused(false, "manual");
        if (!manual)
            confirming = false;
        RefreshPanel();
        Flash(manual ? "逐步确认已开启，每次操作前会等你" : "已恢复连续演示");
    }
    void SetPaused(bool value, string why)
    {
        if (!locked || stopped)
            return;
        if (down && shared && !virtualOnly)
        {
            deferPause = value;
            if (value)
                pauseReason = why;
            RefreshPanel();
            return;
        }
        if (value)
        {
            paused = true;
            pauseReason = why;
        }
        else
        {
            if (paused && busy && AwayFromLesson())
            {
                Flash("请先切回刚才的窗口，再按继续。");
                return;
            }
            bool hadFocus = editing || paused;
            if (hadFocus)
                LeavePanel();
            if (paused)
                resumeSerial++;
            paused = confirming = deferPause = false;
            reviewIndex = -1;
            answer = null;
            pauseReason = "";
        }
        RefreshPanel();
        InvalidateVisual();
    }
    void RefreshPanel()
    {
        if (!locked || bar == null || ending)
            return;
        if (notify != null)
            notify.Stop();
        teach.Foreground = fast ? inactive : white;
        teach.Background = fast ? Brushes.Transparent : activeBlue;
        fastButton.Foreground = fast ? white : inactive;
        fastButton.Background = fast ? activeBlue : Brushes.Transparent;
        tempo.Content = speed.ToString("0.#", CultureInfo.InvariantCulture) + "×";
        pauseText.Text = paused ? (confirming ? "执行" : "继续") : deferPause ? "待停" : "暂停";
        pauseLabel.Text = pauseKey.StartsWith("Ctrl") ? "F8*" : pauseKey;
        stopLabel.Text = stopKey.StartsWith("Ctrl") ? "F9*" : stopKey;
        pauseLabel.Visibility = string.IsNullOrEmpty(pauseKey) ? Visibility.Collapsed : Visibility.Visible;
        glyph.Data = Geometry.Parse(paused ? "M0,0 L12,7 0,14 Z" : "M0,0 H4 V14 H0 Z M8,0 H12 V14 H8 Z");
        pauseButton.Background = paused ? B("#98F0D4") : B("#D9EBFF");
        pauseButton.ToolTip = (paused ? "继续当前步骤 " : "保留进度并暂停 ") + pauseKey;
        Part<Button>("Stop").ToolTip = "结束教学并关闭面板 " + stopKey;
        dot.Fill = paused ? gold : shared ? B("#FFB673") : live;
        kind.Text = (shared ? "系统鼠标" : "独立指针") + (paused ? "  ·  已暂停"
                                                          : totalSteps > 0 && currentStep > 0
                                                              ? "  ·  " + currentStep + "/" + totalSteps
                                                              : "");
        kind.Foreground = paused || shared ? gold : calm;
        replayButton.IsEnabled = history.Count > 0;
        track.Background = manual ? activeBlue : B("#536580");
        knob.HorizontalAlignment = manual ? HorizontalAlignment.Right : HorizontalAlignment.Left;
        field.BorderBrush = editing ? B("#89B8FA") : B("#39495F");
        hint.Foreground = editing ? B("#C4D7F2") : B("#A4B8D5");
        string message = shared ? "可输入「慢一点」或问题，点这里先暂停" : "输入问题或指令，例如「慢一点」";
        if (phase == "observing")
            message = "正在看页面变化，等待期间不会再次点击";
        if (standalone)
            message = "输入「慢一点」「大字」或「逐步」";
        if (deferPause)
            message = "已请求暂停，松开按键后停下";
        if (paused && pauseReason == "takeover")
            message = "你已接管鼠标，点继续后会重新定位。";
        else if (paused)
            message = confirming ? "看清了吗？按执行再做这一步" : "已暂停，继续时会接着刚才的动作";
        if (reviewIndex >= 0)
            message = "正在回看讲解，再点回看可翻到前一步";
        if (answer != null)
            message = confirming ? "已收到回答，按执行完成这一步" : "已收到回答，按继续返回演示";
        if (editing)
            message = "回车提交，Esc 取消输入";
        hint.Text = message;
        hint.ToolTip = message;
        rail.Visibility = totalSteps > 0 && currentStep > 0 ? Visibility.Visible : Visibility.Collapsed;
        progress.Width =
            688 * Math.Max(0, Math.Min(1, (currentStep - (phase == "idle" || phase == "done" ? 0 : .44)) /
                                              Math.Max(1.0, totalSteps)));
    }
    void Flash(string text)
    {
        if (!locked || bar == null)
            return;
        if (notify == null)
        {
            notify = new DispatcherTimer { Interval = TimeSpan.FromSeconds(3.6) };
            notify.Tick += delegate
            {
                notify.Stop();
                RefreshPanel();
            };
        }
        hint.Text = text;
        hint.ToolTip = text;
        hint.Foreground = B("#BADDFF");
        notify.Stop();
        notify.Start();
    }
    void ResetMessages()
    {
        notes.Clear();
        noteId = 0;
        feedback = "";
        reviewIndex = -1;
        answer = null;
        pauseKey = "F8";
        stopKey = "F9";
    }
    void Submit()
    {
        string cmd = entry.Text.Trim();
        if (cmd.Length == 0)
        {
            Flash("试试「高速」「逐步」「慢一点」");
            return;
        }
        entry.Clear();
        string k = cmd.ToLowerInvariant().Replace(" ", "").TrimEnd('。', '！', '!');
        if (k == "停止" || k == "结束" || k == "退出" || k == "stop")
        {
            Stop("用户已停止");
            return;
        }
        LeavePanel();
        if (k == "继续" || k == "播放" || k == "恢复" || k == "下一步" || k == "执行" || k == "resume")
        {
            SetPaused(false, "user");
            return;
        }
        if (k == "暂停" || k == "pause")
        {
            SetPaused(true, "user");
            return;
        }
        if (k == "回看" || k == "再讲一遍" || k == "上一步")
        {
            if (history.Count > 0)
                Review(k == "上一步" ? Math.Min(history.Count - 1, reviewIndex < 0 ? 1 : reviewIndex + 1) : 0);
            else
                Flash("还没有可回看的讲解");
            return;
        }
        if (k == "逐步" || k == "逐步确认" || k == "单步")
        {
            ToggleManual(true);
            return;
        }
        if (k == "连续" || k == "自动")
        {
            ToggleManual(false);
            return;
        }
        if (k == "收起")
        {
            ResizeDock(true);
            return;
        }
        if (k == "大字" || k == "大字号")
        {
            fontSize = "large";
            InvalidateVisual();
        }
        else if (k == "小字" || k == "小字号")
        {
            fontSize = "small";
            InvalidateVisual();
        }
        else if (k == "正常字号" || k == "标准字号")
        {
            fontSize = "normal";
            InvalidateVisual();
        }
        else if (k == "高速" || k == "高速模式")
            fast = true;
        else if (k == "演示" || k == "教学" || k == "教学演示" || k == "演示模式")
            fast = false;
        else if (k == "快一点" || k == "快点" || k == "加速")
            ChangeSpeed(speed + .5);
        else if (k == "慢一点" || k == "慢点" || k == "减速")
            ChangeSpeed(speed - .5);
        else if (new[] { "0.5", "1", "1.5", "2" }.Contains(k.TrimEnd('×', 'x', '倍')))
            ChangeSpeed(double.Parse(k.TrimEnd('×', 'x', '倍'), CultureInfo.InvariantCulture));
        else
        {
            if (standalone)
            {
                Flash("练习版支持回看、暂停、逐步和调速");
                return;
            }
            feedback = cmd;
            if (notes.Count == 16)
                notes.RemoveAt(0);
            notes.Add(cmd);
            noteId++;
            SetPaused(true, "question");
            Flash("已记下问题。等助手回答，或按继续。");
            return;
        }
        RefreshPanel();
        Flash(paused ? "已调整。按继续返回演示。" : "已调整");
    }

    void Review(int offset)
    {
        if (offset < 0 || offset >= history.Count)
            throw new ArgumentException("没有这条讲解。");
        SetPaused(true, "review");
        reviewIndex = offset;
        answer = null;
        RefreshPanel();
        InvalidateVisual();
    }
    void Reply(string text)
    {
        if (String.IsNullOrWhiteSpace(text))
            throw new ArgumentException("回复为空。");
        SetPaused(true, "reply");
        reviewIndex = -1;
        answer = new Card(tip, "问题解答", text, "", "answer", 0, 0);
        RefreshPanel();
        InvalidateVisual();
    }
    IntPtr Hook(IntPtr hwnd, int message, IntPtr w, IntPtr l, ref bool handled)
    {
        // Existing v3 bridges can finish an active client session after upgrading the host.
        // Numbered v4 connections and the practice window never process these messages.
        if (message == 0x800A && legacyControls && locked && !stopped && !ending)
        {
            handled = true;
            long code = w.ToInt64();
            if (code == 6)
                return (IntPtr)(1 | (paused ? 2 : 0) | (fast ? 4 : 0) | (shared ? 8 : 0) |
                                ((int)(speed * 2) << 4));
            if (code == 1 || code == 2)
            {
                bool shouldPause = code == 1;
                if ((paused || deferPause) != shouldPause)
                    SetPaused(shouldPause, "user");
            }
            else if (code == 3)
                Stop("已停止");
            else if (code == 4 || code == 5)
            {
                fast = code == 5;
                RefreshPanel();
            }
            else
                return IntPtr.Zero;
            return new IntPtr(1);
        }
        if (message == 0x312)
        {
            handled = true;
            if ((int)w == 9)
                Stop("用户按下停止键");
            else if ((int)w == 8)
                SetPaused(!(paused || deferPause), "user");
        }
        else if (message == 0x21)
        {
            lastDockTouch = sessionClock.ElapsedMilliseconds;
            if (waitingFor != IntPtr.Zero && Part<Button>("SelectApp").IsVisible)
            {
                var choose = Part<Button>("SelectApp");
                var hit = choose.PointFromScreen(Pos());
                if (hit.X >= 0 && hit.Y >= 0 && hit.X < choose.ActualWidth && hit.Y < choose.ActualHeight)
                    return IntPtr.Zero;
            }
            var p = entry.PointFromScreen(Pos());
            if (!compact && p.X >= 0 && p.Y >= 0 && p.X < entry.ActualWidth && p.Y < entry.ActualHeight)
            {
                if (practicing && lesson != null)
                    returnWindow = H(lesson);
                else if (GetForegroundWindow() != hwnd && GetForegroundWindow() != IntPtr.Zero)
                    returnWindow = GetForegroundWindow();
                Edit();
            }
            else
            {
                handled = true;
                return (IntPtr)3;
            }
        }
        return IntPtr.Zero;
    }

    void ResizeDock(bool folded)
    {
        if (folded && editing)
            LeavePanel();
        double bottom = bar.Top + bar.Height;
        compact = folded;
        root.Height = folded ? SmallHeight : FullHeight;
        bar.Height = root.Height * dockScale;
        lower.Visibility = folded ? Visibility.Collapsed : Visibility.Visible;
        foldGlyph.Data = Geometry.Parse(folded ? "M1,9 L7,3 13,9" : "M1,3 L7,9 13,3");
        foldButton.ToolTip = folded ? "展开输入栏" : "收起输入栏";
        if (bar.Top > tall / 2)
            bar.Top = bottom - bar.Height;
        ClampDock();
        RefreshPanel();
        InvalidateVisual();
    }
    void ClampDock()
    {
        double bottom = Math.Min(tall, SystemParameters.WorkArea.Bottom);
        bar.Left = Math.Max(0, Math.Min(wide - bar.Width, bar.Left));
        bar.Top = Math.Max(0, Math.Min(bottom - bar.Height, bar.Top));
        InvalidateVisual();
    }
    Rect DockRect()
    {
        return new Rect(bar.Left, bar.Top, bar.Width, bar.Height);
    }
    void Avoid(Rect path)
    {
        if (editing)
            return;
        if (displaced && !new Rect(dockHome, new Size(bar.Width, bar.Height)).IntersectsWith(path))
        {
            bar.Left = dockHome.X;
            bar.Top = dockHome.Y;
            displaced = false;
            ClampDock();
        }
        if (!DockRect().IntersectsWith(path))
            return;
        if (!displaced)
            dockHome = new Point(bar.Left, bar.Top);
        double w = bar.Width, h = bar.Height,
               b = Math.Max(0, Math.Min(tall, SystemParameters.WorkArea.Bottom) - h);
        var choices = new[] { new Point(bar.Left, bar.Top < tall / 2 ? b : 0), new Point(wide - w, b),
                              new Point(0, b), new Point(0, 0), new Point(wide - w, 0) };
        foreach (var p in choices)
        {
            if (new Rect(p.X, p.Y, w, h).IntersectsWith(path))
                continue;
            bar.Top = p.Y;
            bar.Left = p.X;
            displaced = true;
            ClampDock();
            return;
        }
    }
    void BeginIdleWatch()
    {
        watch = new DispatcherTimer { Interval = TimeSpan.FromMilliseconds(250) };
        watch.Tick += delegate
        {
            if (!locked || stopped)
                return;
            if (!DesktopReady())
            {
                Stop("桌面已锁定");
                return;
            }
            RestoreFromDock();
            CheckNativeHint();
            if ((!busy || paused) && !editing && (visible || answer != null || reviewIndex >= 0))
            {
                bool other = AwayFromLesson();
                if (hiddenBySwitch != other)
                {
                    hiddenBySwitch = other;
                    InvalidateVisual();
                }
            }
        };
        watch.Start();
    }
    void EndIdleWatch()
    {
        if (watch != null)
            watch.Stop();
        if (notify != null)
            notify.Stop();
        notify = watch = null;
    }
    void ResetPanel()
    {
        displaced = hiddenBySwitch = positionedByUser = false;
    }
}
