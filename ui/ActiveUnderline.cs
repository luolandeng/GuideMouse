// A single colored underline plus matching title ink can signal an active tab.
// Hover backgrounds, gray borders, text underlines above the baseline, multiple
// marks, and a pointer by itself are intentionally insufficient.
using System;
using System.Drawing;

internal static class ActiveUnderline
{
    static int Difference(Color a,Color b)
    {
        return Math.Max(Math.Abs(a.R-b.R),Math.Max(Math.Abs(a.G-b.G),Math.Abs(a.B-b.B)));
    }

    internal static bool Marked(Bitmap bitmap,Rectangle box)
    {
        int w=box.Width,h=box.Height;
        if(w<20 || h<15 || w<h || w>h*7 || box.Left<0 || box.Top<0 ||
            box.Right>bitmap.Width || box.Bottom>bitmap.Height)return false;
        int middle=box.Left+w/2;
        for(int y=box.Bottom-1;y>=box.Bottom-Math.Max(2,h/7);y--)
        {
            var color=bitmap.GetPixel(middle,y);
            if(Math.Max(color.R,Math.Max(color.G,color.B))-Math.Min(color.R,Math.Min(color.G,color.B))<60)
                continue;
            int left=middle,right=middle;
            while(left>box.Left && Difference(bitmap.GetPixel(left-1,y),color)<30)left--;
            while(right<box.Right-1 && Difference(bitmap.GetPixel(right+1,y),color)<30)right++;
            int count=right-left+1;
            if(count<Math.Max(10,w*.2) || count>w*.91 ||
                Math.Abs(left+right-2*middle)>w*.17)continue;
            int above=y-Math.Max(3,h/7);
            if(Difference(color,bitmap.GetPixel(middle,above))<65 ||
                Difference(color,bitmap.GetPixel(box.Left+1,y))<55 ||
                Difference(color,bitmap.GetPixel(box.Right-2,y))<55)continue;
            int ink=0;
            for(int yy=box.Top+h/6;yy<box.Top+h*4/5;yy+=2)
                for(int xx=box.Left+w/10;xx<box.Right-w/10;xx+=2)
                    if(Difference(color,bitmap.GetPixel(xx,yy))<42)ink++;
            if(ink>=Math.Max(4,count/8)) return true;
        }
        return false;
    }
}
