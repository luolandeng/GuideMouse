using System;
using System.Linq;
using System.Text;
using System.Windows;
using System.Threading.Tasks;

partial class Guide
{
    Rect Protected(Request r)
    {
        if (r.protect == null) return Rect.Empty;
        var box = CaptureArea(r.protect);
        if (r.protect.x2 == 0) throw new ArgumentException("请指定要保留的区域。");
        var rect = new Rect(ToDip(new Point(box.Left, box.Top)), ToDip(new Point(box.Right, box.Bottom)));
        rect.Inflate(9, 9);
        return rect;
    }
    static bool AutoCad(IntPtr owner)
    {
        var name = new StringBuilder(96);
        GetWindowText(owner, name, name.Capacity);
        return name.ToString().StartsWith("Autodesk AutoCAD", StringComparison.OrdinalIgnoreCase);
    }
    void ProtectLesson(Card c, Request r)
    {
        c.reserve = Protected(r);
        bool ribbon = r.ribbon == true || r.cue == "tool";
        if (!ribbon && physical && AutoCad(front.window))
        {
            Bounds box;
            if (GetWindowRect(FindWindowEx(front.window, IntPtr.Zero, "MDIClient", null), out box))
                ribbon = Physical(c.at).Y < box.y;
        }
        // WPF help opens below the ribbon, sometimes to the left of its button.
        if (ribbon) c.reserve.Union(new Rect(Math.Max(0, c.at.X - 260), c.at.Y + 6, 655, 355));
        c.cue = r.cue ?? (ribbon ? "tool" : "");
    }
    static double ReadingTime(Card value)
    {
        double ms = 265 + value.body.Sum(ch => char.IsPunctuation(ch) ? 100 : ch < 128 ? 41 : 82);
        if (value.cue == "trace") return Math.Max(660, ms * .82);
        if (value.cue == "tool") return Math.Max(810, ms * .94);
        if (value.cue == "snap") return Math.Max(1420, ms + 265);
        if (value.cue == "read") return Math.Max(1650, ms + 280);
        return Math.Max(900, ms);
    }

    // Local pixels only. Reject a green line or blue halo at the expected point.
    static bool HasMarker(System.Drawing.Bitmap patch)
    {
        int cx = patch.Width / 2, cy = patch.Height / 2, flags = 0, count = 0;
        for (int y = 0; y < patch.Height; y++)
            for (int x = 0; x < patch.Width; x++)
            {
                var p = patch.GetPixel(x, y);
                if (p.G < 105 || p.G - p.R < 42 || p.G - p.B < 29) continue;
                count++;
                if (x < cx - 2) flags |= 1;
                if (x > cx + 2) flags |= 2;
                if (y < cy - 2) flags |= 4;
                if (y > cy + 2) flags |= 8;
            }
        return flags == 15 && count >= 12;
    }
    bool MarkerAt(Point p)
    {
        int radius = (int)Math.Ceiling(10 * scale), size = radius * 2 + 1;
        if (quietTest || p.X < radius || p.Y < radius || p.X + radius >= sw || p.Y + radius >= sh)
            return false;
        using (var patch = new System.Drawing.Bitmap(size, size))
        {
            using (var g = System.Drawing.Graphics.FromImage(patch))
                g.CopyFromScreen((int)p.X - radius, (int)p.Y - radius, 0, 0, patch.Size);
            return HasMarker(patch);
        }
    }
    async Task ConfirmMarker(Point p)
    {
        for (int i = 0; i < 15; ++i)
        {
            await RespectPause();
            Check();
            if (MarkerAt(p)) return;
            await Task.Delay(58);
        }
        throw new ActionBlocked("snap", "指定位置没有出现绿色捕捉标记，已取消点击。");
    }
}
