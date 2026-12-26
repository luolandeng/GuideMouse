// Read-only, local labels. No input is sent from this file. Return geometry only for
// the requested phrase, never the whole OCR document or an arbitrary list of controls.
using System;
using System.Collections.Generic;
using System.Drawing;
using System.Drawing.Imaging;
using System.Linq;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading.Tasks;
using Accessibility;
using Windows.Globalization;
using Windows.Graphics.Imaging;
using Windows.Media.Ocr;
using Windows.Storage.Streams;

partial class Guide
{
    sealed class Hit
    {
        public int x, y, left, top, right, bottom;
        public Hit(int l, int t, int r, int b)
        {
            left = l;
            top = t;
            right = r;
            bottom = b;
            x = (l + r) / 2;
            y = (t + b) / 2;
        }
    }
    long labelRequest = -1;
    List<Hit> locations;
    string readLanguage;

    [DllImport("oleacc.dll")]
    static extern int AccessibleObjectFromWindow(IntPtr hwnd, uint objId, ref Guid iid,
                                                 [MarshalAs(UnmanagedType.Interface)] out IAccessible acc);
    [DllImport("oleacc.dll")]
    static extern int AccessibleChildren(IAccessible parent, int start, int count,
                                         [Out, MarshalAs(UnmanagedType.LPArray,
                                                         SizeParamIndex = 2)] object[] children,
                                         out int got);
    [DllImport(U, CharSet = CharSet.Unicode)]
    static extern int GetClassName(IntPtr window, StringBuilder text, int length);

    static List<Hit> FrontPlane(IntPtr tree)
    {
        Guid iid = typeof(IAccessible).GUID;
        IAccessible parent;
        if (AccessibleObjectFromWindow(tree, 0xfffffffc, ref iid, out parent) != 0 || parent == null)
            throw new ArgumentException("无法读取特征树。");
        var result = new List<Hit>();
        int count = parent.accChildCount, got;
        if (count < 1 || count > 128)
            return result;
        var children = new object[count];
        if (AccessibleChildren(parent, 0, count, children, out got) < 0)
            return result;
        for (int i = 0; i < got; i++)
        {
            IAccessible item = children[i] as IAccessible;
            object key = item == null ? children[i] : 0;
            if (item == null)
                item = parent;
            var title = item.get_accName(key);
            if ((title != "前视基准面" && title != "Front Plane") ||
                Convert.ToInt32(item.get_accRole(key)) != 36)
                continue;
            int x, y, w, h;
            item.accLocation(out x, out y, out w, out h, key);
            if (w <= 0 || h <= 0)
                continue;
            result.Add(new Hit(x, y, x + w, y + h));
        }
        return result;
    }

