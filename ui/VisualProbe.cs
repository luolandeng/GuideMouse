using System;
using System.Collections.Generic;
using System.Linq;
using System.Threading.Tasks;
using System.Windows;
using RectI=System.Drawing.Rectangle;

partial class Guide
{
    static string VisualName(string shape)
    {
        switch(shape)
        {
        case "magnifier": return "放大镜形图标";
        case "page_magnifier": return "带放大镜的页面图标";
        case "ellipsis": return "三点图标";
        case "vertical_ellipsis": return "竖排三点图标";
        case "three_lines": return "三横线图标";
        case "plus": return "加号形图标";
        case "diagonal_cross": return "叉形图标";
        case "split_vertical": return "左右分栏图标";
        case "split_horizontal": return "上下分栏图标";
        case "left_pane": return "左侧栏形图标";
        case "right_pane": return "右侧栏形图标";
        case "top_pane": return "顶部栏形图标";
        case "bottom_pane": return "底部栏形图标";
        case "even_lines": return "等长横线";
        case "left_lines": return "长短横线左对齐";
        case "right_lines": return "长短横线右对齐";
        case "center_lines": return "长短横线居中";
        case "indent_left": return "横线和左箭头";
        case "indent_right": return "横线和右箭头";
        case "indent_lines": return "缩进横线和箭头";
        case "sort_lines": return "箭头和递增横线";
        case "spacing_lines": return "上下箭头和横线";
        case "square_rows": return "两行方框和横线";
        case "prompt_chevron": return "右折角和下划线";
        case "bullet_lines": return "圆点列表";
        case "numbered_lines": return "编号状列表";
        case "nested_lines": return "阶梯状多级列表";
        case "linked_nodes": return "三点相连的分支图标";
        case "branch_nodes": return "竖线分支连接三个圆点";
        case "calendar_outline": return "带两枚挂环的日历框";
        case "folder_outline": return "文件夹轮廓";
        case "letter_b": return "粗体字母 B";
        case "bookmark_outline": return "底部带缺口的书签";
        case "arrow_left": return "向左箭头";
        case "arrow_right": return "向右箭头";
        case "chevron_down": return "向下的折角";
        case "slanted_i": return "倾斜的字母 I";
        case "crossed_text": return "文字中间穿过横线";
        case "four_tiles": return "四个分区方块";
        case "stacked_panel": return "矩形上下各一条横线";
        case "folder_plus": return "带加号的文件夹";
        case "underlined_u": return "下方有横线的字母 U";
        case "superscript": return "右上角带小字符的 X";
        case "subscript": return "右下角带小字符的 X";
        case "edit_square": return "方框和斜笔";
        case "overlap_pages": return "两个交叠的页面";
        case "paired_chevrons": return "上下相对的折角";
        default: return "";
        }
    }

    bool ClearCrop(RectI area,Surface window)
    {
        if (area.Width<6 || area.Height<6 || area.Left<0 || area.Top<0 ||
            area.Right>sw || area.Bottom>sh || area.Left<window.rect.x || area.Top<window.rect.y ||
            area.Right>window.rect.right || area.Bottom>window.rect.bottom ||
            !window.Matches(InspectionWindow(),false)) return false;
        foreach(var x in new[] {area.X+1, area.X+area.Width/2, area.Right-2})
            foreach(var y in new[] {area.Y+1, area.Y+area.Height/2, area.Bottom-2})
                if(Target(new Point(x,y))!=window.window) return false;
        return true;
    }

    static RectI InnerRectangle(Rect rect)
    {
        return RectI.FromLTRB((int)Math.Ceiling(rect.Left),(int)Math.Ceiling(rect.Top),
            (int)Math.Floor(rect.Right),(int)Math.Floor(rect.Bottom));
    }

    async Task<VisualIcon> ReadIcon(RectI crop,Surface window)
    {
        if (!ClearCrop(crop,window)) return null;
        using(var frame=await Grab(crop,window,true))
        {
            CheckStop();
            var icon=await Task.Run(()=>VisualIcon.Read(frame));
            if (!ClearCrop(crop,window) || icon==null) return null;
            icon.bounds.Offset(crop.X,crop.Y);
            return icon;
        }
    }

    // A single local crop per small cluster. No pixels, UI tree or OCR text
    // are retained in the model's overview. Never read edit fields or tab text.
    UiItem ShapeHint(UiItem provider,Point at,VisualIcon shape,Surface owner)
    {
        var box=shape.bounds;
        var visual=new Rect(box.Left,box.Top,box.Width,box.Height);
        visual.Inflate(5*scale,5*scale);
        return new UiItem {at=at,box=visual,kind="icon",state="unknown",source="pixels",
            glyph=shape.glyph,ink=shape.fingerprint,identity=shape.glyph,visualOnly=true,
            anchor=provider==null?"":provider.identity,location=LocationInWindow(at,owner),
            label=VisualName(shape.glyph),key=""};
    }

