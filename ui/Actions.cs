using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.Linq;
using System.Threading.Tasks;
using System.Windows;

partial class Guide
{
    static readonly HashSet<string> sequences =
        new HashSet<string> { "move", "explain", "click", "drag", "highlight", "hover", "scroll", "fill" };
    static readonly Dictionary<string, ushort> keyNames =
        new Dictionary<string, ushort> { { "CTRL", 17 },   { "SHIFT", 16 }, { "ALT", 18 },   { "ENTER", 13 },
                                         { "TAB", 9 },     { "SPACE", 32 }, { "ESC", 27 },   { "BACKSPACE", 8 },
                                         { "DELETE", 46 }, { "LEFT", 37 },  { "RIGHT", 39 }, { "UP", 38 },
                                         { "DOWN", 40 },   { "HOME", 36 },  { "END", 35 } };
    bool actualPress;
    int watchSerial;
    static double Glide(double t)
    {
        return t * t * t * (10 + t * (-15 + 6 * t));
    }
    static string First(string text, string fallback)
    {
        return string.IsNullOrWhiteSpace(text) ? fallback : text;
    }
    bool IsPoint(string op)
    {
        return op == "fill" || op == "click" || op == "drag" || op == "move" || op == "highlight" || op == "hover" ||
               op == "scroll" || op.StartsWith("cad_");
    }

