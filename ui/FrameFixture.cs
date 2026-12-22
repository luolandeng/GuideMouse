#if QA
using System;
using System.IO;
using System.Diagnostics;
using System.Drawing;
using System.Linq;
using System.Drawing.Imaging;

partial class Guide
{
    // QA executable only. Never calls CopyFromScreen or sends real input.
    static string fixtureFolder;
    readonly Stopwatch fixtureTimer = new Stopwatch();

    Bitmap TestFrame(Rectangle box)
    {
        var folder = Path.Combine(fixtureFolder,File.ReadAllText(Path.Combine(fixtureFolder,"scene.txt")).Trim());
        long t = fixtureTimer.ElapsedMilliseconds;
        var path = Directory.GetFiles(folder,"*.png").OrderBy(p => p,StringComparer.Ordinal)
            .Last(p => Int32.Parse(Path.GetFileNameWithoutExtension(p)) <= t);
        using (var file = new Bitmap(path))
        {
            if (file.Width != box.Width || file.Height != box.Height)
                throw new ArgumentException("Wrong test crop.");
            return file.Clone(new Rectangle(0,0,box.Width,box.Height),PixelFormat.Format32bppRgb);
        }
    }
}
#endif