    static string Simple(string label)
    {
        if (string.IsNullOrEmpty(label))
            return "";
        return new string(label.Normalize(NormalizationForm.FormKC).Where(c => !char.IsWhiteSpace(c)).ToArray())
            .ToUpperInvariant();
    }
    static OcrEngine CreateReader(string name)
    {
        if (name == "zh")
            return OcrEngine.TryCreateFromLanguage(new Language("zh-Hans"));
        if (name == "en")
            return OcrEngine.TryCreateFromLanguage(new Language("en-US"));
        return OcrEngine.TryCreateFromUserProfileLanguages();
    }
    static async Task<List<Hit>> ReadLabels(Bitmap source, Rectangle clip, string phrase, OcrEngine engine, int timeoutMs = 5000, bool nativeScale = false, Action<string> singleCaption = null, bool wholeLabel=false, Action<int,int,string> isolatedLine=null)
    {
        int size = Math.Max(source.Width, source.Height);
        if (size > OcrEngine.MaxImageDimension)
            throw new ArgumentException("请缩小文字定位区域。");
        int factor =
            !nativeScale && size <= Math.Min(1750, OcrEngine.MaxImageDimension / 2) && source.Width * source.Height < 950000
                ? 2
                : 1;
        byte[] pixels;
        int w = source.Width * factor, h = source.Height * factor;
        using (var image = new Bitmap(w, h, PixelFormat.Format32bppArgb))
        {
            using (var g = Graphics.FromImage(image)) g.DrawImage(source, 0, 0, w, h);
            var data = image.LockBits(new Rectangle(0, 0, w, h), ImageLockMode.ReadOnly, image.PixelFormat);
            try
            {
                pixels = new byte[data.Stride * h];
                Marshal.Copy(data.Scan0, pixels, 0, pixels.Length);
            }
            finally
            {
                image.UnlockBits(data);
            }
        }
        var hits = new List<Hit>();
        var needle = Simple(phrase);
        using (var writer = new DataWriter())
        {
            writer.WriteBytes(pixels);
            using (var bitmap = SoftwareBitmap.CreateCopyFromBuffer(
                       writer.DetachBuffer(), BitmapPixelFormat.Bgra8, w, h, BitmapAlphaMode.Ignore))
            {
                var job = engine.RecognizeAsync(bitmap);
                var timer = System.Diagnostics.Stopwatch.StartNew();
                while (job.Status == Windows.Foundation.AsyncStatus.Started)
                {
                    if (timer.ElapsedMilliseconds > timeoutMs)
                    {
                        job.Cancel();
                        throw new ArgumentException("本机文字定位超时。");
                    }
                    await Task.Delay(10);
                }
                var document = job.GetResults();
                if(isolatedLine!=null)
                {
                    // The only caller passes an in-memory stack of isolated
                    // toolbar captions. Text between buttons is never included.
                    foreach(var line in document.Lines)
                    {
                        if(line.Words.Count==0)continue;
                        var top=line.Words.Min(x=>x.BoundingRect.Top);
                        var bottom=line.Words.Max(x=>x.BoundingRect.Bottom);
                        isolatedLine((int)(top/factor),(int)Math.Ceiling(bottom/factor),line.Text);
                    }
                    return hits;
                }
                if (singleCaption != null)
                {
                    if (document.Lines.Count == 1) singleCaption(document.Lines[0].Text);
                    return hits;
                }
                foreach (var row in document.Lines)
                {
                    var words = row.Words;
                    for (int i = 0; i < words.Count; i++)
                    {
                        var first = words[i].BoundingRect;
                        if(wholeLabel && i>0 && first.Left-words[i-1].BoundingRect.Right<first.Height*.62) continue;
                        double l = first.Left, t = first.Top, r = first.Right, b = first.Bottom;
                        string part = "";
                        for (int j = i; j < words.Count; j++)
                        {
                            var box = words[j].BoundingRect;
                            if (j > i && box.Left - r > 1.25 * box.Height)
                                break;
                            l = Math.Min(l, box.Left);
                            t = Math.Min(t, box.Top);
                            r = Math.Max(r, box.Right);
                            b = Math.Max(b, box.Bottom);
                            part += Simple(words[j].Text);
                            if (part.Length >= needle.Length)
                            {
                                if (part == needle && (!wholeLabel || j+1==words.Count ||
                                    words[j+1].BoundingRect.Left-box.Right>=box.Height*.62))
                                {
                                    hits.Add(new Hit(clip.X + (int)(l / factor), clip.Y + (int)(t / factor),
                                                     clip.X + (int)Math.Ceiling(r / factor),
                                                     clip.Y + (int)Math.Ceiling(b / factor)));
                                    if (hits.Count >= 32)
                                        return hits;
                                }
                                break;
                            }
                            if (!needle.StartsWith(part, StringComparison.Ordinal))
                                break;
                        }
                    }
                }
            }
        }
        return hits;
    }

