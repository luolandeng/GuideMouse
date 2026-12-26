using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Text;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows;
using System.Windows.Interop;
using System.Windows.Markup;
using System.Windows.Media;
using System.Windows.Threading;

[assembly:AssemblyTitle("GuideMouse")]
[assembly:AssemblyProduct("GuideMouse MCP")]
[assembly:AssemblyVersion("4.12.0.0")]

sealed class Request
{
    public long id { get; set; }
    public long expectedWindow { get; set; }
    public string expectedTitle { get; set; }
    public long owner { get; set; }
    public int x { get; set; }
    public int y { get; set; }
    public int x2 { get; set; }
    public int y2 { get; set; }
    public int step { get; set; }
    public int ticks { get; set; }
    public int total { get; set; }
    public int offset { get; set; }
    public int floor { get; set; }
    public double seconds { get; set; }
    public double speed { get; set; }
    public bool? manual { get; set; }
    public string appearance { get; set; }
    public string motion { get; set; }
    public bool? compact { get; set; }
    public bool? capture { get; set; }
    public string cue { get; set; }
    public Request protect { get; set; }
    public bool? ribbon { get; set; }
    public string op { get; set; }
    public string text { get; set; }
    public string value { get; set; }
    public string title { get; set; }
    public string keys { get; set; }
    public string mode { get; set; }
    public string button { get; set; }
    public string pointer { get; set; }
    public Request check { get; set; }
    public string[] labels { get; set; }
    public string label { get; set; }
    public string target { get; set; }
    public string wait_for { get; set; }
    public string shape { get; set; }
    public string font { get; set; }
    public Request[] steps { get; set; }
}

partial class Guide : FrameworkElement
{
    const string VersionTag = "4.12.0";
    static readonly JavaScriptSerializer json = new JavaScriptSerializer { MaxJsonLength = 1024 * 256 };
    static readonly Application app = new Application { ShutdownMode = ShutdownMode.OnExplicitShutdown };
    static readonly HashSet<string> jobs =
        new HashSet<string> { "move",       "explain",      "drag",        "click",      "highlight",
                              "type",       "hotkey",       "wait",        "sequence", "guarded", "screenshot",
                              "hover",      "scroll",       "focus",       "find_text",  "sw_plane",
                              "sw_ring",    "cad_start",    "cad_preview", "cad_center", "cad_restore",
                              "locate_controls", "ui_probe", "ui_show", "ui_teach", "ui_act", "cad_tools", "cad_caption", "cad_finish", "cad_position", "practice" };
    System.Threading.Mutex gate;
    readonly Stopwatch sessionClock = new Stopwatch();
    int sw = GetSystemMetrics(0), sh = GetSystemMetrics(1);
    int currentStep, totalSteps, completed, resumeSerial;
    string fontSize = "normal";
    bool quietTest = false;
    // Only the unnumbered v3 pipe protocol used window messages for transport controls.
    bool legacyControls;
    long epoch;
    double scale, wide, tall, speed = 1;
    bool paused, stopped, locked, busy, fast, shared, manual, deferPause, ending, exiting, confirming, compact,
        editing;
    bool sequence, afterClick, native, virtualOnly;
    string lastReason = "", action = "", phase = "", pauseReason = "";
    string interruption = "";

    // A guard refused the action. Keep the session, but discard the batch and
    // any authority derived from a previous field click or window observation.
    sealed class ActionBlocked : InvalidOperationException
    {
        internal readonly string code;
        internal ActionBlocked(string code, string message) : base(message) { this.code = code; }
    }

    void InterruptLesson(string code, string reason)
    {
        Release();
        inputTicket = null;
        observed = popupTarget = default(Surface);
        visible = physical = dragging = confirming = deferPause = false;
        card = answer = null;
        reviewIndex = -1;
        interruption = code;
        lastReason = reason;
        StopVerification("stopped");
        SetPaused(true, "interrupted");
        InvalidateVisual();
    }
    Window layer, bar;
    IntPtr returnWindow;
    Surface observed, front, popupTarget;
    StreamWriter output;

