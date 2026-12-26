using System;
using System.Runtime.InteropServices;
using System.Text;
using System.Windows;
using System.Windows.Interop;

partial class Guide
{
    const string U = "user32.dll";
    [DllImport(U)]
    static extern bool SetProcessDPIAware();
    [DllImport(U)]
    static extern int GetSystemMetrics(int i);
#if QA
    // Timed PNG fixtures have no foreground app. Use an invariant surface only
    // in the offline fixture process, never for live desktop or focus tests.
    [DllImport(U)]
    static extern IntPtr GetDesktopWindow();
    [DllImport(U, EntryPoint="GetForegroundWindow")]
    static extern IntPtr ActualForegroundWindow();
    static IntPtr GetForegroundWindow()
    {
        return fixtureFolder == null ? ActualForegroundWindow() : GetDesktopWindow();
    }
#else
    [DllImport(U)]
    static extern IntPtr GetForegroundWindow();
#endif
    [DllImport(U)]
    static extern IntPtr WindowFromPoint(PT p);
    [DllImport(U)]
    static extern IntPtr GetAncestor(IntPtr h, int flags);
    [DllImport(U)]
    static extern bool IsChild(IntPtr parent, IntPtr child);

    // Read-only probes follow a genuine WS_CHILD to its GA_ROOT, even if
    // another process renders the toolbar. Never follow an owned dialog or
    // weaken the exact foreground/focus checks for mouse and keyboard input.
    IntPtr InspectionWindow()
    {
        var active=GetForegroundWindow();
        if(shared || active==IntPtr.Zero || (GetWindowLong(active,-16)&0x40000000)==0)
            return active;
        var root=GetAncestor(active,2);
        return root!=IntPtr.Zero && IsChild(root,active) ? root : IntPtr.Zero;
    }
    [DllImport(U)]
    static extern bool RegisterHotKey(IntPtr h, int id, uint mods, uint vk);
    [DllImport(U)]
    static extern int SetWindowLong(IntPtr h, int n, int style);
    [DllImport(U)]
    static extern int GetWindowLong(IntPtr h, int n);
    [DllImport(U)]
    static extern bool GetCursorPos(out PT p);
    [DllImport(U)]
    static extern bool SetCursorPos(int x, int y);
    [DllImport(U)]
    static extern short GetAsyncKeyState(int k);
    [StructLayout(LayoutKind.Explicit, Size = 40)]
    struct Input
    {
        [FieldOffset(0)]
        public uint type;
        [FieldOffset(16)]
        public int mouseData;
        [FieldOffset(20)]
        public uint mouseFlags;
        [FieldOffset(8)]
        public ushort vk;
        [FieldOffset(10)]
        public ushort scan;
        [FieldOffset(12)]
        public uint flags;
    }
    [DllImport(U)]
    static extern uint SendInput(uint n, Input[] a, int size);
    [DllImport("dwmapi.dll")]
    static extern int DwmFlush();
    struct PT
    {
        public int x, y;
        public PT(int a, int b)
        {
            x = a;
            y = b;
        }
    }
    static IntPtr H(Window w)
    {
        return new WindowInteropHelper(w).Handle;
    }
    static Point Pos()
    {
        PT p;
        if (!GetCursorPos(out p))
            throw new Exception("无法读取系统指针。");
        return new Point(p.x, p.y);
    }
    static IntPtr Target(Point p)
    {
        return GetAncestor(WindowFromPoint(new PT((int)p.X, (int)p.Y)), 2);
    }
    static bool Held(int key)
    {
        return GetAsyncKeyState(key) < 0;
    }