    // A SOLIDWORKS sketch command icon is owner-drawn. Find a hollow circumference
    // in the top row and require a unique candidate, before checking its native tooltip.
    static List<Hit> CircleIcons(Bitmap image, Rectangle clip, double dpi)
    {
        int w = image.Width, h = image.Height;
        var dark = new bool[w, h];
        for (int x = 0; x < w; x++)
            for (int y = 0; y < h; y++)
            {
                Color color = image.GetPixel(x, y);
                dark[x, y] = color.R + color.G + color.B < 557 && color.R < color.B + 18;
            }
        var result = new List<Hit>();
        int start = (int)Math.Round(10 * dpi), end = (int)Math.Round(18 * dpi);
        int min = (int)Math.Round(7 * dpi), max = (int)Math.Round(9.5 * dpi);
        for (int rad = min; rad <= max; rad++)
        {
            int[,] checks = new int[36, 4];
            for (int i = 0; i < 36; i++)
                for (int j = 0; j < 2; j++)
                {
                    double angle = i * Math.PI / 18;
                    checks[i, 2 * j] = (int)Math.Round((rad + j) * Math.Cos(angle));
                    checks[i, 2 * j + 1] = (int)Math.Round((rad + j) * Math.Sin(angle));
                }
            for (int y = Math.Max(start, rad + 2); y <= Math.Min(end, h - rad - 2); y++)
                for (int x = rad + 2; x < w - rad - 2; x++)
                {
                    if (dark[x, y] || dark[x, y - rad / 2] || dark[x, y + rad / 2])
                        continue;
                    int missed = 0;
                    for (int i = 0; i < 36; i++)
                    {
                        if (dark[x + checks[i, 0], y + checks[i, 1]] ||
                            dark[x + checks[i, 2], y + checks[i, 3]])
                            continue;
                        if (++missed > 6)
                            break;
                    }
                    if (missed > 6)
                        continue;
                    // The neighboring Convert Entities cube is also nearly circular
                    // around its edges. Reject interiors with a grid or a center seam.
                    int half = rad / 2, inked = 0;
                    for (int cx = x - half; cx <= x + half; cx++)
                        for (int cy = y - half; cy <= y + half; cy++)
                            if (dark[cx, cy])
                                inked++;
                    if (inked > (2 * half + 1) * (2 * half + 1) * .12)
                        continue;
                    int px = x + clip.X, py = y + clip.Y;
                    if (!result.Any(v => Math.Abs(v.x - px) < min && Math.Abs(v.y - py) < min))
                        result.Add(new Hit(px - rad, py - rad, px + rad, py + rad));
                }
        }
        return result;
    }

    async Task LocateLabel(Request r)
    {
        if (quietTest || editing || paused)
            throw new ArgumentException("暂停时请先返回演示。");
        var snapshot = new Surface(GetForegroundWindow());
        if (!observed.Matches(snapshot.window, false))
            throw new ArgumentException("窗口已变化，请先重新截图。");
        var handle = new IntPtr(r.owner);
        if (r.op != "find_text")
        {
            if (!shared || handle == IntPtr.Zero || GetAncestor(handle, 2) != snapshot.window ||
                snapshot.window != LocateWindow("solidworks") || !IsWindowVisible(handle))
                throw new ArgumentException("需要前台 SOLIDWORKS。");
        }
        labelRequest = r.id;
        locations = null;
        readLanguage = "";
        List<Hit> found;
        if (r.op == "sw_plane")
        {
            var name = new StringBuilder(96);
            GetClassName(handle, name, name.Capacity);
            if (name.ToString() != "SysTreeView32")
                throw new ArgumentException("无法识别特征树。");
            found = await Task.Run(() => FrontPlane(handle));
        }
        else
        {
            int x2 = r.x2 > 0 ? r.x2 : sw, y2 = r.y2 > 0 ? r.y2 : sh;
            if (r.x < 0 || r.y < 0 || r.x >= x2 || r.y >= y2 || x2 > sw || y2 > sh)
                throw new ArgumentException("文字定位区域超出主屏。");
            var box = Rectangle.FromLTRB(r.x, r.y, x2, y2);
            using (var bitmap = await Grab(box, snapshot))
            {
                if (r.op == "sw_ring")
                {
                    var label = new StringBuilder(96);
                    GetWindowText(handle, label, label.Capacity);
                    if (label.ToString() != "swCmdMgr" || box.Width > 1500 || box.Height > 400)
                        throw new ArgumentException("无法识别草图工具栏。");
                    found = await Task.Run(() => CircleIcons(bitmap, box, scale));
                }
                else
                {
                    if (string.IsNullOrWhiteSpace(r.text))
                        throw new ArgumentException("请输入要查找的文字。");
                    try
                    {
                        var reader = CreateReader(r.value);
                        if (reader == null)
                            throw new ArgumentException("本机未安装对应语言的 Windows OCR。");
                        readLanguage = reader.RecognizerLanguage.LanguageTag;
                        found = await Task.Run(() => ReadLabels(bitmap, box, r.text, reader));
                    }
                    catch (COMException)
                    {
                        throw new ArgumentException("本机文字识别不可用，请直接查看截图。");
                    }
                }
            }
        }
        CheckStop();
        if (!snapshot.Matches(GetForegroundWindow(), false))
            throw new ArgumentException("窗口已变化，位置结果已丢弃。");
        locations = found;
    }
}
