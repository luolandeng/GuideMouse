// Small, theme-independent, local glyph observations. No templates, app identifiers,
// downloaded model, or dependency on the accessibility name or UI state.
using System;
using System.Drawing;
using System.Linq;
using System.Collections.Generic;

internal sealed partial class VisualIcon
{
    internal string glyph, fingerprint;
    internal Rectangle bounds;
    readonly int width, height;
    readonly bool[] ink;

    VisualIcon(Bitmap frame)
    {
        width=frame.Width;
        height=frame.Height;
        ink=new bool[width*height];
        // The dominant flat color is usually the background. Quantize anti-aliased edges.
        var buckets=new Dictionary<int,int>();
        var pixels=new int[ink.Length];
        for (int y=0; y<height; y++)
            for (int x=0; x<width; x++)
            {
                int pixel=frame.GetPixel(x,y).ToArgb();
                pixels[y*width+x]=pixel;
                int id=pixel&0xF8F8F8, n;
                buckets.TryGetValue(id,out n);
                buckets[id]=n+1;
            }
        var background=buckets.OrderByDescending(kv=>kv.Value).First();
        // Refuse photographs, gradients with no flat surrounding surface, or blank patches.
        if (background.Value*100<ink.Length*39) return;
        var distances=new int[ink.Length];
        int peak=0;
        for (int i=0;i<ink.Length;i++)
        {
            int distance=0;
            for (int offset=0;offset<=16;offset+=8)
                distance=Math.Max(distance,Math.Abs(((pixels[i]>>offset)&255)-(((background.Key>>offset)&255)+3)));
            peak=Math.Max(peak,distance);
            distances[i]=distance;
        }
        if (peak<44) return;
        for (int i=0;i<ink.Length;i++) ink[i]=distances[i]>=Math.Max(30,peak*34/100);
    }

    List<Rectangle> Components(bool diagonal=true)
    {
        var seen=new bool[ink.Length];
        var queue=new Queue<int>();
        var boxes=new List<Rectangle>();
        for (int i=0;i<ink.Length && boxes.Count<45;i++)
        {
            if (!ink[i] || seen[i]) continue;
            int l=width,t=height,r=0,b=0,n=0;
            seen[i]=true;
            queue.Enqueue(i);
            while(queue.Count>0)
            {
                int p=queue.Dequeue(), x=p%width,y=p/width;
                n++;
                l=Math.Min(l,x);t=Math.Min(t,y);r=Math.Max(r,x);b=Math.Max(b,y);
                for(int j=Math.Max(y-1,0);j<=Math.Min(y+1,height-1);j++)
                    for(int k=Math.Max(x-1,0);k<=Math.Min(x+1,width-1);k++)
                    {
                        int q=j*width+k;
                        if (!ink[q] || seen[q] || (!diagonal && j!=y && k!=x)) continue;
                        seen[q]=true;
                        queue.Enqueue(q);
                    }
            }
            if (n>=3 && l>0 && t>0 && r<width-1 && b<height-1)
                boxes.Add(Rectangle.FromLTRB(l,t,r+1,b+1));
        }
        return boxes;
    }

    bool Mark(double x,double y,int radius)
    {
        int cx=bounds.X+(int)Math.Round(x*(bounds.Width-1));
        int cy=bounds.Y+(int)Math.Round(y*(bounds.Height-1));
        for(int j=Math.Max(bounds.Top,cy-radius);j<=Math.Min(bounds.Bottom-1,cy+radius);j++)
            for(int i=Math.Max(bounds.Left,cx-radius);i<=Math.Min(bounds.Right-1,cx+radius);i++)
                if (ink[j*width+i]) return true;
        return false;
    }