    [DllImport(U)]
    static extern bool SetForegroundWindow(IntPtr hwnd);
    [DllImport(U)]
    static extern bool GetWindowRect(IntPtr hwnd, out Bounds rect);
    [DllImport(U)]
    static extern bool IsWindow(IntPtr hwnd);
    [DllImport(U)]
    static extern uint GetWindowThreadProcessId(IntPtr hwnd, out uint processId);
    [DllImport(U)]
    static extern bool GetGUIThreadInfo(uint thread, ref GuiData data);
    [DllImport(U)]
    static extern uint GetDpiForSystem();
    [DllImport(U)]
    static extern IntPtr OpenInputDesktop(uint flags, bool inherit, uint access);
    [DllImport(U)]
    static extern bool CloseDesktop(IntPtr desktop);
    [DllImport(U, CharSet = CharSet.Unicode)]
    static extern bool GetUserObjectInformation(IntPtr obj, int which, StringBuilder name, int len,
                                                out int needed);
    [StructLayout(LayoutKind.Sequential)]
    struct Bounds
    {
        public int x, y, right, bottom;
    }
    [StructLayout(LayoutKind.Sequential)]
    struct GuiData
    {
        public int size, flags;
        public IntPtr active, focus, capture, menu, move, caret;
        public Bounds rect;
    }

    static bool DesktopReady()
    {
        var desktop = OpenInputDesktop(0, false, 1);
        if (desktop == IntPtr.Zero)
            return false;
        try
        {
            var name = new StringBuilder(128);
            int size;
            return GetUserObjectInformation(desktop, 2, name, name.Capacity * 2, out size) &&
                   string.Equals(name.ToString(), "Default", StringComparison.OrdinalIgnoreCase);
        }
        finally
        {
            CloseDesktop(desktop);
        }
    }

    static IntPtr FocusOf(IntPtr win)
    {
        uint pid;
        var data = new GuiData { size = Marshal.SizeOf(typeof(GuiData)) };
        var thread = GetWindowThreadProcessId(win, out pid);
        return thread != 0 && GetGUIThreadInfo(thread, ref data) ? data.focus : IntPtr.Zero;
    }

    struct Surface
    {
        public IntPtr window, focus;
        public uint pid;
        public Bounds rect;
        public Surface(IntPtr win)
        {
            window = win;
            focus = FocusOf(win);
            GetWindowThreadProcessId(win, out pid);
            GetWindowRect(win, out rect);
        }
        public bool Matches(IntPtr win, bool strictFocus)
        {
            if (win == IntPtr.Zero || win != window || !IsWindow(win))
                return false;
            var now = new Surface(win);
            return now.pid == pid && now.rect.Equals(rect) && (!strictFocus || now.focus == focus);
        }
    }

    static void SendWheel(int direction)
    {
        var input = new Input { type = 0, mouseFlags = 0x0800, mouseData = Math.Sign(direction) * 120 };
        if (SendInput(1, new[] { input }, 40) != 1)
            throw new InvalidOperationException("系统拒绝了滚轮操作。");
    }

    static void SendButton(bool rightSide, bool press)
    {
        uint mask = rightSide ? (press ? 8u : 16u) : (press ? 2u : 4u);
        var input = new Input { type = 0, mouseFlags = mask };
        if (SendInput(1, new[] { input }, 40) != 1)
            throw new InvalidOperationException("系统拒绝了鼠标输入。请确认窗口权限。");
    }

    void MoveSystem(Point dest, bool transit = false)
    {
        Validate(dest);
        if (!SetCursorPos((int)dest.X, (int)dest.Y))
            throw new InvalidOperationException("Windows 未接受指针移动，已停止。");
        // Allow for delayed position readback. Never issue another movement
        // to override the operator. Keep drag and ordinary input checks strict.
        if (native && !down)
            for (int i = 0; i < 3 && (Pos() - dest).Length > 2; i++)
                System.Threading.Thread.Sleep(5);
        var drift = (Pos() - dest).Length;
        if (transit && native && !down)
        {
            // Same threshold as Travel's next frame. Final placement and every
            // press remain strict. Give a larger displacement back to the user.
            if (drift > 6)
            {
                SetPaused(true, "takeover");
                Flash("鼠标位置有变化。确认后点继续，重新定位。");
            }
            return;
        }
        if (drift > 2)
            throw new ActionBlocked("pointer", "系统指针与目标不符，未发送点击。");
    }

    static void VerifyHandsFree()
    {
        foreach (int key in new[] { 1, 2, 4, 5, 6, 16, 17, 18, 91, 92 })
            if (Held(key))
                throw new InvalidOperationException("已检测到按键，请先松开鼠标和修饰键。");
    }
}
