using System;
using System.Diagnostics;
using Bitmap = System.Drawing.Bitmap;
using System.Drawing.Imaging;
using System.Runtime.InteropServices;
using System.Threading.Tasks;
using System.Windows;
using Windows.Media.Ocr;
using Point = System.Windows.Point;
using Rectangle = System.Drawing.Rectangle;

partial class Guide
{
    sealed class Observation
    {
        public string state, next;
        public int[] origin;
        public int frames, completed;
        public long wait_ms;
        public object checks;
    }
    Observation observation;

    static byte[] FramePixels(Bitmap image, byte[] reuse = null)
    {
        var bits = image.LockBits(new Rectangle(0,0,image.Width,image.Height),ImageLockMode.ReadOnly,
                                  PixelFormat.Format32bppRgb);
        try
        {
            byte[] data = reuse ?? new byte[bits.Stride * image.Height];
            Marshal.Copy(bits.Scan0, data, 0, data.Length);
            return data;
        }
        finally { image.UnlockBits(bits); }
    }

    // Ignore RGB noise and isolated pixels. Compare with a fixed reference
    // so a series of small shifts cannot be mistaken for a stationary page.
    static bool Different(byte[] a, byte[] b)
    {
        int required = Math.Min(a.Length/4, Math.Min(96, Math.Max(36, a.Length/16000)));
        for (int i = 0; i < a.Length; i += 4)
            if ((Math.Abs(a[i]-b[i]) > 20 || Math.Abs(a[i+1]-b[i+1]) > 20 ||
                 Math.Abs(a[i+2]-b[i+2]) > 20) && --required == 0)
                return true;
        return false;
    }

    async Task<Bitmap> Observe(Request r, Surface snapshot, byte[] baseline, Request at = null)
    {
        var box = CaptureArea(r);
        bool text = r.wait_for != "change";
        bool requireChange = baseline != null || !text;
        OcrEngine reader = null;
        string problem = "";
        if (text)
        {
            try
            {
                reader = CreateReader(System.Text.RegularExpressions.Regex.IsMatch(r.wait_for, @"[一-鿿]") ? "zh" : "auto");
            }
            catch (COMException) { }
            catch (ArgumentException) { }
            if (reader == null) problem = "ocr_unavailable";
        }
        CheckStop();
        phase = "observing";
        visible = false;
        Avoid(new Rect(ToDip(new Point(box.Left,box.Top)), ToDip(new Point(box.Right,box.Bottom))));
        InvalidateVisual();
        RefreshPanel();
        await Task.Delay(40);
        var timer = Stopwatch.StartNew();
#if QA
        if (quietTest && fixtureFolder != null) fixtureTimer.Start();
#endif
        int serial = resumeSerial, frames = 0;
        long stableSince = 0;
        byte[] reference = null, spare = null;
        bool inspected = false, matched = false;
        while (true)
        {
            if (paused)
            {
                timer.Stop();
                await RespectPause();
                timer.Start();
            }
            CheckStop();
            if (!snapshot.Matches(GetForegroundWindow(), false))
                throw new InvalidOperationException("观察窗口已切换，已停止。请核对上一步结果。");
            if (serial != resumeSerial)
            {
                serial = resumeSerial;
                reference = null;
            }
            Bitmap image = null;
            try
            {
                image = await Grab(box, snapshot);
                CheckStop();
                if (paused || serial != resumeSerial) continue;
                frames++;
                byte[] pixels = FramePixels(image, spare);
                long now = timer.ElapsedMilliseconds;
                if (baseline == null && requireChange) baseline = (byte[])pixels.Clone();
                bool changed = !requireChange || Different(pixels,baseline);
                if (reference == null || Different(pixels, reference))
                {
                    // Swap a fixed pair of buffers instead of allocating a new screen array every frame.
                    spare = reference;
                    reference = pixels;
                    stableSince = now;
                    inspected = matched = false;
                }
                else spare = pixels;
                bool stable = now - stableSince >= 135;
                if (text && changed && stable && !inspected && problem == "" && now < 3000)
                {
                    try
                    {
                        var limit = Math.Min(3000, now + 1000);
                        matched = await Task.Run(async () =>
                        {
                            // Windows OCR can split a single CJK character at 2x.
                            // Try original pixels first. Only accept an exact label.
                            foreach (bool original in new[] { true,false })
                            {
                                if (!original && (box.Width * box.Height >= 950000 ||
                                    Math.Max(box.Width,box.Height)>Math.Min(1750,OcrEngine.MaxImageDimension/2)))
                                    break;
                                int left = (int)(limit-timer.ElapsedMilliseconds);
                                if (left <= 0) break;
                                var hits = await ReadLabels(image,box,r.wait_for,reader,left,original);
                                if (at == null && hits.Count > 0) return true;
                                if (at != null && hits.Count == 1)
                                {
                                    var hit = hits[0];
                                    if (at.x >= hit.left && at.x < hit.right &&
                                        at.y >= hit.top && at.y < hit.bottom) return true;
                                }
                            }
                            return false;
                        });
                    }
                    catch (Exception) { problem = "ocr_unavailable"; }
                    inspected = true;
                    // Read a fresh frame after OCR to reject transient matches.
                    CheckStop();
                    continue;
                }
                bool ready = changed && stable && (!text || matched);
                if (ready || now >= 3000 || problem != "")
                {
                    observation = new Observation { state = problem != "" ? problem : !ready ? "timeout" :
                                                 text ? "matched" : "changed",
                                        origin = new[] {box.Left, box.Top}, frames = frames,
                                        wait_ms = now, completed = completed,
                                        next = ready ? "Inspect crop before acting." :
                                            "Unconfirmed. Observe only, do not repeat the action." };
                    var result = image;
                    image = null;
                    return result;
                }
            }
            finally { if (image != null) image.Dispose(); }
            await Task.Delay(65);
        }
    }
}
