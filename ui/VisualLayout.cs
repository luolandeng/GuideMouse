// Shape vocabulary for unfamiliar small icons. Only the binary edge mask is used.
// Labels describe geometry, not permissions or the meaning of an action.
using System;
using System.Drawing;
using System.Collections.Generic;
using System.Linq;

internal sealed partial class VisualIcon
{
    static double MX(Rectangle r) {return (r.Left+r.Right)*.5;}
    static double MY(Rectangle r) {return (r.Top+r.Bottom)*.5;}
    double X(Rectangle r) {return (MX(r)-bounds.Left)/bounds.Width;}
    double Y(Rectangle r) {return (MY(r)-bounds.Top)/bounds.Height;}
    static double Aspect(Rectangle r) {return (double)r.Width/r.Height;}

    // Flood the background with 4-connectivity (the strokes use 8-connectivity).
    // Keep closed spaces only, so tiny detached specks don't look like nodes.
    List<Rectangle> Cavities()
    {
        var holes=new List<Rectangle>();
        var used=new bool[ink.Length];
        var q=new Queue<int>();
        var delta=new[]{-1,1,-width,width};
        for(int j=bounds.Top;j<bounds.Bottom;j++)
            for(int i=bounds.Left;i<bounds.Right;i++)
            {
                int p=j*width+i;
                if(ink[p] || used[p]) continue;
                q.Enqueue(p);used[p]=true;
                int l=i,t=j,r=i,b=j,n=0;
                while(q.Count>0)
                {
                    int a=q.Dequeue(),x=a%width,y=a/width;
                    n++;l=Math.Min(l,x);r=Math.Max(r,x);t=Math.Min(t,y);b=Math.Max(b,y);
                    foreach(int d in delta)
                    {
                        int u=a+d;
                        if(!bounds.Contains(u%width,u/width) || used[u] || ink[u])continue;
                        used[u]=true;q.Enqueue(u);
                    }
                }
                if(l>bounds.Left && r<bounds.Right-1 && t>bounds.Top && b<bounds.Bottom-1 &&
                   r>l && b>t && n>=4)holes.Add(Rectangle.FromLTRB(l,t,r+1,b+1));
            }
        return holes;
    }
    bool Stroke(double x1,double y1,double x2,double y2)
    {
        int hits=0;
        for(int i=0;i<=12;i++)
            if(Mark(x1+(x2-x1)*i/12,y1+(y2-y1)*i/12,Math.Max(1,bounds.Width/25))) hits++;
        return hits>=11;
    }
    static bool Level(int least,int most,int dimension)
    {
        return most-least<=Math.Max(1,dimension*.09);
    }
    static bool RegularRows(Rectangle[] lines)
    {
        double step=(MY(lines.Last())-MY(lines[0]))/(lines.Length-1);
        if(step<2.5) return false;
        for(int i=0;i<lines.Length;i++)
            if(lines[i].Height>step*.67 || Math.Abs(MY(lines[i])-MY(lines[0])-step*i)>Math.Max(1,step*.18))return false;
        return true;
    }
    string TextBars(List<Rectangle> parts)
    {
        var lines=parts.Where(c=>c.Width>=5 && c.Width>=2.3*c.Height).OrderBy(MY).ToArray();
        if(lines.Length<3 || lines.Length>9 || !RegularRows(lines))return "";
        var extras=parts.Except(lines).ToArray();
        int w=lines.Max(c=>c.Width);
        bool sameLeft=Level(lines.Min(l=>l.Left),lines.Max(l=>l.Left),w);
        bool sameRight=Level(lines.Min(l=>l.Right),lines.Max(l=>l.Right),w);
        if(extras.Length==0 && w>=10 && Aspect(bounds)>.6 && Aspect(bounds)<2.1)
        {
            // Three equal bars are also a navigation menu. Only describe
            // the geometry, and only infer alignment with unequal lengths.
            if(sameLeft && sameRight)return lines.Length==3?"three_lines":"even_lines";
            if(lines.Length==3 && (lines[1].Width>w*.79 || lines[0].Width<w*.92 ||
                lines[2].Width<w*.92))return "";
            if(lines.Min(c=>c.Width)<w*.45)return "";
            if(sameLeft)return "left_lines";
            if(sameRight)return "right_lines";
            if(lines.Select(MX).Max()-lines.Select(MX).Min()<=Math.Max(1,w*.07))return "center_lines";
        }
        if(extras.Length==1)
        {
            var marker=extras[0];
            if(marker.Width<5 || marker.Width>bounds.Width*.6 || marker.Left>lines.Max(l=>l.Left))return "";
            if(lines.Length>=4 && marker.Height<bounds.Height*.74 &&
                lines.First().Width>=w*.9 && lines.Last().Width>=w*.9 &&
                lines.Skip(1).Take(lines.Length-2).All(l=>l.Left>=marker.Right-1 && l.Width<w*.8))
            {
                var all=bounds;
                bounds=marker;
                bool left=Mark(.05,.5,0) && Mark(.23,.23,1) && Mark(.23,.77,1) &&
                    !Mark(.83,.18,0) && !Mark(.83,.82,0);
                bool right=Mark(.95,.5,0) && Mark(.77,.23,1) && Mark(.77,.77,1) &&
                    !Mark(.17,.18,0) && !Mark(.17,.82,0);
                bounds=all;
                return left!=right?(left?"indent_left":"indent_right"):"indent_lines";
            }
            if(lines.Length==3 && sameLeft && sameRight && marker.Height>=bounds.Height*.85 &&
               marker.Right<lines[0].Left && marker.Width<marker.Height*.61)
            {
                var all=bounds;
                bounds=marker;
                bool doubleArrow=Bar(.5,true)>=14 && Mark(.14,.19,1) && Mark(.86,.19,1) &&
                    Mark(.14,.81,1) && Mark(.86,.81,1) && !Mark(.05,.5,0) && !Mark(.95,.5,0);
                bounds=all;
                if(doubleArrow)return "spacing_lines";
            }
            if(lines.Length==3 && marker.Height>=bounds.Height*.85 &&
                Math.Abs(lines[0].Width-lines[2].Width)>w*.25 &&
                marker.Right<lines.Min(l=>l.Right) && lines.Min(l=>l.Left)>marker.Left+marker.Width*.65)
                return "sort_lines";
        }
        if(extras.Length==2 && lines.Length==3 && sameLeft && sameRight &&
            extras.All(c=>c.Right<lines[0].Left && c.Width>=3 && c.Height>=bounds.Height*.29 &&
                c.Height<=bounds.Height*.5 && c.Width<c.Height) &&
            Math.Abs(extras[0].Left-extras[1].Left)<=2 &&
            Math.Abs(MY(extras[0])-MY(extras[1]))>=bounds.Height*.50 &&
            extras.OrderBy(MY).First().Width<extras.OrderBy(MY).Last().Width)
            return "numbered_lines";
        if(extras.Length==2 && lines.Length>=4 && sameLeft &&
            extras.All(c=>c.Right<=lines[0].Left && c.Width>=3 && c.Height>=bounds.Height*.25))
        {
            var all=bounds;
            int rings=0, arrows=0;
            foreach(var marker in extras)
            {
                bounds=marker;
                if(Cavities().Any(r=>r.Width>=marker.Width*.32 && r.Height>=marker.Height*.32))rings++;
                else if(Bar(.5,true)>=12 && !Mark(.05,.02,0) && !Mark(.92,.98,0))arrows++;
            }
            bounds=all;
            return rings==2?"square_rows":arrows==2?"spacing_lines":"";
        }
        if(extras.Length!=lines.Length || lines.Length>5) return "";
        var marks=extras.OrderBy(MY).ToArray();
        for(int j=0;j<lines.Length;j++)
            if(marks[j].Right>lines[j].Left || marks[j].Width>bounds.Width*.36 ||
                Math.Abs(MY(marks[j])-MY(lines[j]))>Math.Max(1.6,marks[j].Height*.3)) return "";
        if(sameLeft && sameRight)
            return marks.All(c=>Aspect(c)>.73 && Aspect(c)<1.34)?"bullet_lines":"numbered_lines";
        if(sameRight && lines[0].Left+w*.3<lines.Last().Left)return "nested_lines";
        return "";
    }
    string SingleShape(List<Rectangle> holes)
    {
        int w=bounds.Width,h=bounds.Height;
        if(w<10 || h<8)return "";
        double ratio=Aspect(bounds);
        if(holes.Count>=2 && holes.Count<=3 && ratio>.60 && ratio<1.18 &&
           Math.Abs(holes[0].Left-holes[1].Left)>w*.20 &&
           holes[0].Bottom>holes[1].Top && holes[0].Right>holes[1].Left &&
           holes[0].Top<holes[1].Top-h*.13 && holes[1].Bottom>holes[0].Bottom+h*.12 &&
           holes.Take(2).All(m=>m.Width>=w*.32 && m.Height>=h*.42) &&
           Bar(.04,true)>8 && Bar(.96,true)>8 &&
           !Mark(.02,.94,0) && !Mark(.96,.03,0))return "overlap_pages";
        if(holes.Count==3 && ratio>.65 && ratio<1.48 && holes.All(r=>r.Width>=w*.10 &&
            r.Width<=w*.34 && r.Height>=h*.1 && r.Height<=h*.34 && Aspect(r)>.57 && Aspect(r)<1.7))
        {
            var nodes=holes.OrderBy(Y).ToArray();
            // A vertical stem between two rings, with a third ring on
            // a side branch. Accept either orientation; a column of zeroes
            // or three detached dots cannot meet the stroke tests.
            double stem=(X(nodes[0])+X(nodes[2]))*.5;
            double side=X(nodes[1]);
            if(Math.Abs(X(nodes[0])-X(nodes[2]))<.09 && Math.Abs(stem-side)>.4 &&
               Y(nodes[0])<.29 && Y(nodes[2])>.71 && Y(nodes[1])>.22 && Y(nodes[1])<.61 &&
               nodes.Max(q=>q.Width)<=nodes.Min(q=>q.Width)*1.7 &&
               nodes.Max(q=>q.Height)<=nodes.Min(q=>q.Height)*1.7 &&
               Stroke(stem,.28,stem,.72))
            {
                double bend=stem*.28+side*.72;
                for(double y=Y(nodes[1])+.13;y<.74;y+=.035)
                    if(Stroke(stem,y,bend,y) && Stroke(side,Y(nodes[1])+.09,side,y-.08))
                        return "branch_nodes";
            }
            if(Y(nodes[1])<.39 && Y(nodes[2])>.63 && Math.Abs(X(nodes[2])-.5)<.18 &&
               Math.Abs(X(nodes[0])-X(nodes[1]))>.4 && Stroke(.27,.5,.73,.5))
                return "linked_nodes";
        }
        if(holes.Count==2)
        {
            var a=holes.First();var b=holes.Last();
            if(a.Width>w*.55 && b.Width>w*.55 && b.Height>h*.28 &&
                Math.Abs(X(a)-X(b))<.15 && Bar(.95,false)>=11 && Bar(.05,true)>=9 && Bar(.95,true)>=9)
            {
                if(Mark(.29,.025,1) && Mark(.71,.025,1) && !Mark(.5,.0,0) &&
                   Bar(.37,false)>=12 && b.Height>a.Height*1.4)return "calendar_outline";
                if(Mark(.21,.03,1) && !Mark(.84,.025,0) && ratio>1.03)return "folder_outline";
            }
            if(ratio>.52 && ratio<1.02 && Bar(.12,true)>=13 && X(a)>.36 && X(b)>.36 &&
                Y(a)<.44 && Y(b)>.55 && Math.Abs(X(a)-X(b))<.19 &&
                a.Width<=w*.54 && b.Width<=w*.54 && !Mark(.96,0,0) && !Mark(.96,1,0))return "letter_b";
        }
        if(holes.Count==1 && ratio>.51 && ratio<1.02 && holes[0].Width>w*.48 &&
           holes[0].Height>h*.54 && Bar(.05,false)>=11 && Bar(.04,true)>=12 && Bar(.96,true)>=12 &&
           !Mark(.50,.98,1) && Stroke(.09,.95,.5,.73) && Stroke(.5,.73,.91,.95))
            return "bookmark_outline";
        if(holes.Count==0 && ratio>.72 && ratio<1.38 && Bar(.5,false)>=14)
        {
            if(Stroke(.03,.5,.52,.04) && Stroke(.03,.5,.52,.96) &&
               !Mark(.8,.2,1) && !Mark(.8,.8,1) && !Mark(.5,.25,0))return "arrow_left";
            if(Stroke(.97,.5,.48,.04) && Stroke(.97,.5,.48,.96) &&
               !Mark(.2,.2,1) && !Mark(.2,.8,1) && !Mark(.5,.25,0))return "arrow_right";
        }
        if(holes.Count==0 && ratio>=1.4 && ratio<=2.4 && Stroke(.02,.05,.5,.95) &&
            Stroke(.5,.95,.98,.05) && !Mark(.5,.05,0))return "chevron_down";
        if(holes.Count==0 && ratio>.46 && ratio<=.95 && Bar(.05,false)>7 && Bar(.95,false)>7 &&
            Stroke(.31,.93,.69,.07) && !Mark(.11,.28,0) && !Mark(.93,.75,0))return "slanted_i";
        if(holes.Count>=2 && ratio>1.28 && Bar(.5,false)>=14 &&
           holes.Any(q=>Y(q)>.65) && !Mark(.5,.05,0))return "crossed_text";
        return "";
    }
    string Composite(List<Rectangle> parts,List<Rectangle> holes)
    {
        if(parts.Count==4 && holes.Count==4 && parts.All(p=>p.Width>=bounds.Width*.25 &&
            p.Width<=bounds.Width*.55 && p.Height>=bounds.Height*.25 && p.Height<=bounds.Height*.68) &&
            parts.Select(p=>(X(p)>.5?1:0)+(Y(p)>.5?2:0)).Distinct().Count()==4)
            return "four_tiles";
        if(parts.Count==3 && holes.Count==1)
        {
            var list=parts.OrderBy(MY).ToArray();
            if(list[1].Width>=bounds.Width*.9 && list[1].Height>=bounds.Height*.46 &&
               list[0].Width>=bounds.Width*.76 && list[2].Width>=bounds.Width*.76 &&
               list[0].Height<bounds.Height*.18 && list[2].Height<bounds.Height*.18)return "stacked_panel";
        }
        if(parts.Count!=2)return "";
        var a=parts.OrderByDescending(c=>c.Width*c.Height).First();
        var b=parts[0]==a?parts[1]:parts[0];
        int w=bounds.Width,h=bounds.Height;
        if(a.Width>w*.85 && a.Height>h*.83 && a.Contains(b))
        {
            if(holes.Any(m=>m.Width>w*.56 && m.Height>h*.54) && holes.Any(m=>
                b.Contains(m) && m.Width>=2 && m.Height>=2) && b.Width>=w*.3 && b.Width<w*.64 &&
                Y(b)>.5 && holes.Any(m=>X(m)>.63 && Y(m)<.39)) return "page_magnifier";
            var all=bounds;
            bounds=b;
            var plus=Cross()=="plus" || (Aspect(b)>.8 && Aspect(b)<1.25 &&
                Bar(.5,false)==15 && Bar(.5,true)==15 && !Mark(.13,.13,0) &&
                !Mark(.87,.13,0) && !Mark(.13,.87,0) && !Mark(.87,.87,0));
            bounds=all;
            if(plus && Y(b)>.45 && Mark(.23,.02,1) && !Mark(.87,.02,0) && Bar(.96,false)>=11)
                return "folder_plus";
        }
        if(Aspect(a)<.88 && b.Height<h*.27 && b.Width>=w*.34 && b.Left>=a.Right &&
           Y(b)>.77 && Stroke(.05,.025,.37,.39) && Stroke(.05,.73,.37,.39))
            return "prompt_chevron";
        if(b.Height<=Math.Max(2,h*.13) && b.Width>=w*.8 && Y(b)>.84 &&
           a.Width>w*.67 && a.Height>h*.62 && a.Bottom<=b.Top)
        {
            var all=bounds;
            bounds=a;
            bool u=Bar(.02,true)>9 && Bar(.98,true)>9 && !Mark(.52,.33,0) &&
                !Mark(.52,.05,0) && Mark(.5,.95,1);
            bounds=all;
            if(u)return "underlined_u";
        }
        if(b.Left>=a.Right && b.Height<h*.57 && b.Width<w*.43 && Aspect(a)>.71 && Aspect(a)<1.33 &&
            (Y(b)<.32 || Y(b)>.68))
        {
            var all=bounds;
            bounds=a;
            bool crossed=Stroke(.1,.05,.9,.95) && Stroke(.9,.05,.1,.95);
            bounds=all;
            if(crossed)return Y(b)<.5?"superscript":"subscript";
        }
        if(a.Width>=w*.65 && a.Height>=h*.65 && b.Width>=w*.6 && b.Height>=h*.6)
        {
            if(Bar(.03,true)>8 && Bar(.97,false)>8 && Stroke(.29,.68,.83,.12) &&
                !Mark(.51,.03,0) && !Mark(.97,.4,0))return "edit_square";
            if(holes.Count>=1 && Math.Abs(X(a)-X(b))>.19 && Math.Abs(Y(a)-Y(b))>.16 &&
                Bar(.04,true)>8 && Bar(.96,true)>8)return "overlap_pages";
        }
        if(Aspect(a)>1.28 && Aspect(b)>1.28 && Math.Abs(X(a)-X(b))<.13 &&
            Math.Abs(Y(a)-Y(b))>.38 && Math.Abs(a.Width-b.Width)<w*.2 &&
            !Mark(.5,.48,0) && !Mark(.07,.04,0) && !Mark(.93,.04,0) &&
            Mark(.5,.02,1) && Mark(.5,.98,1))return "paired_chevrons";
        return "";
    }
    string ReadLayout(List<Rectangle> parts)
    {
        bounds=parts.Aggregate(Rectangle.Union);
        if(!Centered(bounds) || bounds.Width>110 || bounds.Height>110)return "";
        if(width>height*1.27 && parts.Count>1)
        {
            // A small drop-down caret in an otherwise empty right gutter.
            var right=parts.OrderByDescending(p=>p.Right).First();
            if(right.X>=width*.61 && Aspect(right)>1.22 && right.Height<=height*.24 &&
               Math.Abs(MY(right)-height*.5)<height*.18 &&
               parts.Where(p=>p!=right).All(p=>p.Right<right.Left-width*.07))
            {
                parts=parts.Where(p=>p!=right).ToList();
                bounds=parts.Aggregate(Rectangle.Union);
            }
        }
        if(bounds.Width<8 || bounds.Height<7)return "";
        if(parts.Count>=3)
        {
            string lines=TextBars(parts);
            if(lines!="")return lines;
            if(parts.Count>4)return "";
        }
        var holes=Cavities();
        return parts.Count==1?SingleShape(holes):Composite(parts,holes);
    }
}