    void ValidateStep(Request r, bool batch)
    {
        if (r == null || r.op == null || batch && !sequences.Contains(r.op))
            throw new ArgumentException("该动作不支持连续教学。");
        if (r.op == "wait" || r.op == "cad_restore")
            return;
        if (String.IsNullOrWhiteSpace(r.text))
            throw new ArgumentException("讲解内容不能为空。");
        if (r.protect != null) Protected(r);
        if (IsPoint(r.op))
            Validate(new Point(r.x, r.y));
        if (r.op == "drag" || r.op == "highlight")
        {
            Validate(new Point(r.x2, r.y2));
            if (r.op == "highlight" && (r.x2 <= r.x || r.y2 <= r.y))
                throw new ArgumentException("高亮区域需要左上和右下坐标。");
            if (r.op == "drag" && r.x2 == r.x && r.y2 == r.y)
                throw new ArgumentException("拖动的起点和终点应不同。");
        }
        if (r.op == "fill" && (String.IsNullOrWhiteSpace(r.value) || r.value.Length > 192 ||
            r.value.Any(Char.IsControl) || r.button != "left"))
            throw new ArgumentException("只支持在空白输入框中填写简短的单行文本。");
        if (r.op == "hotkey")
            Keys(r.keys);
        if (r.op == "scroll" && (r.ticks == 0 || r.ticks < -8 || r.ticks > 8))
            throw new ArgumentException("滚轮每次支持 1 到 8 格。");
    }
    async Task RespectPause()
    {
        while (paused && !stopped)
            await Task.Delay(25);
        await Stabilize();
        CheckStop();
    }
    // Keep literal waits and CAD-specific timing. In fast mode, compress ordinary
    // captions (including client-supplied durations), while keeping manual gates.
    async Task Animate(double ms, Action<double> frame = null, bool literal = false)
    {
        double elapsed = 0;
        var swatch = Stopwatch.StartNew();
        do
        {
            await Stabilize();
            if (paused)
                CheckStop();
            else
                Check();
            if (!paused && watchSerial == resumeSerial && physical && phase == "explaining" && !down &&
                action != "type" && action != "hotkey" && (Pos() - Physical(tip)).Length > 7)
            {
                SetPaused(true, "takeover");
                Flash("鼠标已交还给你。点继续后重新定位。");
            }
            if (!paused)
            {
                double factor = speed * (literal || !fast ? 1 : native || practicing ? 2.45 : 5.5);
                elapsed += Math.Min(65, swatch.Elapsed.TotalMilliseconds) * factor;
                if (frame != null)
                {
                    frame(Math.Min(1, elapsed / Math.Max(.1, ms)));
                    InvalidateVisual();
                }
            }
            swatch.Restart();
            if (elapsed < ms || paused)
                await Task.Delay(paused ? 28 : frame == null ? 19 : 12);
        } while (elapsed < ms || paused);
        await RespectPause();
        Check();
    }
    async Task Explain(Card value, double seconds, bool checkpoint)
    {
        phase = "explaining";
        reveal = 0;
        watchSerial = resumeSerial;
        AddCard(value);
        int serial = resumeSerial;
        double reading =
            seconds > 0 ? 1000 * seconds : ReadingTime(value);
        bool rapid = fast && !native && !practicing && !manual;
        if (rapid)
            reading = Math.Min(reading, 680);
        bool fixedReading = seconds > 0 && !rapid;
        double fade = Math.Min(145, reading * .5);
        if (lessMotion)
        {
            reveal = 1;
            InvalidateVisual();
            await Animate(fade, null, fixedReading);
        }
        else await Animate(fade, f => reveal = 1 - Math.Pow(1 - f, 3), fixedReading);
        if (checkpoint && manual && serial == resumeSerial)
        {
            confirming = true;
            SetPaused(true, "step");
            await RespectPause();
            Check();
        }
        else
        {
            await Animate(Math.Max(1, reading - fade), null, fixedReading);
        }
    }
    async Task Travel(Point dest, bool real, double duration = 0, bool straight = false)
    {
        phase = "moving";
        bool moved = false;
        do
        {
            Check();
            if (real)
            {
                VerifyHandsFree();
                tip = ToDip(Pos());
            }
            var start = tip;
            double distance = (dest - start).Length;
            if (distance < .5)
            {
                if (real)
                    MoveSystem(Physical(dest));
                tip = dest;
                InvalidateVisual();
                return;
            }
            var last = Physical(start);
            int serial = resumeSerial;
            double time = duration > 0 ? duration : Math.Min(655, 146 + Math.Sqrt(distance) * 14.6);
            if (distance < 80)
                time = Math.Min(time, 185 + distance * .8);
            double bend = straight || lessMotion ? 0 : Math.Min(17, Math.Max(0, distance - 160) * .037);
            bool jump = lessMotion && !real && !down;
            var v = dest - start;
            await Animate(
                time, f =>
                      {
                          if (real)
                          {
                              if (serial != resumeSerial)
                                  return;
                              if ((Pos() - last).Length > 6)
                              {
                                  SetPaused(true, "takeover");
                                  Flash("鼠标已交还给你。点继续后重新定位。");
                                  return;
                              }
                              VerifyHandsFree();
                          }
                          double t = jump ? 1 : Glide(f);
                          tip = start + v * t + new Vector(-v.Y, v.X) * (bend * 4 * t * (1 - t) / distance);
                          tip = new Point(Limit(tip.X, 0, (sw - 1) / scale), Limit(tip.Y, 0, (sh - 1) / scale));
                          if (real)
                          {
                              last = Physical(tip);
                              MoveSystem(last, f < 1);
                          }
                      });
            moved = real && serial != resumeSerial;
            if (moved)
            {
                duration = 0;
                straight = true;
            }
        } while (moved);
    }
    async Task EnsurePoint(Point p, int serial)
    {
        await RespectPause();
        Check();
        if (serial != resumeSerial)
        {
            card = null;
            await Travel(ToDip(p), true, 0, true);
            await Animate(80);
        }
        if ((Pos() - p).Length > 2.5)
            throw new ActionBlocked("pointer", "已手动移动指针，取消本次操作。");
        VerifyHandsFree();
        Guard(p, front.window);
    }
    void Press()
    {
        VerifyHandsFree();
        SendButton(right, true);
        actualPress = down = true;
        InvalidateVisual();
    }
    void Release()
    {
        try
        {
            if (actualPress)
            {
                try
                {
                    SendButton(right, false);
                }
                catch
                {
                    SendButton(right, false);
                }
            }
        }
        finally
        {
            down = actualPress = false;
            if (deferPause && !stopped)
            {
                deferPause = false;
                paused = true;
                RefreshPanel();
            }
        }
    }
    async Task Wave(double time)
    {
        phase = "result";
        try
        {
            await Animate(time, t => ring = 1 - Math.Pow(1 - t, 2));
        }
        finally
        {
            ring = -1;
            InvalidateVisual();
        }
    }
    async Task ClickOrDrag(Request r, Point p, Point q)
    {
        bool drag = r.op == "drag";
        int times = r.button == "double" ? 2 : 1;
        for (int i = 0; i < times; i++)
        {
            phase = "press";
            if (physical)
            {
                Guard(p, front.window);
                if (drag)
                    Guard(q, front.window);
                Press();
                if (actionTarget!=null && verifying!=null && verifying.clicking)
                    verifying.clicked=true;
            }
            else
            {
                down = true;
                InvalidateVisual();
            }
            try
            {
                if (physical)
                {
                    await Task.Delay(53);
                    CheckStop();
                }
                else
                    await Animate(74);
                if (drag)
                {
                    phase = "drag";
                    card = null;
                    dragging = true;
                    from = tip;
                    drawing = First(r.shape, "line");
                    Point last = p;
                    await Animate(Math.Min(1650, 355 + (q - p).Length * .99),
                                  f =>
                                  {
                                      if (physical && (Pos() - last).Length > 6)
                                          throw new OperationCanceledException("鼠标已被接管，已松开左键。");
                                      tip = from + (ToDip(q) - from) * Glide(f);
                                      if (physical)
                                      {
                                          last = Physical(tip);
                                          MoveSystem(last, f < 1);
                                      }
                                      else if (practicing)
                                          UpdatePracticeCircle();
                                  });
                    if (!physical && !practicing && r.shape != null && r.shape != "line")
                    {
                        if (marks.Count >= 36)
                            marks.RemoveAt(0);
                        marks.Add(new Mark(from, tip, r.shape));
                    }
                }
            }
            finally
            {
                Release();
                dragging = false;
                drawing = "";
            }
            if (i == 0 && times == 2)
            {
                await Wave(92);
                if (physical)
                {
                    if ((Pos() - p).Length > 3)
                        throw new OperationCanceledException("指针变化，已取消第二次点击。");
                    Guard(p, front.window);
                }
            }
        }
        afterClick = physical && !sequence;
        try
        {
            await Wave(185);
        }
        finally
        {
            afterClick = false;
        }
    }

