using System;
using System.Collections.Generic;
using System.Threading.Tasks;
using System.Windows.Automation;

partial class Guide
{
    // Discover visible tools, never invoke UI Automation actions. Actual presses use Travel / Press.
    long ribbonRequest = -1;
    Dictionary<string, List<Hit>> ribbonHits;
    async Task ReadRibbon(Request r)
    {
        var owner = new IntPtr(r.owner);
        if (quietTest || !shared || owner != GetForegroundWindow() || owner != LocateWindow("autocad"))
            throw new ArgumentException("请先切换到唯一一个 AutoCAD 主窗口。");
        Bounds box;
        if (!GetWindowRect(FindWindowEx(owner, IntPtr.Zero, "MDIClient", null), out box))
            throw new ArgumentException("找不到绘图区。");
        var scan = Task.Run(() => {
            var names = new HashSet<string> { "直线", "圆", "矩形", "线性", "线性标注", "标注", "多行文字",
                                               "单行文字", "文字", "直径", "图层", "图层特性", "偏移", "镜像", "默认", "绘图",
                                               "Line", "Circle", "Rectangle", "Linear", "Home" };
            var found = new Dictionary<string, List<Hit>>();
            var root = AutomationElement.FromHandle(owner);
            var cache = new CacheRequest();
            cache.Add(AutomationElement.NameProperty);
            cache.Add(AutomationElement.BoundingRectangleProperty);
            AutomationElementCollection items;
            using (cache.Activate())
                items = root.FindAll(TreeScope.Descendants,
                    new PropertyCondition(AutomationElement.IsOffscreenProperty, false));
            foreach (AutomationElement item in items)
            {
                try
                {
                    var name = (item.Cached.Name ?? "").Trim();
                    if (!names.Contains(name)) continue;
                    var rect = item.Cached.BoundingRectangle;
                    if (rect.IsEmpty || rect.Width < 8 || rect.Height < 8 || rect.Bottom > box.y ||
                        rect.Left < 0 || rect.Right > sw || rect.Top < 0) continue;
                    if (!found.ContainsKey(name)) found.Add(name, new List<Hit>());
                    found[name].Add(new Hit((int)rect.Left, (int)rect.Top, (int)rect.Right, (int)rect.Bottom));
                }
                catch (ElementNotAvailableException) { }
            }
            return found;
        });
        if (await Task.WhenAny(scan, Task.Delay(4500)) != scan || GetForegroundWindow() != owner)
            throw new ArgumentException("未能稳定读取功能区。");
        CheckStop();
        ribbonHits = await scan;
        ribbonRequest = r.id;
    }
}
