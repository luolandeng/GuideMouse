// Some accessibility providers expose icon groups rather than toolbars.
// Treat a row as controls only with action semantics AND a regular layout.
using System;
using System.Collections.Generic;
using System.Linq;
using System.Text.RegularExpressions;
using System.Windows;
using System.Windows.Automation;

partial class Guide
{
    sealed class IconPart
    {
        internal Rect bounds;
        internal AutomationElement element;
        internal string family;
        internal bool marked;
    }

    static readonly Regex SelectionClass=new Regex(
        @"(?:^|\s)(?:(?:is|state|mod)[-_])?(?:selected|active|checked)(?=\s|$)",
        RegexOptions.IgnoreCase | RegexOptions.CultureInvariant);

    bool CompactGlyph(Rect rect,Surface window)
    {
        // Limit shape discovery to the narrow toolbar above a document.
        var top=Math.Max(0,window.rect.y);
        return !rect.IsEmpty && rect.Top>=top+34*scale && rect.Bottom<=top+166*scale &&
            rect.Width>=12*scale && rect.Width<=52*scale && rect.Height>=12*scale &&
            rect.Height<=42*scale && rect.Width>=rect.Height*.78 && rect.Width<=rect.Height*1.82;
    }

    bool CaptionGlyph(Rect rect,Surface window)
    {
        var top=Math.Max(0,window.rect.y);
        return !rect.IsEmpty && rect.Top>=top+34*scale && rect.Bottom<=top+168*scale &&
            rect.Width>=28*scale && rect.Width<=112*scale && rect.Height>42*scale &&
            rect.Height<=72*scale && rect.Width>=rect.Height*.62 && rect.Width<=rect.Height*2.15;
    }

    static bool Invokable(AutomationElement el,bool cached)
    {
        var property=AutomationElement.IsInvokePatternAvailableProperty;
        return Equals(cached ? el.GetCachedPropertyValue(property,true) :
            el.GetCurrentPropertyValue(property,true),true);
    }

    UiItem GlyphButton(AutomationElement element,Surface window,bool cached=false)
    {
        var c=cached ? element.Cached : element.Current;
        if(c.ControlType!=ControlType.Group || c.IsOffscreen || c.IsPassword ||
           !(CompactGlyph(c.BoundingRectangle,window) || CaptionGlyph(c.BoundingRectangle,window)) ||
           (c.ClassName??"").IndexOf("button",StringComparison.OrdinalIgnoreCase)<0 ||
           !Invokable(element,cached) || !String.IsNullOrWhiteSpace(element.Current.Name) ||
           TreeWalker.ControlViewWalker.GetFirstChild(element)!=null) return null;
        // The provider establishes only the bounds, never a name or action.
        var rect=c.BoundingRectangle;
        var point=new Point(Math.Floor(rect.Left+rect.Width*.5),Math.Floor(rect.Top+rect.Height*.5));
        if(Target(point)!=window.window)return null;
        return new UiItem {element=element,identity=UiIdentity(element),label="",key="",state="",
            kind="button",box=rect,at=point,location=LocationInWindow(point,window)};
    }

    static bool InButtonRow(UiItem item,List<UiItem> candidates)
    {
        var b=item.box;
        var line=candidates.Where(i=>Math.Abs(i.box.Top-b.Top)<=b.Height*.1 &&
            Math.Abs(i.box.Height-b.Height)<=b.Height*.1 && Math.Abs(i.at.X-item.at.X)<=b.Height*4.1)
            .OrderBy(i=>i.at.X).ToList();
        int adjacent=1,at=line.IndexOf(item);
        for(int i=at-1;i>=0 && line[i+1].box.Left-line[i].box.Right<=b.Height*.44 &&
            line[i+1].box.Left>=line[i].box.Right-1;i--)adjacent++;
        for(int i=at+1;i<line.Count && line[i].box.Left-line[i-1].box.Right<=b.Height*.44 &&
            line[i].box.Left>=line[i-1].box.Right-1;i++)adjacent++;
        return adjacent>=3;
    }