    async Task Execute(Request r)
    {
        await RespectPause();
        var current = GetForegroundWindow();
        front = new Surface(current);
        returnWindow = practicing && lesson != null ? H(lesson) : current;
        action = r.op;
        hiddenBySwitch = false;
        popupTarget = default(Surface);
        if (!DesktopReady())
            throw new InvalidOperationException("桌面不可用。");
        if (r.op == "wait")
        {
            physical = false;
            phase = "waiting";
            await Animate(1000 * r.seconds, null, true);
            return;
        }
        if (r.op.StartsWith("cad_"))
        {
            await CadGlide(r);
            return;
        }
        bool fill = r.op == "fill";
        bool key = r.op == "type" || r.op == "hotkey";
        var ticket = inputTicket;
        inputTicket = null;
        bool drag = r.op == "drag", click = r.op == "click", hover = r.op == "hover";
        bool wheel = r.op == "scroll";
        bool sends = shared && (fill || key || drag || click || hover || wheel);
        if (sends && !observed.Matches(current, key))
            throw new ActionBlocked("focus", "前台窗口、位置或输入焦点发生了变化，请先核对。");
        if (sends && current == H(bar))
            throw new ActionBlocked("focus", "焦点仍在教学面板。");
        Point p = (key || r.op == "explain") ? Physical(tip) : new Point(r.x, r.y);
        Point q = new Point(r.x2, r.y2);
        Validate(p);
        if (key && shared)
            p = Pos();
        Validate(p);
        virtualOnly = !sends;
        visible = true;
        card = null;
        area = Rect.Empty;
        right = r.button == "right";
        physical = sends;
        var dest = ToDip(p);
        var zone = new Rect(dest, drag || r.op == "highlight" ? ToDip(q) : dest);
        zone.Inflate(29, 28);
        zone.Union(Protected(r));
        Avoid(zone);
        await Task.Delay(21);
        Check();
        int serial = resumeSerial;
        if (sends && !key)
        {
            // SolidWorks and several ribbon-based applications host their welcome cards
            // in an owned, non-activating popup. Bind to that exact popup for one click.
            var under = Target(p);
            bool movingTip = click && IsMovingCadTip(under, p);
            if (!movingTip)
            {
                if (click && !sequence && under != IntPtr.Zero && under != front.window &&
                    GetAncestor(under, 3) == front.window)
                    popupTarget = new Surface(under);
                Guard(p, front.window);
            }
            if (drag)
                Guard(q, front.window);
        }
        if (key || r.op == "explain")
            tip = dest;
        else
            await Travel(dest, sends);
        if (r.op == "highlight")
            area = new Rect(dest, ToDip(q));
        var title = fill                  ? "点击并输入"
                    : click                 ? (right                  ? "单击右键"
                                             : r.button == "double" ? "双击"
                                                                    : "单击左键")
                    : drag                ? "按住拖动"
                    : r.op == "hotkey"    ? "快捷键"
                    : r.op == "type"      ? "输入文字"
                    : r.op == "highlight" ? "重点区域"
                    : hover               ? "移动指针"
                    : wheel               ? (r.ticks > 0 ? "向上滚动" : "向下滚动")
                                          : "操作提示";
        string icon = fill                ? "keys"
                      : click                 ? "click"
                      : drag                ? "drag"
                      : key                 ? "keys"
                      : r.op == "highlight" ? "focus"
                                            : "pointer";
        if (wheel)
            icon = "wheel";
        var tag = fill && r.value.Length < 17 ? r.value
                  : wheel              ? ((r.ticks > 0 ? "↑  " : "↓  ") + Math.Abs(r.ticks))
                  : r.op == "hotkey" ? r.keys
                  : r.op == "type" && !shared && r.value.Length < 17 ? r.value
                                                                     : "";
        var caption = new Card(tip, First(r.title, title), r.text, tag, icon, currentStep, totalSteps);
        ProtectLesson(caption, r);
        if (physical && r.cue == null && (hover || click) && caption.cue != "tool" && AutoCad(current))
        {
            await Animate(85);
            if (MarkerAt(p)) caption.cue = "snap";
        }
        await Explain(caption, r.seconds, true);
        if (sends && hover)
            await EnsurePoint(p, serial);
        if (fill)
        {
            FieldProof proof = null;
            if (sends)
            {
                await EnsurePoint(p, serial);
                proof = await InspectField(p, null, "", false);
                await EnsurePoint(p, resumeSerial);
                if (paused || stopped) throw new OperationCanceledException("输入已中止。");
            }
            await ClickOrDrag(r, p, q);
            if (sends)
            {
                // A click is allowed to change focus inside this same window.
                Check();
                front = new Surface(GetForegroundWindow());
                await TypeText(r.value, proof);
            }
        }
        else if (wheel)
        {
            for (int i = 0; i < Math.Abs(r.ticks); i++)
            {
                if (sends)
                {
                    await EnsurePoint(p, serial);
                    serial = resumeSerial;
                    SendWheel(r.ticks);
                }
                await Wave(148);
            }
        }
        else if (key)
        {
            if (sends)
            {
                CheckFocus();
                if (r.op == "type")
                    await TypeText(r.value, await CheckTicket(ticket));
                else
                    Shortcut(r.keys);
            }
        }
        else if (click || drag)
        {
            if (sends)
            {
                await EnsurePoint(p, serial);
                if (drag)
                    Guard(q, front.window);
                if (actionTarget!=null)
                {
                    await ConfirmClickTarget();
                    await EnsurePoint(p,serial);
                }
            }
            if (r.target != null)
            {
                await VerifyClickTarget(r);
                Check();
                if (sends && (Pos() - p).Length > 3)
                    throw new ActionBlocked("pointer", "指针位置变化，未点击。");
            }
            await ClickOrDrag(r, p, q);
            if (sends && click && (r.button == null || r.button == "left") &&
                front.Matches(GetForegroundWindow(), false))
                inputTicket = new InputTicket(p, new Surface(front.window), sessionClock.ElapsedMilliseconds);
        }
        phase = "done";
    }

