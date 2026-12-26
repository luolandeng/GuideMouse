using System;
using System.Collections.Generic;
using System.Text;
using System.Threading.Tasks;
using System.Windows.Automation;

partial class Guide
{
    static string WindowCaption(IntPtr window)
    {
        var label = new StringBuilder(1025);
        GetWindowText(window, label, label.Capacity);
        return label.ToString();
    }

    // Only return rectangles for explicitly requested labels. Never invoke controls.
    async Task LocateControls(Request r)
    {
        var window = GetForegroundWindow();
        if (quietTest || paused || editing || window == H(bar) || !observed.Matches(window, false))
            throw new ArgumentException("请先确认目标窗口并截图。");
        var caption = WindowCaption(window);
        var names = new HashSet<string>(r.labels, StringComparer.OrdinalIgnoreCase);
        var scan = Task.Run(() => {
            var hits = new Dictionary<string, List<Hit>>(StringComparer.OrdinalIgnoreCase);
            var root = AutomationElement.FromHandle(window);
            var cache = new CacheRequest();
            cache.Add(AutomationElement.NameProperty);
            cache.Add(AutomationElement.IsEnabledProperty);
            cache.Add(AutomationElement.IsPasswordProperty);
            cache.Add(AutomationElement.BoundingRectangleProperty);
            AutomationElementCollection items;
            // Filter in the provider before copying rectangles from a large ribbon.
            // Still check the result below: providers can ignore query conditions.
            var filters = new List<Condition>();
            foreach (var label in names)
                filters.Add(new PropertyCondition(AutomationElement.NameProperty, label,
                    PropertyConditionFlags.IgnoreCase));
            Condition byName = filters.Count == 1 ? filters[0] : new OrCondition(filters.ToArray());
            var visible = new PropertyCondition(AutomationElement.IsOffscreenProperty, false);
            cache.AutomationElementMode = AutomationElementMode.None;
            using (cache.Activate())
                items = root.FindAll(TreeScope.Descendants, new AndCondition(byName, visible));
            foreach (AutomationElement el in items)
            {
                try
                {
                    string name = (el.Cached.Name ?? "").Trim();
                    if (!names.Contains(name) || el.Cached.IsPassword || !el.Cached.IsEnabled) continue;
                    var rect = el.Cached.BoundingRectangle;
                    if (rect.IsEmpty || rect.Width < 6 || rect.Height < 6 ||
                        rect.Left < 0 || rect.Top < 0 || rect.Right > sw || rect.Bottom > sh) continue;
                    if (!hits.ContainsKey(name)) hits[name] = new List<Hit>();
                    if (hits[name].Count < 8)
                        hits[name].Add(new Hit((int)rect.Left, (int)rect.Top, (int)rect.Right, (int)rect.Bottom));
                }
                catch (ElementNotAvailableException) {}
            }
            return hits;
        });
        if (await Task.WhenAny(scan, Task.Delay(4500)) != scan)
            throw new ArgumentException("读取控件超时，请核对局部截图。");
        CheckStop();
        if (!observed.Matches(GetForegroundWindow(),false) || WindowCaption(window) != caption)
            throw new ArgumentException("窗口发生变化，请重新截图。");
        ribbonHits = await scan;
        ribbonRequest = r.id;
    }
}