    Point ToDip(Point p)
    {
        return new Point(p.X / scale, p.Y / scale);
    }
    Point Physical(Point p)
    {
        return new Point(Math.Round(p.X * scale), Math.Round(p.Y * scale));
    }
    void Validate(Point p)
    {
        if (p.X < 0 || p.Y < 0 || p.X >= sw || p.Y >= sh)
            throw new ArgumentException("目标超出主屏像素范围。");
    }
    static T Load<T>(string resource)
        where T : class
    {
        using (var stream = Assembly.GetExecutingAssembly().GetManifestResourceStream(resource))
        {
            if (stream == null)
                throw new InvalidOperationException("缺少教学界面资源，请重新构建或解压完整安装包。");
            return (T)XamlReader.Load(stream);
        }
    }

    void Start(Request r)
    {
        if (quietTest && r.pointer == "shared")
            throw new InvalidOperationException("Offline tests cannot send input.");
        if (locked || busy)
            throw new InvalidOperationException("已有会话。请调整现有设置，或先结束再开始。");
        if (!DesktopReady())
            throw new InvalidOperationException("桌面不可用，请先解锁。");
        if (gate==null)
        {
            string gateName=@"Local\GuideMouse.Active";
#if QA
            // Only the non-rendering, input-disabled test pipe has a private lock.
            // Interactive preview and production must still exclude one another.
            if(quietTest) gateName=@"Local\GuideMouse.Offline";
#endif
            gate=new System.Threading.Mutex(false,gateName);
        }
        try
        {
            locked = gate.WaitOne(0);
        }
        catch (System.Threading.AbandonedMutexException)
        {
            locked = true;
        }
        if (!locked)
            throw new InvalidOperationException("另一位助手正在教学，请先结束它的演示。");
        try
        {
            sw = GetSystemMetrics(0);
            sh = GetSystemMetrics(1);
            scale = GetDpiForSystem() / 96.0;
            wide = sw / scale;
            tall = sh / scale;
            if (wide < 580 || tall < 420)
                throw new InvalidOperationException("屏幕可用空间不足，请调整缩放。");
            legacyControls = r.id == 0 && output != null && !quietTest;
            epoch++;
            inputTicket = null;
            completed = currentStep = totalSteps = resumeSerial = 0;
            stopped = paused = deferPause = editing = confirming = sequence = false;
            shared = r.pointer == "shared";
            fast = r.mode == "fast";
            manual = r.manual == true;
            compact = r.compact == true;
            ConfigureAppearance(r, true);
            speed = r.speed > 0 ? r.speed : 1;
            fontSize = r.font ?? "normal";
            interruption = lastReason = action = phase = pauseReason = "";
            returnWindow = GetForegroundWindow();
            observed = front = new Surface(returnWindow);
            var initial = ToDip(Pos());
            tip = initial.X < 0 || initial.Y < 0 || initial.X >= wide || initial.Y >= tall
                      ? new Point(wide / 2, tall / 2)
                      : initial;
            ResetInk();
            ResetMessages();
            restoreReport = focusedApp = "";
            layer = new Window { WindowStyle = WindowStyle.None,
                                 AllowsTransparency = true,
                                 Background = Brushes.Transparent,
                                 ResizeMode = ResizeMode.NoResize,
                                 ShowActivated = false,
                                 Focusable = false,
                                 ShowInTaskbar = false,
                                 Topmost = true,
                                 Left = 0,
                                 Top = 0,
                                 Width = wide,
                                 Height = tall,
                                 Content = this };
            layer.SourceInitialized += delegate
            {
                var hwnd = H(layer);
                SetWindowLong(hwnd, -20, GetWindowLong(hwnd, -20) | 0x080000A0);
            };
            BuildPanel();
            FitCadDock(returnWindow);
            if (!quietTest)
            {
                layer.Show();
                bar.Show();
                HwndSource.FromHwnd(H(bar)).AddHook(Hook);
                var handle = H(bar);
                panelHotkey = RegisterHotKey(handle, 10, 0x4003, 0x47);
                if (r.value == "ask" && !shared)
                {
                    askKey = RegisterHotKey(handle, 11, 0x4000, 118) ? "F7" :
                        RegisterHotKey(handle, 11, 0x4003, 81) ? "Ctrl+Alt+Q" : "";
                    if (askKey == "") throw new InvalidOperationException("提问快捷键被占用。");
                    ResizeDock(compact);
                }
                pauseKey = RegisterHotKey(handle, 8, 0x4000, 119) ? "F8" : "";
                stopKey = RegisterHotKey(handle, 9, 0x4000, 120) ? "F9" : "";
                if (stopKey == "")
                    stopKey = RegisterHotKey(handle, 9, 0x4003, 120) ? "Ctrl+Alt+F9" : "";
                if (stopKey == "")
                    throw new InvalidOperationException("无法注册紧急停止快捷键。");
                if (pauseKey == "")
                    pauseKey = RegisterHotKey(handle, 8, 0x4003, 119) ? "Ctrl+Alt+F8" : "";
            }
            RefreshPanel();
            sessionClock.Restart();
            BeginIdleWatch();
        }
        catch
        {
            Stop("初始化失败");
            End();
            throw;
        }
    }

