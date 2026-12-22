#if QA
using System;
using System.IO;
using System.Text;
using System.Windows;

partial class Guide
{
    // Same acceptance predicate as the production UIA probe, fed metadata
    // from an isolated test web page. No desktop input or field lookup here.
    void FieldChecks(string[] args)
    {
        try
        {
            var lines = File.ReadAllLines(args[1], Encoding.UTF8);
            var first = new FieldProof { id = new[] { 1 }, pid = 100, bounds = new Rect(80, 80, 480, 50) };
            var p = new Point(100, 105);
            foreach (string line in lines)
            {
                var parts = line.Split('|');
                var actual = new FieldProof {
                    id = new[] { Int32.Parse(parts[1]) }, pid = Int32.Parse(parts[2]),
                    bounds = new Rect(Double.Parse(parts[3]), Double.Parse(parts[4]), 480, 50)
                };
                bool ok = actual.Accepts(first, p, parts[5]=="1", parts[6]=="1", parts[7]=="1",
                    parts[8]=="1", true, parts[9]=="1",parts[10]=="1",parts[11],parts[12]);
                if (ok != (parts[13]=="1"))
                    throw new Exception("Unexpected result: " + parts[0]);
            }
            var a = CaptureArea(new Request {x=80,y=80,x2=560,y2=130});
            if (a.Width != 480 || a.Height != 50 || a.X != 80 || a.Y != 80)
                throw new Exception("Wrong image geometry");
            try
            {
                CaptureArea(new Request {x=15,y=20,x2=sw+1,y2=200});
                throw new Exception("Out of bounds crop accepted");
            }
            catch (ArgumentException) { }
            File.WriteAllText(args[2], "PASS " + lines.Length + " focus cases, native crop and bounds", Encoding.UTF8);
        }
        catch(Exception e)
        {
            File.WriteAllText(args[2], "FAIL " + e.Message, Encoding.UTF8);
        }
        Exit();
    }
}
#endif
