using System;
using System.Diagnostics;
using System.Windows;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading.Tasks;
using System.Collections.Generic;

partial class Guide
{
    delegate bool Visitor(IntPtr h, IntPtr data);
    [DllImport(U)]
    static extern bool EnumWindows(Visitor callback, IntPtr data);
    [DllImport(U)]
    static extern bool IsWindowVisible(IntPtr window);
    [DllImport(U)]
    static extern bool IsIconic(IntPtr window);
    [DllImport(U)]
    static extern bool ShowWindowAsync(IntPtr window, int state);
    [DllImport(U, CharSet = CharSet.Unicode)]
    static extern int GetWindowText(IntPtr window, StringBuilder text, int maxLength);
    string focusedApp = "";
    IntPtr waitingFor;

    static IntPtr LocateWindow(string target, string exact = null, long processId=0)
    {
        string executable = target == "autocad" ? "acad" : target == "solidworks" ? "SLDWORKS" : "";
        bool byTitle = target == "window" && !String.IsNullOrWhiteSpace(exact) && exact.Length <= 256;
        if(processId<0 || processId>Int32.MaxValue || (processId!=0 && !byTitle))
            throw new ArgumentException("进程编号只能用于指定标题的窗口。");
        if (executable == "" && !byTitle)
            throw new ArgumentException("请指定完整的窗口标题。");
        var ids = new HashSet<uint>();
        if (!byTitle)
        {
            foreach (var process in Process.GetProcessesByName(executable))
            {
                using (process) ids.Add((uint)process.Id);
            }
        }
        uint self;
        using (var process = Process.GetCurrentProcess()) self = (uint)process.Id;
        var candidates = new List<IntPtr>();
        EnumWindows(delegate(IntPtr h, IntPtr unused) {
            uint pid;
            GetWindowThreadProcessId(h, out pid);
            if(processId!=0 && pid!=processId) return true;
            if ((!byTitle && !ids.Contains(pid)) || pid == self || !IsWindowVisible(h) || GetAncestor(h, 3) != h)
                return true;
            var title = new StringBuilder(512);
            GetWindowText(h, title, title.Capacity);
            var label = title.ToString();
            bool matches = byTitle ? label == exact : target == "autocad"
                               ? label.StartsWith("Autodesk AutoCAD", StringComparison.OrdinalIgnoreCase)
                               : label.StartsWith("SOLIDWORKS 20", StringComparison.OrdinalIgnoreCase);
            if (matches)
                candidates.Add(h);
            return true;
        }, IntPtr.Zero);
        if (candidates.Count != 1)
            throw new ArgumentException(candidates.Count == 0 ? "未识别到已打开的目标主窗口。"
                                                              : "存在多个目标窗口，请先手动选中一个。");
        return candidates[0];
    }

    async Task FocusApplication(string target, double seconds, string exact,long processId)
    {
        if (quietTest || editing || paused)
            throw new InvalidOperationException("请结束面板输入并继续后再切换窗口。");
        var destination = LocateWindow(target, exact,processId);
        visible = false;
        InvalidateVisual();
        focusedApp = "";
        waitingFor = destination;
        phase = "switching";
        action = "focus";
        bool restoreCompact = compact;
        try
        {
            if (IsIconic(destination))
                ShowWindowAsync(destination, 9);
            if (GetForegroundWindow() != destination)
                SetForegroundWindow(destination);
            string label = target == "window" ? (exact.Length <= 16 ? exact : "指定窗口") : target == "autocad" ? "AutoCAD" : "SOLIDWORKS";
            var start = Stopwatch.StartNew();
            var button = Part<System.Windows.Controls.Button>("SelectApp");
            do
            {
                CheckStop();
                if (start.ElapsedMilliseconds > 260 && !button.IsVisible && seconds > 0)
                {
                    if (compact)
                        ResizeDock(false);
                    button.Content = "点击切换到 " + label + "    →";
                    lower.Visibility = Visibility.Hidden;
                    button.Visibility = Visibility.Visible;
                }
                if (GetForegroundWindow() == destination && !IsIconic(destination))
                {
                    await Task.Delay(110);
                    if (GetForegroundWindow() == destination)
                        break;
                }
                await Task.Delay(35);
            } while (start.ElapsedMilliseconds < Math.Max(400, seconds * 1000));
            CheckStop();
            if (GetForegroundWindow() != destination || IsIconic(destination))
            {
                // Windows may block non-user-initiated focus changes. Never simulate Alt,
                // click the taskbar, or redirect the next action into the chat client.
                Flash("请切换到 " + label + "，再重新定位");
                throw new ArgumentException("Windows 没有切换前台，请先手动选中 " + label +
                                            "。未发送键鼠输入。");
            }
            if (target == "window" && LocateWindow(target, exact,processId) != destination)
                throw new ArgumentException("目标窗口已变化，请重新核对。");
            observed = front = new Surface(destination);
            returnWindow = destination;
            focusedApp = target;
            FitCadDock(destination);
        }
        finally
        {
            waitingFor = IntPtr.Zero;
            if (bar != null)
            {
                Part<System.Windows.Controls.Button>("SelectApp").Visibility = Visibility.Collapsed;
                lower.Visibility = Visibility.Visible;
                ResizeDock(restoreCompact);
            }
        }
    }
}