    void Stop(string reason)
    {
        if (!locked)
            return;
        interruption = "";
        lastReason = reason;
        StopVerification("stopped");
        stopped = true;
        paused = false;
        deferPause = false;
        Release();
        visible = false;
        InvalidateVisual();
        if (bar != null)
            bar.Hide();
        if (layer != null)
            layer.Hide();
        if (!busy)
            End();
    }
    void End()
    {
        if (!locked)
            return;
        ending = true;
        try
        {
            sessionClock.Stop();
            EndIdleWatch();
            Release();
            ResetInk();
            ResetPanel();
            ClearInspector();
            if (lesson != null && lesson.IsVisible)
            {
                lesson.Topmost = false;
                SetWindowPos(H(lesson), new IntPtr(-2), 0, 0, 0, 0, 0x13);
            }
            if (layer != null)
            {
                layer.Content = null;
                layer.Close();
            }
            if (bar != null)
                bar.Close();
        }
        finally
        {
            layer = null;
            bar = null;
            ending = false;
            locked = false;
            paused = confirming = editing = afterClick = native = sequence = virtualOnly = false;
            phase = action = pauseReason = "";
            gate.ReleaseMutex();
        }
    }
    void Exit()
    {
        if (exiting)
            return;
        exiting = true;
        Stop("连接已关闭");
        End();
        app.Shutdown();
    }
    void CheckStop()
    {
        if (stopped || !locked)
            throw new OperationCanceledException("教学已停止");
        if (GetSystemMetrics(0) != sw || GetSystemMetrics(1) != sh ||
            Math.Abs(GetDpiForSystem() / 96.0 - scale) > .001)
            throw new InvalidOperationException("屏幕尺寸或缩放发生了变化。");
    }
    // GetForegroundWindow can be NULL briefly while the dock processes a mouse press.
    // No real input is sent during this grace period; a different app is never accepted.
    async Task Stabilize()
    {
        for (int i = 0; i < 35; i++)
        {
            CheckStop();
            var current = GetForegroundWindow();
            if (current != IntPtr.Zero && (current != H(bar) || paused || editing))
                return;
            RestoreFromDock();
            await Task.Delay(10);
        }
    }
    // A learner may pause to take notes in another window. Keep the original target
    // pinned until they return. Never bring a different application to the front.
    bool AwayFromLesson()
    {
        if (!locked || front.window == IntPtr.Zero || bar == null)
            return false;
        var fg = inspectionCard!=null && card==inspectionCard ? InspectionWindow() : GetForegroundWindow();
        if (fg == IntPtr.Zero || fg == H(bar) || fg == front.window)
            return false;
        if (shared && GetAncestor(fg, 3) == front.window)
        {
            var title = new StringBuilder(64);
            GetWindowText(fg, title, title.Capacity);
            if (title.ToString() == "CAcDynInputWndControl")
                return false;
        }
        return !practicing || lesson == null || (fg != H(lesson) && fg != passiveOwner);
    }
    void Check()
    {
        CheckStop();
        var fg = GetForegroundWindow();
        if (fg == H(bar) && (paused || editing))
            return;
        if (practicing && !shared && lesson != null &&
            (fg == H(lesson) || (fg != IntPtr.Zero && fg == passiveOwner)))
        {
            if (lesson.WindowState == WindowState.Minimized)
                throw new OperationCanceledException("练习窗口已最小化。");
            return;
        }
        if (courseRequest != null)
        {
            var title = new StringBuilder(1025);
            GetWindowText(fg, title, title.Capacity);
            if (fg.ToInt64() != courseRequest.expectedWindow || title.ToString() != courseRequest.expectedTitle)
                throw new ActionBlocked("window", "教学窗口或文档已切换，请核对当前进度。");
        }
        if (sequence && !observed.Matches(fg, false))
            throw new ActionBlocked("window", "窗口已切换或移动，已取消后续步骤。");
        if (!afterClick && !front.Matches(fg, false))
            throw new ActionBlocked("window", "前台窗口已变化，请重新定位。");
    }
    void Guard(Point p, IntPtr expected)
    {
        Check();
        var actual = Target(p);
        bool samePopup = popupTarget.window != IntPtr.Zero && popupTarget.Matches(actual, false) &&
                         popupTarget.pid == front.pid && GetAncestor(actual, 3) == front.window && !sequence &&
                         !native;
        if (expected == IntPtr.Zero || expected == H(bar) || expected == H(layer) ||
            (actual != expected && !samePopup))
            throw new ActionBlocked("target", "目标已被遮挡或切换。");
        if (popupTarget.window != IntPtr.Zero && !samePopup)
            throw new ActionBlocked("target", "弹出面板已经改变，已取消本次操作。");
    }
    async Task<System.Drawing.Bitmap> Grab(System.Drawing.Rectangle clip, Surface snapshot, bool inspectionOnly=false)
    {
#if QA
        if (quietTest && fixtureFolder != null)
            return TestFrame(clip);
#endif
        if (quietTest)
            throw new InvalidOperationException("Offline tests cannot capture the display.");
        if (editing)
            throw new InvalidOperationException("请先结束控制台输入。");
        if (!DesktopReady())
            throw new InvalidOperationException("桌面不可用，无法截图。");
        bool showing = locked;
        var bitmap = new System.Drawing.Bitmap(clip.Width, clip.Height,
                                               System.Drawing.Imaging.PixelFormat.Format32bppRgb);
        try
        {
            try
            {
                if (showing)
                {
                    bool clearDock = DockRect().IntersectsWith(new Rect(
                        ToDip(new Point(clip.Left, clip.Top)), ToDip(new Point(clip.Right, clip.Bottom))));
                    bool clearInk = visible || answer != null || reviewIndex >= 0;
                    if (clearDock)
                        bar.Opacity = 0;
                    if (clearInk)
                        layer.Opacity = 0;
                    if (clearDock || clearInk)
                    {
                        await Dispatcher.Yield(DispatcherPriority.ApplicationIdle);
                        await Task.Delay(32);
                        DwmFlush();
                        CheckStop();
                    }
                }
                if (!snapshot.Matches(inspectionOnly ? InspectionWindow() : GetForegroundWindow(), false))
                    throw new ActionBlocked("window", "截图期间前台窗口已变化。");
                using (var g = System.Drawing.Graphics.FromImage(bitmap))
                    g.CopyFromScreen(clip.X, clip.Y, 0, 0, bitmap.Size);
            }
            finally
            {
                if (locked && !stopped)
                {
                    layer.Opacity = bar.Opacity = 1;
                }
            }
            return bitmap;
        }
        catch
        {
            bitmap.Dispose();
            throw;
        }
    }
    System.Drawing.Rectangle CaptureArea(Request r)
    {
        if ((r.x | r.y | r.x2 | r.y2) == 0)
            return new System.Drawing.Rectangle(0, 0, sw, sh);
        if (r.x < 0 || r.y < 0 || r.x2 <= r.x || r.y2 <= r.y || r.x2 > sw || r.y2 > sh)
            throw new ArgumentException("截图区域超出主屏。");
        return System.Drawing.Rectangle.FromLTRB(r.x, r.y, r.x2, r.y2);
    }