    IconPart IconCandidate(AutomationElement el,Surface window,bool cached=false)
    {
        var info=cached ? el.Cached : el.Current;
        var t=info.ControlType;
        if ((t!=ControlType.Group && t!=ControlType.Button && t!=ControlType.Custom) ||
            info.IsOffscreen || info.IsPassword) return null;
        var box=info.BoundingRectangle;
        if (box.IsEmpty || box.Width<12*scale || box.Height<12*scale ||
            box.Width>62*scale || box.Height>62*scale ||
            Math.Abs(box.Width-box.Height)>box.Height*.52) return null;
        // Refuse inline pictures, grids and text. No document value is queried.
        var a=window.rect;
        double gap=104*scale;
        if (box.Left>a.x+gap && box.Top>a.y+gap && box.Right<a.right-gap && box.Bottom<a.bottom-gap)
            return null;
        if(!Invokable(el,cached))
            return null;
        var walk=TreeWalker.ControlViewWalker;
        var child=walk.GetFirstChild(el);
        if(child==null || child.Current.ControlType!=ControlType.Image || child.Current.IsOffscreen ||
            child.Current.IsPassword || walk.GetNextSibling(child)!=null) return null;
        var art=child.Current.BoundingRectangle;
        if(art.IsEmpty || art.Width<6*scale || art.Height<6*scale || !box.Contains(art)) return null;
        string style=info.ClassName??"";
        return new IconPart {element=el,bounds=box,marked=SelectionClass.IsMatch(style),
            family=Regex.Replace(SelectionClass.Replace(style,""),@"\s+"," ").Trim()};
    }

    static bool Aligned(Rect a, Rect b, bool row)
    {
        var w=Math.Min(a.Width,b.Width);
        var h=Math.Min(a.Height,b.Height);
        if(Math.Abs(a.Width-b.Width)>w*.18 || Math.Abs(a.Height-b.Height)>h*.18) return false;
        var x=Math.Abs(a.Left-b.Left);
        var y=Math.Abs(a.Top-b.Top);
        return row ? y<=h*.16 && x>=w*.8 && x<=w*1.8 : x<=w*.16 && y>=h*.8 && y<=h*1.8;
    }

    IEnumerable<UiItem> GroupedIcons(List<IconPart> candidates,Surface window)
    {
        if(candidates.Count<3) yield break;
        var used=new HashSet<IconPart>();
        foreach(var start in candidates)
        {
            if(used.Contains(start))continue;
            foreach(bool row in new bool[]{true,false})
            {
                var batch=new List<IconPart>{start};
                for(int j=0;j<batch.Count && batch.Count<=24;j++)
                    foreach(var x in candidates)
                        if(!used.Contains(x) && !batch.Contains(x) && x.family==start.family &&
                            Aligned(batch[j].bounds,x.bounds,row)) batch.Add(x);
                if(batch.Count<3 || batch.Count>24)continue;
                var items=new List<UiItem>();
                bool selected=batch.Count(c=>c.marked)==1;
                foreach(var member in batch)
                {
                    used.Add(member);
                    UiItem item=null;
                    try { item=DescribeUi(member.element,window,true); }
                    catch(ElementNotAvailableException) { }
                    if(item==null || item.suppressedCaption)continue;
                    if(selected && item.state=="")
                    {
                        item.kind="tab";
                        item.state=member.marked?"selected":"not_selected";
                        item.selectionHint=true;
                    }
                    items.Add(item);
                }
                if(items.Count<3 || items.Count(c=>c.label!="")<2)break;
                string group=items[0].group+"/icons/"+String.Join(":",items.Select(i=>i.identity).OrderBy(s=>s));
                foreach(var item in items)
                {
                    item.group=group;
                    yield return item;
                }
                break;
            }
        }
    }

    UiItem RefreshItem(UiItem prior,Surface owner)
    {
        if(!prior.iconStrip)return DescribeUi(prior.element,owner);
        var walk=TreeWalker.ControlViewWalker;
        var parent=walk.GetParent(prior.element);
        if(parent==null || (PrivateUi(parent) && !StructuralDocument(parent))) return null;
        var list=new List<IconPart>();
        int n=0;
        for(var child=walk.GetFirstChild(parent);child!=null && n++<80;child=walk.GetNextSibling(child))
        {
            var c=IconCandidate(child,owner);
            if(c!=null) list.Add(c);
        }
        return GroupedIcons(list,owner).FirstOrDefault(i=>i.identity==prior.identity && i.group==prior.group);
    }
}
