using System;
using System.Linq;
using System.Text;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Automation;

partial class Guide
{
    // One deliberate click authorizes at most one subsequent type. A new screenshot
    // may update observed, but never creates or replaces this field identity.
    sealed class InputTicket
    {
        internal readonly Point point;
        internal readonly Surface surface;
        internal readonly long time;
        internal InputTicket(Point p, Surface target, long ms)
        {
            point = p;
            surface = target;
            time = ms;
        }
    }
    InputTicket inputTicket;

    sealed class FieldProof
    {
        internal Point point;
        internal int[] id;
        internal int pid;
        internal Rect bounds;
        internal bool Accepts(FieldProof prior, Point target, bool editable, bool password, bool enabled,
                              bool offscreen, bool needsFocus, bool hasFocus, bool readOnly,
                              string value, string expected)
        {
            return editable && enabled && !password && !offscreen && !readOnly &&
                (!needsFocus || hasFocus) && bounds.Contains(target) &&
                id != null && id.Length > 0 && (prior == null ||
                (pid == prior.pid && id.SequenceEqual(prior.id) && bounds.Equals(prior.bounds))) &&
                String.Equals(value, expected, StringComparison.Ordinal);
        }
    }

    static bool BrowserSurface(IntPtr window)
    {
        var cls = new StringBuilder(160);
        GetClassName(window, cls, cls.Capacity);
        return cls.ToString().StartsWith("Chrome_", StringComparison.OrdinalIgnoreCase)
               || cls.ToString().StartsWith("Mozilla", StringComparison.OrdinalIgnoreCase);
    }

    async Task<FieldProof> CheckTicket(InputTicket ticket)
    {
        if (ticket == null || !ticket.surface.Matches(GetForegroundWindow(), true) ||
            sessionClock.ElapsedMilliseconds - ticket.time > 45000)
            throw new InvalidOperationException("输入前请先点目标文本框。仅看到光标或截屏不能确认输入位置。");
        Guard(ticket.point, front.window);
        // Legacy native controls (including Tk) may not offer UI Automation.
        // Web surfaces can share one HWND across unrelated editors.
        if (!BrowserSurface(front.window) && !BrowserSurface(front.focus))
            return null;
        return await InspectField(ticket.point, null, "", true);
    }

    // Only compare the expected text locally. Never log or return control values.
    // This is deliberately a read-only UIA probe. Input still goes through the
    // visible mouse and standard keyboard path.
    static FieldProof Probe(Point p, FieldProof prior, string expected, bool focused)
    {
        var el = focused ? AutomationElement.FocusedElement : AutomationElement.FromPoint(p);
        for (int i = 0; !focused && i < 3 && el != null && el.Current.ControlType != ControlType.Edit; i++)
            el = TreeWalker.ControlViewWalker.GetParent(el);
        // Never read a password or an unrelated focused editor outside the requested point.
        if (el == null || el.Current.IsPassword || !el.Current.BoundingRectangle.Contains(p) ||
            el.Current.ControlType != ControlType.Edit)
            return null;
        var now = new FieldProof { point = p, id = el.GetRuntimeId(), pid = el.Current.ProcessId,
                                   bounds = el.Current.BoundingRectangle };
        object provider;
        if (!el.TryGetCurrentPattern(ValuePattern.Pattern, out provider))
            return null;
        var value = ((ValuePattern)provider).Current;
        return now.Accepts(prior, p, true, false, el.Current.IsEnabled, el.Current.IsOffscreen,
                           focused, el.Current.HasKeyboardFocus, value.IsReadOnly, value.Value, expected)
            ? now : null;
    }

    async Task<FieldProof> InspectField(Point p, FieldProof prior, string expected, bool focused)
    {
        // Run UIA on an MTA worker. A stuck provider must not block F8/F9.
        for (int attempt = 0; attempt < 4; attempt++)
        {
            await RespectPause();
            Guard(p, front.window);
            int serial = resumeSerial;
            var probe = Task.Run(() =>
            {
                try { return Probe(p, prior, expected, focused); }
                catch (Exception) { return null; }
            });
            if (await Task.WhenAny(probe, Task.Delay(850)) != probe)
                throw new InvalidOperationException("输入框响应超时，已中止。请核对已输入内容。");
            CheckStop();
            if (paused || serial != resumeSerial)
                continue;
            Guard(p, front.window);
            if (focused)
                CheckFocus();
            if (probe.Result != null)
                return probe.Result;
            if (attempt != 3)
                await Task.Delay(40);
        }
        throw new InvalidOperationException(expected.Length == 0
            ? "无法确认空白、可编辑且非密码的目标框，未输入文字。请重新检查。"
            : "焦点、位置或文本已变化，已停止后续输入。请检查已有内容。");
    }

    async Task VerifyField(FieldProof proof, string expected)
    {
        await InspectField(proof.point, proof, expected, true);
    }
}