    async Task<string> Capture(Request r, byte[] baseline = null)
    {
        var snapshot = new Surface(GetForegroundWindow());
        bool showing = locked;
        if (!showing)
        {
            sw = GetSystemMetrics(0);
            sh = GetSystemMetrics(1);
        }
        while (true)
        {
            if (r.wait_for != null)
            {
                await RespectPause();
                if (!snapshot.Matches(GetForegroundWindow(), false))
                    throw new ActionBlocked("window", "请先核对窗口，再重新观察。");
            }
            using (var bitmap = r.wait_for == null ? await Grab(CaptureArea(r), snapshot)
                                                    : await Observe(r, snapshot, baseline))
            {
                int sampleSerial = resumeSerial;
                var result =
                    await Task.Run(() =>
                                   {
                                       using (var stream = new MemoryStream())
                                       {
                                           bitmap.Save(stream, System.Drawing.Imaging.ImageFormat.Png);
                                           return Convert.ToBase64String(stream.GetBuffer(), 0, (int)stream.Length);
                                       }
                                   });
                if (showing)
                    CheckStop();
                if (r.wait_for != null && (paused || editing || sampleSerial != resumeSerial))
                    continue;
                if (!snapshot.Matches(GetForegroundWindow(), false))
                    throw new ActionBlocked("window", "界面已切换，已丢弃过期截图。");
                observed = snapshot;
                return result;
            }
        }
    }

