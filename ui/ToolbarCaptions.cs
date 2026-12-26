// Opt-in recognition of the short label below an otherwise unnamed toolbar
// icon. No OCR of arbitrary parts of a window, and no action authority.
using System;
using System.Collections.Generic;
using System.Linq;
using System.Text.RegularExpressions;
using System.Threading.Tasks;
using System.Windows;
using Bitmap=System.Drawing.Bitmap;
using RectI=System.Drawing.Rectangle;

partial class Guide
{
    async Task CaptionButtons(UiResult result,Surface owner)
    {
        var buttons=result.captions.Where(b=>InButtonRow(b,result.captions))
            .OrderBy(b=>b.box.Left).ToList();
        if(buttons.Count<3)return;
        if(buttons.Count>16)result.partial=true;
        var hints=await StableCaptions(buttons.Take(16).ToList(),owner);
        result.items.AddRange(hints);
    }

    static string ButtonText(string text)
    {
        // A drop-down chevron is sometimes decoded as punctuation. Reject
        // sentence fragments, URLs, numbers, account labels and path names.
        string value=CleanVisualText(text).TrimEnd(' ', ',', '，','⌄','﹀','▼','▾','、','“','”');
        if(value.Length<2 || value.Length>12 ||
            !Regex.IsMatch(value,@"\A[\u3400-\u9fffA-Za-z][\u3400-\u9fffA-Za-z ]+\z") ||
            Regex.IsMatch(value,"账号|账户|登录|密码|头像|个人|钱包|密钥|验证码|profile|login|account|secret|token",
                RegexOptions.IgnoreCase))return "";
        return value.Trim();
    }

    static async Task<string[]> ReadButtonText(Bitmap surface,RectI clip,RectI[] captions,int zoom)
    {
        var labels=new string[captions.Length];
        using(var readerImage=new Bitmap((captions.Max(b=>b.Width)+20)*zoom,
            (captions.Max(b=>b.Height)+12)*zoom*captions.Length))
        {
            int stride=readerImage.Height/captions.Length;
            using(var g=System.Drawing.Graphics.FromImage(readerImage))
            {
                g.Clear(System.Drawing.Color.White);
                g.InterpolationMode=System.Drawing.Drawing2D.InterpolationMode.HighQualityBicubic;
                for(int i=0;i<captions.Length;i++)
                {
                    var src=captions[i];
                    src.Offset(-clip.Left,-clip.Top);
                    var dest=new RectI(10*zoom,stride*i+6*zoom,src.Width*zoom,src.Height*zoom);
                    g.DrawImage(surface,dest,src,System.Drawing.GraphicsUnit.Pixel);
                }
            }
            var engine=CreateReader("zh") ?? CreateReader("en");
            if(engine==null)return labels;
            await ReadLabels(readerImage,RectI.Empty,"-",engine,950,true,null,false,(t,b,s)=>{
                int index=t/stride;
                if(index>=captions.Length || b>(index+1)*stride || b-t<6*zoom)return;
                labels[index]=labels[index]==null ? ButtonText(s) : "";
            });
        }
        return labels;
    }

    async Task<List<UiItem>> StableCaptions(List<UiItem> buttons,Surface owner)
    {
        var hints=new List<UiItem>();
        var boxes=buttons.Select(i=>{
            var r=InnerRectangle(i.box);
            return RectI.FromLTRB(r.Left,r.Top+r.Height*53/100,r.Right,r.Bottom);
        }).ToArray();
        if(boxes.Length==0 || boxes.Length>16 || boxes.Any(b=>!ClearCrop(b,owner)))return hints;
        var region=boxes.Aggregate(RectI.Union);
        if(region.Width*region.Height>155000 || !ClearCrop(region,owner))return hints;
        string[] first=null;
        try
        {
            foreach(int zoom in new[]{2,3})
            {
                CheckStop();
                if(!ClearCrop(region,owner) || boxes.Any(b=>!ClearCrop(b,owner)))return hints;
                string[] text;
                using(var frame=await Grab(region,owner,true))
                    text=await Task.Run(()=>ReadButtonText(frame,region,boxes,zoom));
                if(!ClearCrop(region,owner))return hints;
                if(first==null)
                {
                    if(text.All(String.IsNullOrEmpty))return hints;
                    first=text;
                    await Task.Delay(60);
                    continue;
                }
                for(int i=0;i<text.Length;i++)
                {
                    if(String.IsNullOrEmpty(text[i]) || first[i]!=text[i] || !ClearCrop(boxes[i],owner))continue;
                    var b=buttons[i];
                    hints.Add(new UiItem {at=b.at,box=b.box,location=b.location,kind="label",
                        state="unknown",key="",source="ocr",visualOnly=true,anchor=b.identity,
                        identity=text[i],ink=text[i],label=text[i]});
                }
            }
        }
        catch(ArgumentException) {hints.Clear();}
        catch(System.Runtime.InteropServices.COMException) {hints.Clear();}
        return hints;
    }
}
