// For read-only teaching only. Some toolkits expose tabs as ordinary push
// buttons. A mark must move within the same row and persist across samples.
using System;
using System.Collections.Generic;
using System.Linq;
using System.Threading.Tasks;
using System.Windows;
using Bitmap=System.Drawing.Bitmap;
using RectI=System.Drawing.Rectangle;

partial class Guide
{
    sealed class TabBand
    {
        internal UiItem[] entries;
        internal RectI region;

        internal UiItem Active(Bitmap frame)
        {
            UiItem current=null;
            foreach(var item in entries)
            {
                var rect=InnerRectangle(item.box);
                rect.Offset(-region.X,-region.Y);
                if(!ActiveUnderline.Marked(frame,rect))continue;
                if(current!=null)return null;
                current=item;
            }
            return current;
        }
    }

    async Task DetectTabs(List<UiItem> items,Surface owner)
    {
        if(shared)return;
        var rows=items.Where(c=>c.source=="uia" && !c.iconStrip && c.kind=="button" &&
            c.group!="" && c.state=="" && c.label.Length>=1 && c.label.Length<=20 &&
            c.box.Top>=Math.Max(0,owner.rect.y)+24*scale && c.box.Bottom<=owner.rect.y+160*scale &&
            c.box.Width>=c.box.Height && c.box.Width<=180*scale &&
            c.box.Height>=14*scale && c.box.Height<=52*scale)
            .GroupBy(c=>c.group).Where(g=>g.Count()>=3 && g.Count()<=18).Take(4);
        foreach(var group in rows)
        {
            var entries=group.OrderBy(c=>c.at.X).ToArray();
            if(entries.Select(c=>c.label).Distinct().Count()!=entries.Length)continue;
            bool row=true;
            for(int i=1;i<entries.Length;i++)
            {
                var a=entries[i-1].box;
                var b=entries[i].box;
                if(Math.Abs(b.Top-a.Top)>2 || Math.Abs(b.Height-a.Height)>2 ||
                    b.Left<a.Right-1 || b.Left-a.Right>a.Height*.65)row=false;
            }
            if(!row)continue;
            var zone=entries.Select(i=>InnerRectangle(i.box)).Aggregate(RectI.Union);
            if(zone.Width*zone.Height>150000 || !ClearCrop(zone,owner) ||
                entries.Any(e=>!ClearCrop(InnerRectangle(e.box),owner)))continue;
            var band=new TabBand {entries=entries,region=zone};
            UiItem active;
            using(var frame=await Grab(zone,owner,true))active=band.Active(frame);
            if(active==null || !active.enabled || !ClearCrop(zone,owner))continue;
            foreach(var item in entries)
            {
                item.kind="tab";
                item.state=item==active?"selected":"not_selected";
                item.selectionHint=true;
                item.band=band;
            }
        }
    }

    async Task<UiItem> ReadTab(UiItem item,Surface owner)
    {
        var group=item.band;
        if(shared || group==null || !ClearCrop(group.region,owner) ||
            group.entries.Any(i=>Target(i.at)!=owner.window))return null;
        var read=Task.Run(()=>{
            try
            {
                foreach(var sibling in group.entries)
                {
                    var c=sibling.element.Current;
                    if(c.IsOffscreen || c.IsPassword || c.BoundingRectangle!=sibling.box ||
                        c.IsEnabled!=sibling.enabled || SafeUiName(c.Name)!=sibling.label ||
                        UiIdentity(sibling.element)!=sibling.identity)return null;
                }
                var current=DescribeUi(item.element,owner);
                if(current==null || current.kind!="button" || current.group!=item.group ||
                   current.state!="" || current.identity!=item.identity)return null;
                return current;
            }
            catch(Exception){return null;}
        });
        sampling=read;
        if(await Task.WhenAny(read,Task.Delay(950))!=read)return null;
        var fresh=await read;
        var box=group.region;
        if(fresh==null || !ClearCrop(box,owner))return null;
        UiItem active;
        // The outline and the tip are outside all sampled rectangles. The
        // reserved strip prevents the speech bubble from covering its peers.
        using(var frame=new Bitmap(box.Width,box.Height,System.Drawing.Imaging.PixelFormat.Format32bppRgb))
        {
            using(var g=System.Drawing.Graphics.FromImage(frame))
                g.CopyFromScreen(box.Left,box.Top,0,0,frame.Size);
            active=group.Active(frame);
        }
        if(active==null || !active.enabled || !ClearCrop(box,owner))return null;
        fresh.kind="tab";
        fresh.band=group;
        fresh.underlined=active;
        fresh.selectionHint=true;
        fresh.state=active==item?"selected":"not_selected";
        return fresh;
    }
}