    Request courseRequest;
    async Task<string> Perform(Request r)
    {
        courseRequest = r.expectedWindow == 0 ? null : r;
        try { return await PerformBound(r); }
        finally { courseRequest = null; }
    }

    async Task<string> PerformBound(Request r)
    {
        observation = null;
        bool gated = r.op == "guarded";
        if (gated)
        {
            if (r.capture == false || r.x2 == 0)
                throw new ArgumentException("连续检查需要返回区域。");
            r.op = "sequence";
        }
        if (r.wait_for != null)
        {
            if (!locked || r.capture == false || (r.op != "sequence" && r.op != "screenshot") ||
                String.IsNullOrWhiteSpace(r.wait_for) || r.wait_for.Length > 80)
                throw new ArgumentException("请先启动教学并指定要观察的区域和条件。");
            var area = CaptureArea(r);
            if (r.x2 == 0 || (long)area.Width * area.Height > 1500000)
                throw new ArgumentException("请将观察区域限制在 150 万像素以内。");
#if QA
            if (quietTest && fixtureFolder != null)
                fixtureTimer.Reset();
#endif
        }
        if (r.op == "screenshot")
        {
            if (r.wait_for != null)
            {
                await RespectPause();
                front = new Surface(GetForegroundWindow());
                returnWindow = front.window;
            }
            return await Capture(r);
        }
        CheckStop();
        if (r.op == "ui_probe" || r.op == "ui_show" || r.op=="ui_teach" || r.op=="ui_act")
        {
            await InspectInterface(r);
            return null;
        }
        if (r.op == "find_text" || r.op == "sw_plane" || r.op == "sw_ring")
        {
            await LocateLabel(r);
            return null;
        }
        if (r.op == "locate_controls")
        {
            await LocateControls(r);
            return null;
        }
        if (r.op == "cad_tools")
        {
            await ReadRibbon(r);
            return null;
        }
        if (r.op == "focus")
        {
            await FocusApplication(r.value, r.seconds, r.title,r.owner);
            return null;
        }
        if (r.op == "sequence")
        {
            if (r.steps == null || r.steps.Length < 1 || r.steps.Length > 12)
                throw new ArgumentException("每组限 1 到 12 步。");
            // Reject bad output geometry before sending even the first click.
            if (r.capture != false)
                CaptureArea(r);
            for (int i = 0; i < r.steps.Length; i++)
            {
                ValidateStep(r.steps[i], true);
                var item = r.steps[i];
                if (item.check != null || item.target != null)
                {
                    if (!gated) throw new ArgumentException("请使用带检查的连续操作。");
                    ValidateCheckpoint(item, i == r.steps.Length - 1);
                }
                if (item.op == "fill" && item.check == null && i != r.steps.Length - 1)
                    throw new ArgumentException("输入后先看页面，再决定下一步。");
            }
            await RespectPause();
            sequence = true;
            front = observed;
            Check();
            return gated ? await GuardedSequence(r) : await CheckedSteps(r);
        }
        else if (r.op == "practice")
        {
            await Practice();
        }
        else
        {
            ValidateStep(r, false);
            if (r.op != "wait" && r.op != "cad_restore")
            {
                currentStep = r.step;
                totalSteps = r.total;
            }
            await Execute(r);
            CheckStop();
            completed = 1;
            if (shared && (r.op == "type" || r.op == "hotkey" || r.op == "click" || r.op == "drag"))
            {
                var now = new Surface(GetForegroundWindow());
                // Same-window focus changes are expected when selecting a textbox.
                // A dialog opening or an app switch requires a new observation first.
                if (front.Matches(now.window, false))
                    observed = now;
            }
        }
        return null;
    }