    static VisualIcon[] ReadTile(System.Drawing.Bitmap image,RectI region,List<UiItem> members)
    {
        var found=new VisualIcon[members.Count];
        for(int k=0;k<members.Count;k++)
        {
            var box=InnerRectangle(members[k].box);
            box.Offset(-region.Left,-region.Top);
            using(var patch=image.Clone(box,image.PixelFormat))
            {
                var shape=VisualIcon.Read(patch);
                if(shape!=null)shape.bounds.Offset(box.X+region.X,box.Y+region.Y);
                found[k]=shape;
            }
        }
        return found;
    }

    async Task OutlineIcons(UiResult result,Surface owner)
    {
        var controls=result.items.Take(80);
        var remaining=controls.Where(c=>c.label!="" && !c.suppressedCaption &&
            (c.kind=="button" || c.kind=="split_button" || c.kind=="tab" || c.kind=="menu_item") &&
            c.box.Width>=12 && c.box.Height>=12 && c.box.Width<=Math.Min(144,82*scale) &&
            c.box.Height<=Math.Min(144,72*scale) && c.box.Width<=2.0*c.box.Height)
            .Concat(result.unnamed.Where(i=>InButtonRow(i,result.unnamed)))
            .OrderBy(c=>c.at.Y).ThenBy(c=>c.at.X).Take(72).ToList();
        var timer=System.Diagnostics.Stopwatch.StartNew();
        while(remaining.Count>0 && timer.ElapsedMilliseconds<450)
        {
            var members=new List<UiItem>();
            var region=InnerRectangle(remaining[0].box);
            foreach(var c in remaining.ToArray())
            {
                var rect=InnerRectangle(c.box);
                var combined=RectI.Union(rect,region);
                if (combined.Width*combined.Height>155000) continue;
                remaining.Remove(c);
                if(rect.Width<12 || rect.Height<12 || !ClearCrop(rect,owner))continue;
                region=combined;members.Add(c);
            }
            CheckStop();
            if(members.Count==0 || !ClearCrop(region,owner)) continue;
            VisualIcon[] shapes,again=null;
            using(var image=await Grab(region,owner,true))
                shapes=await Task.Run(()=>ReadTile(image,region,members));
            if(!ClearCrop(region,owner))continue;
            if(members.Where((m,j)=>m.label=="" && shapes[j]!=null).Any())
            {
                await Task.Delay(85);
                if(!ClearCrop(region,owner))continue;
                using(var second=await Grab(region,owner,true))
                    again=await Task.Run(()=>ReadTile(second,region,members));
                if(!ClearCrop(region,owner))continue;
            }
            for(int i=0;i<members.Count;i++)
            {
                var shape=shapes[i];
                var item=members[i];
                if(shape==null)continue;
                if(item.label!="") {item.glyph=shape.glyph;continue;}
                if(again==null || again[i]==null || again[i].glyph!=shape.glyph ||
                   !shape.bounds.Equals(again[i].bounds) || !SameInk(shape.fingerprint,again[i].fingerprint) ||
                   !ClearCrop(InnerRectangle(item.box),owner) || VisualName(shape.glyph)=="")continue;
                result.items.Add(ShapeHint(item,item.at,shape,owner));
            }
        }
        if(remaining.Count>0)result.partial=true;
    }

    // For an explicit point, compare at most two nearby icons from the same UIA
    // group in this observation. No text recognition or new targets are added.
    async Task CompareIcons(UiResult result,Surface window)
    {
        var hit=result.hit;
        if(hit==null || hit.visualOnly || hit.group=="" || hit.label=="" || hit.box.Width>84*scale ||
            hit.box.Height>84*scale || !new[]{"button","tab","checkbox","radio"}.Contains(hit.kind)) return;
        var nearby=result.items.Take(5).Where(i=>i.group==hit.group && i.kind==hit.kind &&
            i.box.Width<=84*scale && i.box.Height<=84*scale && (i.at-hit.at).Length<105*scale &&
            (Math.Abs(i.at.X-hit.at.X)<8*scale || Math.Abs(i.at.Y-hit.at.Y)<8*scale))
            .Take(2).ToList();
        if(nearby.Count==0) return;
        var boxes=nearby.Select(i=>InnerRectangle(i.box)).ToList();
        if(boxes.Any(b=>b.Width<12 || b.Height<12 || !ClearCrop(b,window))) return;
        var union=boxes.Aggregate(RectI.Union);
        if(union.Width*union.Height>54000 || !ClearCrop(union,window)) return;
        using(var image=await Grab(union,window,true))
        {
            for(int i=0;i<boxes.Count;i++)
            {
                var crop=boxes[i];
                crop.Offset(-union.Left,-union.Top);
                using(var small=image.Clone(crop,image.PixelFormat))
                {
                    var shape=await Task.Run(()=>VisualIcon.Read(small));
                    if(shape!=null && ClearCrop(boxes[i],window)) nearby[i].glyph=shape.glyph;
                }
            }
        }
    }