    bool Lens(bool onPage=false)
    {
        // A closed round loop, a clear center, and a diagonal handle that extends past it.
        if (Mark(.39,.39,Math.Max(1,bounds.Width/11)) || (!onPage && Mark(.95,.08,1)) || Mark(.05,.95,1)) return false;
        int tail=0;
        for(int i=0;i<8;i++) if(Mark(.74+.033*i,.74+.033*i,1)) tail++;
        if (tail<6) return false;
        int tolerance=Math.Max(1,bounds.Width/22);
        for(double a=.35;a<=.436;a+=.015)
        {
            int hits=0;
            for(int n=0;n<40;n++)
            {
                double angle=n*Math.PI/20;
                if(Mark(a+(a-.018)*Math.Cos(angle),a+(a-.018)*Math.Sin(angle),tolerance)) hits++;
            }
            if (hits>=36) return true;
        }
        return false;
    }

    int Bar(double fraction,bool vertical)
    {
        int hits=0;
        for(int n=1;n<16;n++)
        {
            double k=n/16.0;
            if (Mark(vertical?fraction:k,vertical?k:fraction,1)) hits++;
        }
        return hits;
    }

    string Panels()
    {
        if (Bar(.02,true)<12 || Bar(.98,true)<12 || Bar(.02,false)<12 || Bar(.98,false)<12) return "";
        for (int axis=0;axis<2;axis++)
        {
            bool vertical=axis==0;
            double lo=2,hi=-1;
            int runs=0;
            bool prior=false;
            for(int i=4;i<=16;i++)
            {
                bool line=Bar(i/20.0,vertical)>=13;
                if(line)
                {
                    if(!prior) runs++;
                    lo=Math.Min(lo,i/20.0);hi=Math.Max(hi,i/20.0);
                }
                prior=line;
            }
            if (runs!=1 || hi-lo>.26) continue;
            double mid=(hi+lo)*.5;
            if (Math.Abs(mid-.5)<.085) return vertical?"split_vertical":"split_horizontal";
            if (vertical) return mid<.5?"left_pane":"right_pane";
            return mid<.5?"top_pane":"bottom_pane";
        }
        return "";
    }

    bool Dots(Rectangle[] boxes)
    {
        if (boxes.Length!=3) return false;
        var sorted=boxes.OrderBy(r=>r.X).ToArray();
        double avg=boxes.Average(r=>r.Width);
        if(avg<2 || avg>12 || sorted[2].Right-sorted[0].Left<avg*3.9 ||
            sorted[2].Right-sorted[0].Left>avg*10) return false;
        if(boxes.Any(r=>Math.Abs(r.Height-avg)>avg*.52 || Math.Abs(r.Width-avg)>avg*.5 ||
             Math.Abs(r.Top-sorted[0].Top)>1)) return false;
        return Math.Abs(sorted[2].Left+sorted[0].Left-2*sorted[1].Left)<=2;
    }

    bool ThreeLines(Rectangle[] boxes)
    {
        if(boxes.Length!=3) return false;
        var rows=boxes.OrderBy(r=>r.Top).ToArray();
        var first=rows[0];
        if(first.Width<10 || rows.Any(r=>r.Width<4*r.Height ||
            Math.Abs(r.Left-first.Left)>1 || Math.Abs(r.Right-first.Right)>1 ||
            Math.Abs(r.Height-first.Height)>1)) return false;
        int spacing=rows[1].Top-first.Top;
        if(spacing<=first.Height || spacing>first.Width*.55 ||
            Math.Abs(rows[2].Top-rows[1].Top-spacing)>1) return false;
        foreach(var row in rows)
        {
            bounds=row;
            if(Bar(.5,false)<15) return false;
        }
        return true;
    }