    void Control(Request r)
    {
        if (r.op == "status")
            return;
        if (r.op == "start")
        {
            Start(r);
            return;
        }
        if (r.op == "stop")
        {
            Stop(r.value == "client_cancelled" ? "客户端取消调用，教学已停止。"
                 : r.value == "control_failure" ? "状态通道异常，教学已停止。"
                 : "已停止");
            return;
        }
        CheckStop();
        switch (r.op)
        {
        case "pause":
            SetPaused(true, "user");
            break;
        case "ask_status":
            if (askKey!="" && askSerial==r.owner && !paused && !stopped && !editing)
            {
                if (r.capture==false)
                {
                    visible=false;
                    InvalidateVisual();
                }
                Flash(r.text);
            }
            break;
        case "interrupt":
            if (busy || down || r.owner != epoch)
                throw new ArgumentException("当前教学步骤或会话已变更。");
            if (interruption == "")
                InterruptLesson("cad_check", "CAD 状态需核对，后续输入已取消。");
            break;
        case "takeover":
            if (!paused)
            {
                SetPaused(true, "takeover");
                Flash("你已接管鼠标。按继续后会回到演示位置。");
            }
            break;
        case "resume":
            SetPaused(false, "user");
            break;
        case "mode":
            if (r.appearance != null || r.motion != null)
            {
                ConfigureAppearance(r, false);
                ApplyAppearance();
            }
            if (r.mode != null)
                fast = r.mode == "fast";
            if (r.speed > 0)
                speed = r.speed;
            if (r.font != null)
            {
                fontSize = r.font;
                InvalidateVisual();
            }
            if (r.manual.HasValue)
                ToggleManual(r.manual.Value);
            if (r.compact.HasValue)
                ResizeDock(r.compact.Value);
            RefreshPanel();
            break;
        case "review":
            Review(r.offset);
            break;
        case "reply":
            Reply(r.text);
            break;
        case "clear":
        case "hide":
            if (busy)
                throw new InvalidOperationException("正在演示，请等待当前动作完成。");
            if (r.op == "clear")
            {
                marks.Clear();
                area = Rect.Empty;
                card = null;
                reviewIndex = -1;
                answer = null;
                visible = false;
                RefreshPanel();
                InvalidateVisual();
            }
            else
            {
                visible = false;
                reviewIndex = -1;
                answer = null;
                InvalidateVisual();
            }
            break;
        default:
            throw new ArgumentException("未知指令。");
        }
    }

    async void Dispatch(string line)
    {
        if (exiting)
            return;
        long id = 0;
        string error = "", png = null;
        bool executing = false;
        try
        {
            Request r = json.Deserialize<Request>(line);
            id = r.id;
            if (jobs.Contains(r.op))
            {
                if (quietTest && (r.op == "practice" ||
                    ((r.op == "screenshot" || r.op == "guarded" || (r.op == "sequence" && r.capture != false))
#if QA
                        && fixtureFolder == null
#endif
                    )))
                    throw new InvalidOperationException("Not allowed offline.");
                if (busy)
                    throw new InvalidOperationException("上一动作仍在进行，本次请求未执行。");
                if (interruption != "" && (r.op != "screenshot" || r.wait_for != null))
                    throw new ArgumentException("上一步已取消，请先核对画面。解除暂停不会重放操作。");
                executing = busy = true;
                if (interruption == "") completed = 0;
#if QA
                if (quietTest && r.op == "wait" && r.cue == "qa_block")
                    throw new ActionBlocked("snap", "指定位置没有出现绿色捕捉标记，已取消点击。");
#endif
                png = await Perform(r);
            }
            else
                Control(r);
        }
        catch (Exception ex)
        {
            error = ex.Message;
            if (executing && locked && (!(ex is ArgumentException) || completed > 0 || down || stopped))
            {
                if (sequence)
                    error += " 已完成 " + completed + " 步。";
                var blocked = ex as ActionBlocked;
                if (!stopped && blocked != null)
                {
                    InterruptLesson(blocked.code, ex.Message);
                    error += "控制台仍在线。核对画面后再继续，本次操作不会重放。";
                }
                else
                {
                    error += "请检查画面，不要自动重试。";
                    if (!stopped) Stop(ex.Message);
                }
            }
        }
        finally
        {
            if (executing)
            {
                busy = sequence = afterClick = native = virtualOnly = false;
                if (stopped)
                    End();
                else if (locked)
                {
                    phase = "idle";
                    RefreshPanel();
                }
            }
        }
        if (exiting)
            return;
        Respond(id, error, png);
    }