    // No app-specific selectors. Only the small icon under the pointer is examined.
    // The explicit pixels path discards the provider name, state, shortcuts and neighbors.
    async Task SupplementUi(UiResult result,Point point,Surface window,bool onlyPixels,bool allowCaption)
    {
        var provider=result.hit;
        bool valid=provider!=null && !String.IsNullOrWhiteSpace(provider.label);
        if (onlyPixels)
        {
            result.hit=null;
            result.items.Clear();
        }
        if (result.blocked) return;
        if(allowCaption && provider!=null && !valid && !provider.suppressedCaption &&
            provider.kind=="button" && CaptionGlyph(provider.box,window))
        {
            var labels=await StableCaptions(new List<UiItem>{provider},window);
            if(labels.Count==1)
            {
                labels[0].at=point;
                result.hit=labels[0];
                return;
            }
        }
        bool bounded=provider!=null && provider.box.Width<=84*scale && provider.box.Height<=84*scale;
        if (provider!=null && !bounded && valid && !onlyPixels) return;
        if (provider!=null && (provider.kind=="field_label" || provider.kind=="scrollbar" ||
            provider.kind=="slider" || provider.kind=="progress")) return;
        var size=(int)Math.Round(Math.Min(140,48*scale));
        var crop=bounded ? InnerRectangle(provider.box) :
            new RectI((int)point.X-size/2,(int)point.Y-size/2,size,size);
        if (provider!=null && !bounded && (provider.box.Width<crop.Width || provider.box.Height<crop.Height))
            crop=InnerRectangle(provider.box);
        if (crop.Width<=144 && crop.Height<=144 && crop.Width>=12 && crop.Height>=12)
        {
            var icon=await ReadIcon(crop,window);
            if(icon!=null)
            {
                if(!onlyPixels && valid) { provider.glyph=icon.glyph;return; }
                // Pixel-only guesses require a second independent, stationary frame.
                await Task.Delay(90);
                var again=await ReadIcon(crop,window);
                if(again==null || icon.glyph!=again.glyph || !SameInk(icon.fingerprint,again.fingerprint) ||
                   !icon.bounds.Equals(again.bounds)) return;
                var hint=ShapeHint(provider,point,icon,window);
                if(!bounded && !hint.box.Contains(point)) return;
                result.hit=hint;
                return;
            }
        }
        if(!allowCaption || provider==null || provider.suppressedCaption || (!onlyPixels && valid)) return;
        if (!new[]{"button","split_button","menu_item","tab","checkbox","radio"}.Contains(provider.kind))
            return;
        var textBox=InnerRectangle(provider.box);
        if (textBox.Width>320*scale || textBox.Height>64*scale || !ClearCrop(textBox,window)) return;
        string text=await ReadOneCaption(textBox,window,false);
        if(text=="" || !ClearCrop(textBox,window)) return;
        await Task.Delay(80);
        if(text!=await ReadOneCaption(textBox,window,true) || !ClearCrop(textBox,window)) return;
        result.hit=new UiItem {at=point,box=provider.box,kind="label",state="unknown",source="ocr",
            identity=text,ink=text,visualOnly=true,label=text,key=""};
    }

    static string CleanVisualText(string raw)
    {
        var normalized=raw.Normalize(System.Text.NormalizationForm.FormKC).Trim();
        normalized=System.Text.RegularExpressions.Regex.Replace(normalized,@"(?<=[\u3400-\u9fff])\s+(?=[\u3400-\u9fff])","");
        normalized=System.Text.RegularExpressions.Regex.Replace(normalized,@"\s*\(\s*[A-Za-z]\s*\)\s*$","");
        return SafeUiName(normalized.Trim());
    }

    async Task<string> ReadOneCaption(RectI area,Surface window,bool nativeSize)
    {
        try
        {
            using(var frame=await Grab(area,window,true))
            {
                return await Task.Run(async ()=>{
                    string value="";
                    var engine=CreateReader("zh") ?? CreateReader("en");
                    if(engine!=null) await ReadLabels(frame,area,"-",engine,1200,nativeSize,
                        text=>value=CleanVisualText(text));
                    return value.Length>=2 && value.Length<=24 ? value : "";
                });
            }
        }
        catch (ArgumentException) { return ""; }
        catch (System.Runtime.InteropServices.COMException) { return ""; }
    }
}