    void CheckFocus()
    {
        Check();
        VerifyHandsFree();
        if (front.focus == IntPtr.Zero || !front.Matches(GetForegroundWindow(), true))
            throw new ActionBlocked("focus", "输入焦点已经变化，已停止键盘操作。");
    }
    async Task TypeText(string value, FieldProof proof)
    {
        phase = "typing";
        var chars = StringInfo.GetTextElementEnumerator(value);
        int offset = 0;
        while (chars.MoveNext())
        {
            await Animate(48);
            if (proof != null)
            {
                await VerifyField(proof, value.Substring(0, offset));
                if ((Pos() - proof.point).Length > 7)
                    throw new OperationCanceledException("输入期间鼠标已移开，停止后续输入。");
            }
            CheckFocus();
            var units = new List<Input>();
            foreach (char ch in chars.GetTextElement())
            {
                units.Add(new Input { type = 1, scan = ch, flags = 4 });
                units.Add(new Input { type = 1, scan = ch, flags = 6 });
            }
            if (SendInput((uint)units.Count, units.ToArray(), 40) != units.Count)
                throw new InvalidOperationException("部分文字输入失败。");
            offset += chars.GetTextElement().Length;
        }
        if (proof != null)
            await VerifyField(proof, value);
    }
    static ushort[] Keys(string combination)
    {
        var keys = combination.ToUpperInvariant()
                       .Split('+')
                       .Select(k => k.Trim())
                       .Select(k =>
                               {
                                   ushort v;
                                   if (k.Length == 1 && "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789".Contains(k))
                                       return (ushort)k[0];
                                   if (keyNames.TryGetValue(k, out v))
                                       return v;
                                   throw new ArgumentException("此快捷键不受支持。");
                               })
                       .ToArray();
        if (keys.Distinct().Count() != keys.Length || keys.Take(keys.Length - 1).Any(k => k < 16 || k > 18) ||
            keys.Last() >= 16 && keys.Last() <= 18)
            throw new ArgumentException("快捷键格式不正确。");
        return keys;
    }
    void Shortcut(string combination)
    {
        var keys = Keys(combination);
        var data = new List<Input>();
        foreach (var vk in keys)
            data.Add(new Input { type = 1, vk = vk, flags = vk >= 35 && vk <= 46 ? 1u : 0u });
        foreach (var vk in keys.Reverse())
            data.Add(new Input { type = 1, vk = vk, flags = vk >= 35 && vk <= 46 ? 3u : 2u });
        int sent = (int)SendInput((uint)data.Count, data.ToArray(), 40);
        if (sent != data.Count)
        {
            int held = Math.Min(sent, data.Count - sent);
            if (held > 0)
                SendInput((uint)held, data.Skip(data.Count - held).ToArray(), 40);
            throw new InvalidOperationException("快捷键未完整发送，请核对输入结果。");
        }
    }
}