    void Respond(long id, string error, string png)
    {
        try
        {
            var data = new { id = id,
                             version = VersionTag,
                             observation = png == null ? null : observation,
                             error = error,
                             active = locked && !stopped,
                             busy = busy,
                             paused = paused,
                             away = paused && AwayFromLesson(),
                             dock_active = locked && bar != null && GetForegroundWindow() == H(bar),
                             resume_token = resumeSerial,
                             pause_pending = deferPause,
                             pause_reason = pauseReason,
                             interruption = interruption,
                             feedback = feedback,
                             note_id = noteId,
                             notes = notes.ToArray(),
                             width = sw,
                             height = sh,
                             mode = fast ? "fast" : "teach",
                             speed = speed,
                             pointer = shared ? "shared" : "virtual",
                             manual = manual,
                             compact = compact,
                             font = fontSize,
                             step = currentStep,
                             total = totalSteps,
                             practice = PracticeStatus(),
                             last_focus = focusedApp,
                             phase = phase,
                             action = action,
                             completed = completed,
                             reason = lastReason,
                             restore_result = restoreReport,
                             has_review = history.Count > 0,
                             pause_key = pauseKey,
                             stop_key = stopKey,
                             panel_key = panelHotkey ? "Ctrl+Alt+G" : "",
                             ask_key = askKey,
                             ask_id = askSerial,
                             ui_review = verifying==null ? latestReview : verifying.Export(),
                             appearance = night ? "dark" : "light",
                             reduced_motion = lessMotion,
                             panel = locked ? H(bar).ToInt64() : 0,
                             elapsed_ms = sessionClock.ElapsedMilliseconds,
                             session = epoch };
            var body = json.Serialize(data);
            if (id == inspectionId && inspection != null)
            {
                var extra = json.Deserialize<Dictionary<string, object>>(body);
                extra["interface"] = inspection;
                body = json.Serialize(extra);
                inspection = null;
            }
            if (id == ribbonRequest && ribbonHits != null)
            {
                var extra = json.Deserialize<Dictionary<string, object>>(body);
                extra["tools"] = ribbonHits;
                body = json.Serialize(extra);
                ribbonHits = null;
            }
            if (id == labelRequest && locations != null)
            {
                var buffer = json.Deserialize<Dictionary<string, object>>(body);
                buffer["matches"] = locations;
                buffer["language"] = readLanguage;
                body = json.Serialize(buffer);
                locations = null;
                labelRequest = -1;
            }
            if (png == null)
                output.WriteLine(body);
            else
                output.WriteLine(body + "\t" + png);
        }
        catch (IOException)
        {
            Exit();
        }
    }

    async void ReadPipe()
    {
        var utf8 = new UTF8Encoding(false);
        output = new StreamWriter(Console.OpenStandardOutput(), utf8, 65536) { AutoFlush = true };
        using (var input = new StreamReader(Console.OpenStandardInput(), utf8))
        {
            try
            {
                while (!exiting)
                {
                    var line = await Task.Run(() => input.ReadLine());
                    if (line == null)
                        break;
                    Dispatch(line);
                }
            }
            catch (IOException)
            {
            }
            finally
            {
                Exit();
            }
        }
    }

    [STAThread]
    static void Main(string[] args)
    {
        SetProcessDPIAware();
        var host = new Guide();
        app.DispatcherUnhandledException += (s, e) =>
        {
            try
            {
                host.Stop("渲染异常");
                host.End();
            }
            catch
            {
            }
            try
            {
                Console.Error.WriteLine(e.Exception);
            }
            catch
            {
            }
            app.Shutdown(1);
            e.Handled = true;
        };
        app.Startup += delegate
        {
#if QA
            if (args.Contains("--fields"))
            {
                host.FieldChecks(args);
                return;
            }
            if (args.Contains("--proof"))
            {
                host.MakeProof(args);
                return;
            }
            if (args.Contains("--layouts"))
            {
                host.CheckLayouts(args);
                return;
            }
            if (args.Contains("--offline"))
            {
                host.quietTest = true;
                if (args.Length == 3 && args[1] == "--frames") fixtureFolder = args[2];
                host.ReadPipe();
                return;
            }
#endif
            if (args.Contains("--pipe"))
                host.ReadPipe();
            else
                app.Shutdown();
        };
        app.Run();
    }
}
