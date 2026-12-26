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
    TextBlock kind, hint, pauseText, pauseLabel, stopLabel;
    Button pauseButton, tempo, teach, fastButton, replayButton, sendButton, foldButton;
    TextBox entry;
    Border track, field;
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
        entry.ToolTip = "回车提交，Esc 取消。可输入「高速」「大字」「上一步」「逐步」「深色」或「减少动效」。";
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
        Part<Button>("Theme").Click += delegate { ChangeAppearance(!night); };
        Part<Button>("Theme").PreviewMouseRightButtonDown += (s,e) =>
        {
            e.Handled = true;
            ChangeAppearance(null);
        };
        ApplyAppearance();
        bar.PreviewKeyDown += PanelKey;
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
            PaintSend();
        };
        entry.GotKeyboardFocus += delegate
        {
            Edit();
        };
        entry.LostKeyboardFocus += delegate
        {
            if (locked && !ending && keyboardPanel) RefreshPanel();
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
                if (askKey!="" && (pauseReason=="editing" || pauseReason=="panel")) SetPaused(false,"user");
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
        if (!locked || bar == null || stopped || ending || editing || keyboardPanel || waitingFor != IntPtr.Zero || Held(1) ||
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
        if (keyboardPanel || Keyboard.FocusedElement == entry)
            Keyboard.ClearFocus();
        if (keyboardPanel) TabStops(false);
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
            pauseReason = interruption == "" ? why : "interrupted";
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
            if (interruption != "")
            {
                interruption = lastReason = "";
                // Acknowledge only. No discarded step is ever replayed.
            }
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
        var selected = B(night ? "#57575B" : "#FFFFFF");
        teach.Foreground = B(fast ? Muted : Ink);
        teach.Background = fast ? Brushes.Transparent : selected;
        fastButton.Foreground = B(fast ? Ink : Muted);
        fastButton.Background = fast ? selected : Brushes.Transparent;
        tempo.Content = speed.ToString("0.#", CultureInfo.InvariantCulture) + "×";
        pauseText.Text = paused ? (confirming ? "执行" : "继续") : deferPause ? "待停" : "暂停";
        KeyBadge("PauseCap", pauseLabel, pauseKey);
        KeyBadge("StopCap", stopLabel, stopKey);
        glyph.Visibility = pauseKey.Length > 3 ? Visibility.Collapsed : Visibility.Visible;
        Part<Border>("StopMark").Visibility = stopKey.Length > 3 ? Visibility.Collapsed : Visibility.Visible;
        glyph.Data = Geometry.Parse(paused ? "M0,0 L12,7 0,14 Z" : "M0,0 H4 V14 H0 Z M8,0 H12 V14 H8 Z");
        pauseButton.Background = B(Accent);
        pauseButton.Foreground = B(OnAccent);
        Part<Border>("PauseCap").BorderBrush = B(night ? "#680C2550" : "#85FFFFFF");
        pauseButton.ToolTip = (paused ? (confirming ? "执行这一步 " : "继续当前步骤 ") : "暂停并保留进度 ") + pauseKey;
        Part<Button>("Stop").ToolTip = "结束教学并关闭面板 " + stopKey;
        dot.Fill = B(shared ? Signal : Muted);
        string modeName = askKey != "" ? "指哪问哪 · " + askKey : shared ? "系统鼠标" : "独立指针";
        string counter = totalSteps > 0 && currentStep > 0 && totalSteps < 100 ? "  " + currentStep + "/" + totalSteps : "";
        kind.Text = interruption != "" ? "需核对" + counter : modeName + (paused ? " · 暂停" : counter);
        if (interruption != "")
        {
            pauseText.Text = "确认";
            pauseButton.ToolTip = "解除暂停，不会重放已取消的操作";
        }
        kind.Foreground = B(shared ? Signal : Muted);
        LabelControls();
        PaintOrbit();
        replayButton.IsEnabled = history.Count > 0;
        track.Background = B(manual ? Accent : (night ? "#757579" : "#808085"));
        knob.Fill = B(manual ? OnAccent : "#FFFFFF");
        knob.HorizontalAlignment = manual ? HorizontalAlignment.Right : HorizontalAlignment.Left;
        field.BorderBrush = B(entry.IsKeyboardFocused || editing && !keyboardPanel ? Accent : Well);
        hint.Foreground = B(Muted);
        string message = shared ? "点击这里暂停，随时提问" : "提个问题，或输入「慢一点」";
        if (askKey != "")
            message = askPrompt == "" ? "指向控件按 " + askKey + "，也可先写问题" : "问题已记下。指向控件后按 " + askKey;
        if (phase == "observing")
            message = "正在等待页面更新，不会重复点击";
        if (verifying!=null && verifying.active)
            message = "轮到你了。操作后会自动核对。";
        if (deferPause)
            message = "已请求暂停，松开按键后停下";
        if (paused && pauseReason == "takeover")
            message = "鼠标已交给你，继续后重新定位";
        else if (paused)
            message = confirming ? "准备好后，点「执行」" : "已暂停，可以提问或回看";
        if (interruption != "") message = lastReason + " 确认不会重放。";
        if (reviewIndex >= 0)
            message = "正在回看讲解，再点回看可翻到前一步";
        if (answer != null)
            message = confirming ? "已收到回答，按执行完成这一步" : "已收到回答，按继续返回演示";
        if (editing && entry.IsKeyboardFocused)
            message = "回车提交，Esc 取消输入";
        hint.Text = message;
        hint.ToolTip = message;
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
        hint.Foreground = B(Accent);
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
        if (askKey != "" && k != "继续" && k != "暂停")
        {
            askPrompt = cmd;
            if (paused && (pauseReason == "editing" || pauseReason=="panel")) SetPaused(false, "user");
            RefreshPanel();
            return;
        }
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
        if (k == "浅色" || k == "深色" || k == "跟随系统")
            ChangeAppearance(k == "跟随系统" ? (bool?)null : k == "深色");
        else if (k == "减少动效" || k == "恢复动效" || k == "系统动效")
        {
            motionOverride = k == "系统动效" ? (bool?)null : k == "减少动效";
            ApplyAppearance();
        }
        else if (k == "大字" || k == "大字号")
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
        Flash(paused ? "已调整，点「执行」或「继续」返回。" : "已调整");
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
            if ((int)w == 10 && panelHotkey)
                EnterPanel();
            else if ((int)w == 11 && askKey != "")
                PinQuestion();
            else if ((int)w == 9)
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
        if (folded && (editing || keyboardPanel))
            LeavePanel();
        double bottom = bar.Top + bar.Height;
        double centerX = bar.Left + bar.Width / 2;
        compact = folded;
        var columns = Part<Grid>("Deck").ColumnDefinitions;
        bool ask=askKey!="";
        bool simple=folded || ask;
        columns[0].Width = new GridLength(ask && !folded ? 218 : 166);
        columns[1].Width = new GridLength(simple ? 0 : 170);
        columns[2].Width = new GridLength(simple ? 0 : 69);
        columns[3].Width = new GridLength(simple ? 0 : 19);
        foreach (string id in new[] {"Modes","Tempo","Separator"})
            Part<FrameworkElement>(id).Visibility = simple ? Visibility.Collapsed : Visibility.Visible;
        if (ask)
        {
            Part<Grid>("Lower").ColumnDefinitions[3].Width=new GridLength(0);
            Part<Button>("Step").Visibility=Visibility.Collapsed;
            entry.ToolTip="写下问题后按回车，再把鼠标移到控件上按 "+askKey+"。";
            entry.MaxLength=140;
        }
        root.Width = folded ? 518 : ask ? 570 : 776;
        dockScale = Math.Min(1, (wide - 4) / root.Width);
        bar.Width = root.Width * dockScale;
        bar.Left = centerX - bar.Width / 2;
        root.Height = folded ? SmallHeight : FullHeight;
        bar.Height = root.Height * dockScale;
        lower.Visibility = folded ? Visibility.Collapsed : Visibility.Visible;
        foldGlyph.Data = Geometry.Parse(folded ? "M1,9 L7,3 13,9" : "M1,3 L7,9 13,3");
        foldButton.ToolTip = folded ? "展开控制台" : "收起控制台";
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
        if (editing || keyboardPanel)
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
        int themeTick = 0;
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
            WatchReview();
            WatchInspection();
            CheckNativeHint();
            if (++themeTick == 8)
            {
                themeTick = 0;
                if (night != (nightOverride ?? WindowsDark()) || lessMotion != (motionOverride ?? WindowsReduceMotion))
                {
                    ApplyAppearance();
                    RefreshPanel();
                }
            }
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
        keyboardPanel = panelHotkey = false;
        displaced = hiddenBySwitch = positionedByUser = false;
    }
}