    // Report geometry only. Neither a plus nor a diagonal cross implies an action.
    string Cross()
    {
        if(!Mark(.5,.5,0) || Math.Abs(bounds.Width-bounds.Height)>2) return "";
        bool straight=Bar(.5,false)>=14 && Bar(.5,true)>=14;
        int tolerance=Math.Max(1,bounds.Width/22);
        if(!straight)
            for(int i=0;i<=16;i++)
                if(!Mark(i/16.0,i/16.0,tolerance) || !Mark(i/16.0,1-i/16.0,tolerance)) return "";
        int total=0,extra=0;
        for(int y=0;y<bounds.Height;y++)
            for(int x=0;x<bounds.Width;x++)
            {
                if(!ink[(bounds.Top+y)*width+bounds.Left+x]) continue;
                total++;
                double u=x/(bounds.Width-1.0)-.5,v=y/(bounds.Height-1.0)-.5;
                double d=straight?Math.Min(Math.Abs(u),Math.Abs(v)):Math.Abs(Math.Abs(u)-Math.Abs(v))*.707;
                if(d>.145) extra++;
            }
        if(total>bounds.Width*bounds.Height*.48 || extra*25>total) return "";
        return straight?"plus":"diagonal_cross";
    }

    bool Centered(Rectangle r)
    {
        return Math.Abs(r.Left+r.Right-width)<width*.48 &&
            Math.Abs(r.Top+r.Bottom-height)<height*.48;
    }

    internal static VisualIcon Read(Bitmap frame)
    {
        if (frame.Width<12 || frame.Height<12 || frame.Width>144 || frame.Height>144) return null;
        var v=new VisualIcon(frame);
        var parts=v.Components();
        if (parts.Count==0 || parts.Count>=12) return null;
        string layout=v.ReadLayout(parts);
        if(layout!="") v.glyph=layout;
        else if(parts.Count==3)
        {
            if(v.Dots(parts.ToArray())) v.glyph="ellipsis";
            else if(v.Dots(parts.Select(p=>new Rectangle(p.Y,p.X,p.Height,p.Width)).ToArray()))
                v.glyph="vertical_ellipsis";
            else if(v.ThreeLines(parts.ToArray())) v.glyph="three_lines";
            else return null;
            v.bounds=parts.Aggregate(Rectangle.Union);
            if (!v.Centered(v.bounds)) return null;
        }
        else if(v.LensOnPage(parts))
        {
            v.glyph="page_magnifier";
        }
        else
        {
            var eligible=parts.Where(r=>Math.Min(r.Width,r.Height)>=10 && Math.Max(r.Width,r.Height)<=88 &&
                Math.Abs(r.Width-r.Height)<=Math.Max(2,r.Width*.2) && v.Centered(r)).ToList();
            if (eligible.Count!=1) return null;
            v.bounds=eligible[0];
            if(parts.Any(r=>r!=v.bounds && r.Width*r.Height>=v.bounds.Width*v.bounds.Height*.10)) return null;
            v.glyph=v.Lens()?"magnifier":v.Panels();
            if (v.glyph=="" && parts.Count==1) v.glyph=v.Cross();
            if (v.glyph=="") return null;
        }
        char[] bits=new char[256];
        for(int i=0;i<bits.Length;i++)
            bits[i]=v.Mark((i%16)/15.0,(i/16)/15.0,0)?'1':'0';
        v.fingerprint=new String(bits);
        return v;
    }

    bool LensOnPage(List<Rectangle> parts)
    {
        // An anti-aliased handle can meet the page by a single diagonal pixel.
        if (parts.Count==1) parts=Components(false);
        if (parts.Count!=2) return false;
        var page=parts.OrderByDescending(r=>r.Width*r.Height).First();
        var glass=parts[0]==page ? parts[1] : parts[0];
        if (!Centered(page) || glass.Width<10 || glass.Width>page.Width*.82 ||
            Math.Abs(glass.Width-glass.Height)>2 || glass.Top<page.Top+page.Height*.3 ||
            glass.Left>page.Left+page.Width*.35 || glass.Bottom<page.Bottom) return false;
        bounds=glass;
        if (!Lens(true)) return false;
        bounds=page;
        if(Bar(.02,false)<12 || Bar(.98,true)<12) return false;
        bounds=Rectangle.Union(page,glass);
        return true;
    }
}
