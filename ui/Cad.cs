using System;
using System.Windows;
using System.Threading.Tasks;
using System.Windows.Threading;

partial class Guide
{
    // Use AutoCAD's own cursor and dynamic input. No synthetic circles or radius fields.
    string restoreReport = "";

    [System.Runtime.InteropServices.DllImport(U, CharSet = System.Runtime.InteropServices.CharSet.Unicode)]
    static extern IntPtr FindWindowEx(IntPtr parent, IntPtr after, string className, string title);

    void FitCadDock(IntPtr target)
    {
        if (quietTest || !shared || bar == null || target == IntPtr.Zero)
            return;
        var title = new System.Text.StringBuilder(96);
        GetWindowText(target, title, title.Capacity);
        if (!title.ToString().StartsWith("Autodesk AutoCAD", StringComparison.OrdinalIgnoreCase))
            return;
        var mdi = FindWindowEx(target, IntPtr.Zero, "MDIClient", null);
        Bounds rect;
        if (mdi != IntPtr.Zero && GetWindowRect(mdi, out rect))
            ReserveCadCommandLine(rect.bottom);
    }

    void ReserveCadCommandLine(int bottom)
    {
        if (bottom <= 0 || bottom > sh || positionedByUser || displaced)
            return;
        double target = bottom / scale - 48 - bar.Height;
        if (target < tall * .58 && !compact)
        {
            ResizeDock(true);
            target = bottom / scale - 48 - bar.Height;
        }
        if (target >= 0 && target < bar.Top)
            bar.Top = target;
    }

    async Task RestoreAfterLesson(Request r)
    {
        var destination = new Point(r.x, r.y);
        var last = new Point(r.x2, r.y2);
        if ((Pos() - last).Length > 3)
        {
            restoreReport = "operator";
            return;
        }
        // The session can have started directly over its dock. Inspect the underlying window
        // before returning the pointer. Never warp into a different app, popup or desktop.
        bool covered = DockRect().Contains(ToDip(destination));
        try
        {
            if (covered)
            {
                bar.Opacity = 0;
                await Dispatcher.Yield(DispatcherPriority.ApplicationIdle);
                await Task.Delay(48);
                DwmFlush();
            }
            await RespectPause();
            Check();
            if ((Pos() - last).Length > 3)
            {
                restoreReport = "operator";
                return;
            }
            if (Target(destination) != front.window)
            {
                restoreReport = "outside-target";
                return;
            }
            VerifyHandsFree();
            MoveSystem(destination);
            restoreReport = "returned";
        }
        finally
        {
            if (covered && locked && !stopped)
                bar.Opacity = 1;
        }
    }

    async Task CadGlide(Request r)
    {
        if (!shared || r.owner == 0 || front.window != new IntPtr(r.owner))
            throw new InvalidOperationException("需要前台 CAD 和系统鼠标模式。");
        native = physical = true;
        virtualOnly = false;
        hiddenBySwitch = false;
        var dest = new Point(r.x, r.y);
        Validate(dest);
        bool center = r.op == "cad_center", preview = r.op == "cad_preview", finish = r.op == "cad_finish";
        bool restore = r.op == "cad_restore", place = r.op == "cad_position";
        right = false;
        visible = !restore;
        card = null;
        area = Rect.Empty;
        try
        {
            if (restore)
            {
                await RestoreAfterLesson(r);
                return;
            }
            ReserveCadCommandLine(r.floor);
            var zone = new Rect(ToDip(dest), new Size(1, 1));
            zone.Inflate(134, 76);
            Avoid(zone);
            await Task.Delay(22);
            Guard(dest, front.window);
            int serial = resumeSerial;
            await Travel(ToDip(dest), true, preview ? 1110 : 0, preview);
            if (place)
                return;
            var title = First(r.title, center    ? "指定圆心"
                                       : preview ? "指定半径"
                                       : finish  ? "核对图形"
                                                 : "启动圆命令");
            string icon = center ? "target" : preview ? "measure" : finish ? "done" : "keys";
            var caption = new Card(tip, title, r.text, r.keys, icon, currentStep, totalSteps);
            if (finish && r.x2 > 0)
            {
                double radius = (r.x2 + 5) / scale;
                caption.reserve = new Rect(tip.X - radius, tip.Y - radius, 2 * radius, 2 * radius);
            }
            await Explain(caption, r.seconds, !finish);
            if (finish)
                return;
            await EnsurePoint(dest, serial);
            if (center)
            {
                phase = "press";
                Press();
                await Task.Delay(66);
                Release();
                Check();
                await Wave(190);
            }
        }
        finally
        {
            Release();
            ring = -1;
            visible = false;
            card = null;
            InvalidateVisual();
        }
    }
}
