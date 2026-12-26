"""Exercise the shipped shape reader on in-memory glyphs. No display access or UI."""

import os
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HARNESS = """
using System;
using System.Drawing;
using System.Drawing.Drawing2D;
class Probe
{
    static int cases;
    static void Expect(Bitmap b,string expected)
    {
        var reading=VisualIcon.Read(b);
        string actual=reading==null?"unknown":reading.glyph;
        if(actual!=expected)throw new Exception("Case "+(cases+1)+": "+actual+" vs "+expected);
        if(reading!=null && (reading.bounds.IsEmpty || reading.fingerprint.Length!=256))
            throw new Exception("Missing local signature");
        cases++;
    }
    static int Main()
    {
        try { return CheckAll(); }
        catch(Exception e){ Console.Error.WriteLine(e.GetType().Name + " " + e.Message);return 1; }
    }
    static void Indicator(Bitmap b,bool expected)
    {
        if(ActiveUnderline.Marked(b,new Rectangle(0,0,b.Width,b.Height))!=expected)
            throw new Exception("Incorrect indicator "+cases);
        cases++;
    }
    static int CheckAll()
    {
        foreach(bool dark in new[]{false,true})
        foreach(int zoom in new[]{1,2})
        using(var b=new Bitmap(44*zoom,44*zoom))
        using(var g=Graphics.FromImage(b))
        using(var p=new Pen(dark?Color.WhiteSmoke:Color.FromArgb(40,40,40),2))
        using(var ink=new SolidBrush(p.Color))
        {
            Color bg=dark?Color.FromArgb(44,44,44):Color.White;
            g.ScaleTransform(zoom,zoom);
            g.SmoothingMode=SmoothingMode.AntiAlias;
            g.Clear(bg);
            Expect(b,"unknown");
            g.DrawEllipse(p,8,8,20,20);
            Expect(b,"unknown");
            g.DrawLine(p,25,25,35,35);
            Expect(b,"magnifier");
            g.FillEllipse(ink,14,14,7,7);
            Expect(b,"unknown");
            g.Clear(bg);
            g.FillRectangle(ink,6,6,30,30);
            Expect(b,"unknown");
            g.Clear(bg);
            g.DrawRectangle(p,6,6,30,30);
            Expect(b,"unknown");
            g.DrawLine(p,21,6,21,36);
            Expect(b,"split_vertical");
            g.Clear(bg);
            g.DrawRectangle(p,6,6,30,30);
            g.DrawLine(p,6,21,36,21);
            Expect(b,"split_horizontal");
            g.Clear(bg);
            g.DrawRectangle(p,6,6,30,30);
            g.DrawLine(p,14,6,14,36);
            Expect(b,"left_pane");
            g.Clear(bg);
            g.DrawRectangle(p,6,6,30,30);
            g.DrawLine(p,6,28,36,28);
            Expect(b,"bottom_pane");
            g.Clear(bg);
            foreach(int x in new[]{10,20,30})g.FillEllipse(ink,x,20,4,4);
            Expect(b,"ellipsis");
            g.FillEllipse(ink,15,7,5,5);
            Expect(b,"unknown");
            g.Clear(bg);
            foreach(int y in new[]{10,20,30})g.FillEllipse(ink,20,y,4,4);
            Expect(b,"vertical_ellipsis");
            g.Clear(bg);
            foreach(int y in new[]{12,22,32})g.DrawLine(p,9,y,35,y);
            Expect(b,"three_lines");
            foreach(int middle in new[]{9,15,21})
            {
                g.Clear(bg);
                g.DrawLine(p,9,11,35,11);
                g.DrawLine(p,middle,21,middle+14,21);
                g.DrawLine(p,9,31,35,31);
                Expect(b,middle==9?"left_lines":middle==15?"center_lines":"right_lines");
            }
            g.Clear(bg);
            foreach(int y in new[]{8,17,26,35})g.DrawLine(p,9,y,35,y);
            Expect(b,"even_lines");
            g.Clear(bg);
            foreach(int y in new[]{10,21,32})
            {
                g.DrawLine(p,16,y,35,y);
                g.FillEllipse(ink,7,y-2,4,4);
            }
            Expect(b,"bullet_lines");
            foreach(bool mirror in new[]{false,true})
            {
                int stem=mirror?31:13,side=44-stem;
                g.Clear(bg);
                foreach(int y in new[]{8,36})g.DrawEllipse(p,stem-4,y-4,8,8);
                g.DrawEllipse(p,side-4,12,8,8);
                Expect(b,"unknown");
                g.DrawLine(p,stem,12,stem,32);
                g.DrawLine(p,side,20,side,26);
                g.DrawLine(p,stem,26,side,26);
                Expect(b,"branch_nodes");
            }
            using(var tab=new Bitmap(92*zoom,42*zoom))
            using(var paint=Graphics.FromImage(tab))
            using(var accent=new SolidBrush(dark?Color.SkyBlue:Color.RoyalBlue))
            {
                paint.ScaleTransform(zoom,zoom);
                paint.Clear(bg);
                paint.FillRectangle(accent,26,39,40,3);
                Indicator(tab,false);
                paint.FillRectangle(accent,33,12,4,16);
                paint.FillRectangle(accent,43,12,4,16);
                Indicator(tab,true);
                paint.FillRectangle(accent,0,39,92,3);
                Indicator(tab,false);
                paint.Clear(bg);
                paint.FillRectangle(accent,5,6,82,30);
                Indicator(tab,false);
                paint.Clear(bg);
                paint.FillRectangle(ink,26,39,40,3);
                paint.FillRectangle(ink,33,12,4,16);
                Indicator(tab,false);
            }
            g.Clear(bg);
            g.DrawLine(p,10,22,34,22);
            Expect(b,"unknown");
            g.DrawLine(p,22,10,22,34);
            Expect(b,"plus");
            g.Clear(bg);
            g.DrawLine(p,10,10,34,34);
            Expect(b,"unknown");
            g.DrawLine(p,34,10,10,34);
            Expect(b,"diagonal_cross");
            g.Clear(bg);
            g.DrawLines(p,new[]{new Point(9,16),new Point(9,7),new Point(35,7),
                new Point(35,33),new Point(24,33)});
            g.DrawEllipse(p,5,21,12,12);
            g.DrawLine(p,15,31,21,37);
            Expect(b,"page_magnifier");
        }
        using(var small=new Bitmap(8,8))Expect(small,"unknown");
        using(var large=new Bitmap(160,160))Expect(large,"unknown");
        Console.WriteLine("PASS "+cases+" glyph checks");
        return 0;
    }
}
"""


def main():
    compiler = Path(os.environ["WINDIR"]) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
    with tempfile.TemporaryDirectory(prefix="gm-shape-") as tmp:
        here = Path(tmp)
        source = here / "Probe.cs"
        source.write_text(HARNESS, encoding="utf8")
        out = here / "Probe.exe"
        subprocess.run(
            [
                str(compiler),
                "/nologo",
                "/r:System.Drawing.dll",
                f"/out:{out}",
                str(ROOT / "ui/VisualIcon.cs"),
                str(ROOT / "ui/VisualLayout.cs"),
                str(ROOT / "ui/ActiveUnderline.cs"),
                str(source),
            ],
            check=True,
        )
        run = subprocess.run([str(out)], capture_output=True, timeout=8)
        print(run.stdout.decode("utf8", "replace"), end="")
        if run.returncode:
            raise RuntimeError(run.stderr.decode("utf8", "replace")[:420])


if __name__ == "__main__":
    main()
