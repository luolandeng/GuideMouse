// One live, single-window postcondition at a time. A different frame is a reason
// to inspect, not a successful result. No pixels or UIA objects leave this host.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Linq;
using System.Text.RegularExpressions;
using System.Threading.Tasks;
using System.Windows;
using Bitmap=System.Drawing.Bitmap;
using RectI=System.Drawing.Rectangle;

partial class Guide
{
    sealed class ReviewPlan
    {
        internal Surface window;
        internal string caption, expect, label, initial, last, scope, previousPeer="", corrected="";
        internal UiItem target, point;
        internal List<UiItem> peers=new List<UiItem>();
        internal Stopwatch clock=new Stopwatch();
        internal long waitLimit, firstMatch, nextSample;
        internal int missing, failures, samples, consecutive, stateReads, wrongStable, longest, wrongCount;
        internal bool checking, rebound, wrongActive, titleExtended, disappears;
        internal string lastIdentity, lastWrong;
        internal bool observedChange, active=true, armed, clicking, clicked, passive, hadLabel, lastLabel;
        internal byte[] baseline, iconBaseline;
        internal bool? iconChanged;
        internal RectI zone, originalBox, lastBox;
        internal string outcome="watching";
        internal object Export()
        {
            bool unknown=outcome=="window_changed" || outcome=="unavailable" || outcome=="stale" ||
                outcome=="stopped" || outcome=="superseded";
            bool stateOnly=outcome=="unconfirmed" && stateReads>=2 && label!="";
            string note=unknown?"Result unknown. Do not claim success or absence. Do not repeat the action.":
                stateOnly?"State confirmed, but the heading change was not verified in this scope. Do not repeat input.":null;
            return new {state=outcome,passed=outcome=="verified", expectation=expect, before=initial,
                after=unknown?"unknown":last, samples=samples, stable_reads=longest,
                notice=note, visual_scope=label==""?null:scope,
                visual_condition=label==""?null:disappears?"disappears":"appears",
                state_match=unknown || expect=="appears"?(bool?)null:stateReads>=2,
                selection_pixels=unknown?null:iconChanged,
                visual_goal=label!="" ? label:null, visual_match=unknown?(bool?)null:lastLabel, changed=observedChange,
                title_extended=titleExtended,
                wrong_turns=wrongCount, input_sent=clicked, rebound=rebound, elapsed_ms=clock.ElapsedMilliseconds};
        }
    }
    ReviewPlan verifying;
    Task sampling;
    object latestReview;
    UiItem actionTarget;
    Rect lastCardRect=Rect.Empty;

    static string StateOf(UiItem item,string expected)
    {
        if (item==null || item.visualOnly) return "unknown";
        if (expected=="enabled" || expected=="disabled") return item.enabled?"enabled":"disabled";
        return item.state=="" ? "unknown" : item.state;
    }

    static string AutoGoal(UiItem item)
    {
        if (item.visualOnly) return "";
        if (!item.enabled) return "enabled";
        switch(item.state)
        {
            case "off":return "on";
            case "on":return "off";
            case "not_selected":return "selected";
            case "expanded":return "collapsed";
            case "collapsed":return "expanded";
            default:return "";
        }
    }

    static bool IsActiveItem(string state)
    {
        return state=="selected" || state=="expanded" || state=="on";
    }
    static string ShortControl(UiItem item)
    {
        string s=Regex.Replace(item.label,@"\([A-Za-z]\)[:：]?$","").TrimEnd('：',':');
        return String.IsNullOrWhiteSpace(s) || s.Length>30?"当前控件":s;
    }
    static string StepDescription(string expected)
    {
        switch(expected)
        {
            case "on": return "已开启";
            case "off": return "已关闭";
            case "selected": return "已选中";
            case "not_selected":return "已取消选中";
            case "expanded":return "已展开";
            case "collapsed":return "已收起";
            case "enabled":return "现在可以使用了";
            case "disabled":return "现在已不可用";
            default:return "已显示";
        }
    }

    bool ReviewSurface(ReviewPlan r)
    {
        return locked && !stopped && r.window.Matches(InspectionWindow(),false) &&
               WindowCaption(r.window.window)==r.caption && DesktopReady();
    }

    // A preview may prepend a short mode name to the same document title.
    // This allowance is strictly read-only. It never rebinds the click, owner,
    // UIA references, or future commands. A different document still interrupts.
    bool ReviewOwnerAfterAction(ReviewPlan r)
    {
        if (ReviewSurface(r)) return true;
        if (verifying!=r || !r.active || !locked || stopped || paused || editing ||
            r.titleExtended || r.expect!="appears" || r.label=="" || r.caption.Length<5 ||
            (r.clicking ? !r.clicked : !r.armed) ||
            !r.window.Matches(InspectionWindow(),false) || !DesktopReady()) return false;
        string current=WindowCaption(r.window.window);
        int extra=current.Length-r.caption.Length;
        if(extra<2 || extra>32 || !Char.IsWhiteSpace(current[extra-1]) ||
            !current.EndsWith(r.caption,StringComparison.Ordinal) ||
            !current.Take(extra-1).Any(Char.IsLetter)) return false;
        r.titleExtended=true;
        r.caption=current;
        r.lastBox=RectI.Empty;
        r.consecutive=0;
        r.lastLabel=false;
        return ReviewSurface(r);
    }

    void StopVerification(string state)
    {
        var r=verifying;
        if (r==null || !r.active) return;
        r.clock.Stop();
        r.active=false;
        r.outcome=state;
        r.baseline=null;
        r.iconBaseline=null;
        latestReview=r.Export();
        verifying=null;
        if (state=="superseded" || state=="stopped") return;
        watched=null;
        if (!ReviewSurface(r) || state=="window_changed" || state=="stale")
        {
            DismissInspection();
            Flash("界面变了，未确认这一步。请重新指认。");
            return;
        }
        if (state=="verified")
        {
            string success=r.expect=="appears" ? "已看到“"+r.label+"”。" :
                "“"+ShortControl(r.target)+"”"+StepDescription(r.expect)+"。";
            if (r.label!="" && r.expect!="appears" && r.label!=ShortControl(r.target))
                success+="已看到“"+r.label+"”。";
            var proof=r.target;
            if (r.lastLabel && !r.disappears && !r.lastBox.IsEmpty)
            {
                // Point to the result, not the earlier button. The shared mouse stays put.
                var box=r.lastBox;
                proof=new UiItem {
                    at=new Point(box.Left+box.Width*.5,box.Top+box.Height*.5),
                    box=new Rect(box.X,box.Y,box.Width,box.Height), source="proof"
                };
            }
            ShowInspection(proof,"已核对",success,true);
            card.icon="done";
        }
        else if (state=="already_satisfied")
            ShowInspection(r.point,"已经是这个状态","开始前就已达到目标，这次没有记录为新完成。",false);
        else if (state=="unavailable")
            ShowInspection(r.point,"没有可靠证据","无法读取目标状态。本次不算通过，请检查当前界面。",false);
        else if(state=="unconfirmed" && r.stateReads>=2 && r.label!="")
        {
            ShowInspection(r.point,"只确认了控件状态","“"+ShortControl(r.target)+"”"+
                StepDescription(r.expect)+"，还没确认标题变化。先别重复操作。",false);
            SetReviewLocation(r);
        }
        else if(state=="wrong_target")
        {
            ShowInspection(r.point,"再看一下","当前是“"+r.lastWrong+"”，要找的是“"+
                ShortControl(r.target)+"”。准备好再试一次。",false);
            SetReviewLocation(r);
        }
        else if(r.passive)
        {
            DismissInspection();
            Flash("还没有确认目标变化。需要时可再问一次。");
        }
        else
        {
            ShowInspection(r.point,"还没确认", r.observedChange?
                "画面有变化，但还没有看到本步要找的结果。先别重复操作。":
                "没有看到预期变化。先看一下当前界面。",false);
        }
        // The bound item has intentionally changed. Don't invalidate the result card
        // by comparing it with the old state on the next hotkey-mode timer tick.
        watched=null;
        cardExpiry=sessionClock.ElapsedMilliseconds+5500;
        RefreshPanel();
        InvalidateVisual();
    }

    async Task<UiItem> ReadBoundControl(UiItem item,Surface owner,bool after=false)
    {
        if (item==null || item.visualOnly || item.element==null) return null;
        if (sampling!=null && !sampling.IsCompleted) return null;
        if(item.band!=null)return await ReadTab(item,owner);
        var read=Task.Run(()=>{
            try
            {
                var control=RefreshItem(item,owner);
                if(control!=null && control.identity==item.identity && control.kind==item.kind &&
                    control.label==item.label && control.box.Contains(item.at))
                {
                    control.at=item.at;
                    return control;
                }
            }
            catch (Exception) { }
            // Some toolkits destroy and recreate a toggle after changing its icon.
            // Only re-identify it for reading. Never use a replacement for an action.
            if (!after || item.iconStrip || item.label=="" || !owner.Matches(InspectionWindow(),false)) return null;
            try
            {
                var found=ScanUi(owner,item.at,false);
                var match=found.hit;
                if (found.blocked || match==null || match.kind!=item.kind || match.label!=item.label ||
                    match.key!=item.key || !match.box.Equals(item.box) ||
                    (item.key=="" && (item.group=="" || item.group!=match.group))) return null;
                return match;
            }
            catch(Exception) { return null; }
        });
        sampling=read;
        if(await Task.WhenAny(read,Task.Delay(1350))!=read) return null;
        return await read;
    }

    async Task ConfirmClickTarget()
    {
        if (actionTarget==null) return;
        int serial=resumeSerial;
        var target=actionTarget;
        var seen=await ReadBoundControl(target,front);
        CheckStop();
        if (serial!=resumeSerial || paused || !target.Same(seen) || !seen.enabled ||
            !boundWindow.Matches(InspectionWindow(),false) || boundTitle!=WindowCaption(front.window))
            throw new ActionBlocked("stale","操作前控件已改变，本次没有点击。");
    }

    RectI ReviewRegion(Request rule,Surface window,Point focus)
    {
        var bounds=window.rect;
        int gutter=Math.Max(14,(int)Math.Ceiling(13*scale));
        int left=Math.Max(0,bounds.x+gutter),top=Math.Max(0,bounds.y+gutter);
        int right=Math.Min(sw,bounds.right-gutter),bottom=Math.Min(sh,bounds.bottom-gutter);
        int w=Math.Min((int)(345*scale),right-left),h=Math.Min((int)(230*scale),bottom-top);
        if (w<30 || h<20) throw new ArgumentException("目标区域太小，无法核对。");
        w=Math.Min(w,540000/h);
        string scope=rule.shape??"near";
        if (rule.x2>0)
        {
            var box=CaptureArea(rule);
            if(!RectI.FromLTRB(left,top,right,bottom).Contains(box) || box.Width*box.Height>550000)
                throw new ArgumentException("请只框住当前窗口中的一小块提示区域。");
            return box;
        }
        int x=(int)focus.X-w/2,y=(int)focus.Y-h/2;
        if(scope=="left") { x=left; y=top; }
        else if(scope=="right")
        {
            // A split pane's heading is close to the center, not the right edge.
            w=Math.Min((right-left)/2,Math.Min(960,540000/h));
            x=right-w; y=top;
        }
        else if(scope=="bottom") {x=left; y=bottom-h;}
        else if(scope=="top") {y=top;}
        else if(scope!="near") throw new ArgumentException("核对区域无效。");
        return new RectI(Math.Max(left,Math.Min(x,right-w)),Math.Max(top,Math.Min(y,bottom-h)),w,h);
    }

    // Remove our own UI from the local OCR input. Do not flash the overlay on every read.
    void MaskGuide(Bitmap image, RectI clip)
    {
        using(var g=System.Drawing.Graphics.FromImage(image))
        {
            Action<Rect> mask=zone=>{
                if (zone.IsEmpty) return;
                zone.Inflate(15,15);
                var a=Physical(zone.TopLeft);
                var b=Physical(zone.BottomRight);
                g.FillRectangle(System.Drawing.Brushes.Gray,(int)a.X-clip.Left,(int)a.Y-clip.Top,
                    (int)(b.X-a.X)+1,(int)(b.Y-a.Y)+1);
            };
            mask(DockRect());
            if(visible && !hiddenBySwitch)
            {
                mask(lastCardRect);
                mask(new Rect(tip.X-25,tip.Y-25,60,61));
            }
        }
    }

    async Task<RectI> LabelProof(ReviewPlan plan,bool before)
    {
        var rect=plan.zone;
        if (!ReviewSurface(plan) || !ClearCrop(rect,plan.window))
            throw new ArgumentException("请保持核对区域完整可见。");
        bool clean=before || plan.disappears;
        using(var image=clean ? await Grab(rect,plan.window,true) :
            new Bitmap(rect.Width,rect.Height,System.Drawing.Imaging.PixelFormat.Format32bppRgb))
        {
            if(!clean)
            {
                using(var g=System.Drawing.Graphics.FromImage(image))
                    g.CopyFromScreen(rect.Left,rect.Top,0,0,image.Size);
                if(!ReviewSurface(plan) || !ClearCrop(rect,plan.window))
                    throw new ArgumentException("观察窗口已变化。");
                MaskGuide(image,rect);
            }
            byte[] bytes=FramePixels(image);
            if(before) plan.baseline=bytes;
            var previous=plan.baseline;
            if(!before && previous==null) return RectI.Empty;
            var matches=await Task.Run(async ()=>{
                var reader=CreateReader(Regex.IsMatch(plan.label,@"[\u3400-\u9fff]")?"zh":"en") ?? CreateReader("zh");
                if(reader==null) throw new ArgumentException("本机无法识别目标文字。");
                var hits=await ReadLabels(image,rect,plan.label,reader,1200,true,null,true);
                // Native size may see only a placeholder. Include the larger pass before
                // excluding inputs, otherwise a real heading is missed whenever the caret blinks.
                if(plan.disappears || image.Width*image.Height<400000)
                    hits.AddRange(await ReadLabels(image,rect,plan.label,reader,1200,false,null,true));
                return hits;
            });
            RectI area;
            if(!before && plan.disappears)
            {
                // Absence is insufficient. Require the same control to be collapsed,
                // no OCR hit at either scale, and a change at the original glyphs.
                if(matches.Count>0 || plan.originalBox.IsEmpty) return RectI.Empty;
                area=plan.originalBox;
            }
            else
            {
                if (matches.Count==0) return RectI.Empty;
                if (matches.Count>12) throw new ArgumentException("相同文字过多，请缩小核对区域。");
                // A pane's heading and an input placeholder can have the same words.
                var filtered=Task.Run(()=>matches.Where(VisibleCaption).OrderBy(m=>m.top)
                    .ThenBy(m=>m.left).ToList());
                if(await Task.WhenAny(filtered,Task.Delay(950))!=filtered)
                    throw new ArgumentException("文字区域的控件没有响应。");
                var candidates=await filtered;
                if (candidates.Count==0) return RectI.Empty;
                var hit=candidates[0];
                area=RectI.FromLTRB(hit.left,hit.top,hit.right,hit.bottom);
                if (before) return area;
            }
            if (!ReviewSurface(plan) || !ClearCrop(rect,plan.window) || !rect.Contains(area))
                return RectI.Empty;
            if (Target(new Point(area.Left+area.Width/2,area.Top+area.Height/2))!=plan.window.window)
                return RectI.Empty;
            // Compare the exact text pixels with the pre-step image. A blinking caret
            // or another item elsewhere in the pane cannot satisfy the check.
            int delta=0;
            for(int y=area.Top-rect.Top;y<area.Bottom-rect.Top;y++)
                for(int x=area.Left-rect.Left;x<area.Right-rect.Left;x++)
                {
                    int offset=4*(y*rect.Width+x);
                    if(Math.Abs(bytes[offset]-previous[offset])>30 ||
                       Math.Abs(bytes[offset+1]-previous[offset+1])>30 ||
                       Math.Abs(bytes[offset+2]-previous[offset+2])>30) delta++;
                }
            if(delta<Math.Max(12,area.Width*area.Height/55)) return RectI.Empty;
            return area;
        }
    }

    static bool VisibleCaption(Hit hit)
    {
        try
        {
            var current=System.Windows.Automation.AutomationElement.FromPoint(new Point(hit.x,hit.y));
            var walk=System.Windows.Automation.TreeWalker.ControlViewWalker;
            bool caption=false;
            for(int i=0;i<32 && current!=null;i++,current=walk.GetParent(current))
            {
                var type=current.Current.ControlType;
                if (type==System.Windows.Automation.ControlType.ToolTip ||
                    type==System.Windows.Automation.ControlType.TitleBar || current.Current.IsPassword)
                    return false;
                if (StructuralDocument(current)) return caption;
                if (PrivateUi(current) || current.Current.IsOffscreen) return false;
                if(type==System.Windows.Automation.ControlType.Text)
                    caption |= current.Current.BoundingRectangle.Height<=(hit.bottom-hit.top)*3.0;
                if (UiRole(type)!="" || IsStrip(type)) caption=true;
                if(i==0 && type==System.Windows.Automation.ControlType.Group &&
                    (current.Current.ClassName??"").IndexOf("button",StringComparison.OrdinalIgnoreCase)>=0 &&
                    Equals(current.GetCurrentPropertyValue(
                        System.Windows.Automation.AutomationElement.IsInvokePatternAvailableProperty,true),true))
                {
                    var box=current.Current.BoundingRectangle;
                    caption|=box.Contains(new Point(hit.x,hit.y)) && box.Width<=360 && box.Height<=180 &&
                        box.Height<=(hit.bottom-hit.top)*6;
                }
                if(type==System.Windows.Automation.ControlType.Window) return i<12 || caption;
            }
            return caption;
        }
        catch (Exception) {return false;}
    }

    // An active-class hint in a custom icon strip is not sufficient proof.
    // Require a visible change within that same small item, clear of our ink.
    async Task<bool> SelectionProof(ReviewPlan plan,bool initial)
    {
        var crop=InnerRectangle(plan.target.box);
        if(crop.Width<12 || crop.Height<12 || crop.Width*crop.Height>45000 ||
            !ReviewSurface(plan) || !ClearCrop(crop,plan.window))return false;
        using(var frame=await Grab(crop,plan.window,true))
        {
            if(!ReviewSurface(plan) || !ClearCrop(crop,plan.window))return false;
            var bytes=FramePixels(frame);
            if(initial)
            {
                plan.iconBaseline=bytes;
                return true;
            }
            var before=plan.iconBaseline;
            if(before==null || before.Length!=bytes.Length)return false;
            int changed=0;
            for(int i=0;i<bytes.Length;i+=4)
            {
                if(Math.Abs(before[i]-bytes[i])>=9 || Math.Abs(before[i+1]-bytes[i+1])>=9 ||
                   Math.Abs(before[i+2]-bytes[i+2])>=9) changed++;
            }
            return changed>=Math.Max(12,crop.Width*crop.Height/25);
        }
    }

    async Task<ReviewPlan> MakeReview(Request command,UiItem point,Surface owner,string caption)
    {
        var rule=command.check;
        var goal=point;
        if (!String.IsNullOrEmpty(rule.target) && !uiTargets.TryGetValue(rule.target,out goal))
            throw new ArgumentException("核对目标已过期。");
        var expectation=rule.value??"auto";
        if(expectation=="auto") expectation=AutoGoal(goal);
        string phrase=(rule.label??"").Trim();
        if(expectation=="" && phrase!="") expectation="appears";
        if(expectation=="" && command.op=="ui_show") return null;
        if(!new[]{"on","off","selected","not_selected","expanded","collapsed","enabled","disabled","appears"}.Contains(expectation))
            throw new ArgumentException("该控件没有可自动核对的状态，请指定预期变化。");
        if ((phrase!="" && (phrase.Length<2 || phrase.Length>32 || SafeUiName(phrase)!=phrase)) ||
            (expectation=="appears" && phrase=="") || (rule.seconds<1 || rule.seconds>90))
            throw new ArgumentException("请提供可见的短标签和 1 至 90 秒的核对时长。");
        var plan=new ReviewPlan {
            target=goal,point=point,window=owner,caption=caption,
            expect=expectation,label=phrase,scope=rule.x2>0?"region":rule.shape??"near",
            waitLimit=(long)(rule.seconds*1000),
            clicking=command.op=="ui_act",passive=command.op=="ui_show"
        };
        if(expectation!="appears")
        {
            var current=await ReadBoundControl(goal,owner);
            if(!goal.Same(current)) throw new ArgumentException("控件已改变，需要重新定位。");
            plan.initial=plan.last=StateOf(current,expectation);
            bool compatible=plan.initial==expectation ||
                new[]{"on/off","off/on","selected/not_selected","not_selected/selected",
                    "collapsed/expanded","expanded/collapsed","enabled/disabled","disabled/enabled"}
                .Contains(plan.initial+"/"+expectation);
            if(!compatible) throw new ArgumentException("这里无法核实指定的状态。");
            if(goal.selectionHint && expectation!=plan.initial && !await SelectionProof(plan,true))
                throw new ArgumentException("请保持选项卡完整可见。");
            if(goal.group!="" && (goal.kind=="tab" || goal.kind=="radio"))
            {
                plan.peers=uiTargets.Values.Where(i=>i.group==goal.group && i.identity!=goal.identity &&
                    i.kind==goal.kind && !IsActiveItem(i.state) && i.enabled).Take(8).ToList();
            }
        }
        else plan.initial=plan.last="absent";
        if (phrase!="")
        {
            plan.disappears=expectation=="collapsed" && Simple(phrase)==Simple(ShortControl(goal));
            plan.zone=ReviewRegion(rule,owner,point.at);
            var box=plan.zone;
            Avoid(new Rect(ToDip(new Point(box.Left,box.Top)),ToDip(new Point(box.Right,box.Bottom))));
            plan.originalBox=await LabelProof(plan,true);
            plan.hadLabel=!plan.originalBox.IsEmpty;
            if (plan.hadLabel && expectation=="appears") plan.initial=plan.last="present";
        }
        if(!ReviewSurface(plan) || paused || editing) throw new ArgumentException("核对前窗口发生了变化。");
        return plan;
    }

    void SetReviewLocation(ReviewPlan plan)
    {
        if (card==null || plan.zone.IsEmpty) return;
        var r=plan.zone;
        card.reserve.Union(new Rect(ToDip(new Point(r.Left,r.Top)),ToDip(new Point(r.Right,r.Bottom))));
        InvalidateVisual();
    }

    async Task RunReview(Request command,UiItem item,ReviewPlan plan,string heading)
    {
        StopVerification("superseded");
        verifying=plan;
        watched=null;
        if(plan.initial==plan.expect || plan.hadLabel!=plan.disappears)
        {
            StopVerification(plan.initial==plan.expect || plan.expect=="appears"?
                "already_satisfied":"unavailable");
            inspection=plan.Export();
            return;
        }
        if(plan.clicking)
        {
            if(!shared || item.visualOnly || !item.enabled ||
               !new[] {"button","tab","checkbox","radio","split_button"}.Contains(item.kind))
            {
                StopVerification("superseded");
                throw new ArgumentException("自动单击仅适用于已允许共享鼠标且已核实的普通控件。");
            }
            // This one click is bound to the fresh UIA identity, not a remembered coordinate.
            var guided=new Request {op="click",button="left",x=(int)item.at.X,y=(int)item.at.Y,
                title=heading,text=command.text,step=1,total=1};
            actionTarget=item;
            try
            {
                observed=plan.window;
                await Execute(guided);
                completed=1;
            }
            catch
            {
                StopVerification("superseded");
                throw;
            }
            finally { actionTarget=null; }
        }
        if(!ReviewOwnerAfterAction(plan))
        {
            StopVerification("window_changed");
            inspection=plan.Export();
            return;
        }
        phase="checking";
        if(plan.clicked) ShowChecking(plan);
        else
        {
            ShowInspection(item,heading,command.text,true);
            SetReviewLocation(plan);
        }
        RefreshPanel();
        plan.clock.Start();
        plan.armed=true;
        if (plan.passive)
        {
            inspection=new {state="shown",shown=true,source=item.source,verification=plan.Export()};
            return;
        }
        // A status request or a pending result never authorizes another action.
        while (plan.active)
        {
            CheckStop();
            await Task.Delay(90);
        }
        CheckStop();
        inspection=plan.Export();
        if(command.cue!="quick" && plan.outcome!="window_changed" && plan.outcome!="superseded" && !plan.passive)
            await Task.Delay(plan.outcome=="verified"?1700:1200);
    }

    void ShowChecking(ReviewPlan r)
    {
        if(r.checking) return;
        r.checking=true;
        if(r.disappears)
        {
            DismissInspection();
            Flash("正在核对面板是否收起。");
            return;
        }
        string note=r.label!="" ? "看看“"+r.label+"”是否出现。" :
            "看看“"+ShortControl(r.target)+"”的状态有没有改变。";
        ShowInspection(r.point,"正在核对",note,false);
        SetReviewLocation(r);
    }

    async Task CheckPeer(ReviewPlan r,UiItem observed)
    {
        if(r.peers.Count==0) return;
        UiItem active=observed.band==null?null:r.peers.FirstOrDefault(i=>i==observed.underlined);
        if(observed.band==null)foreach(var option in r.peers)
        {
            if (verifying!=r || paused || !ReviewSurface(r)) return;
            var item=await ReadBoundControl(option,r.window);
            if (item!=null && IsActiveItem(item.state)) {active=item;break;}
        }
        if(verifying!=r || paused || !ReviewSurface(r)) return;
        var id=active==null?"":active.identity;
        if(id==r.previousPeer && id!="") r.wrongStable++;
        else {r.previousPeer=id;r.wrongStable=id==""?0:1;}
        if(active==null) { r.wrongActive=false; r.corrected="";return; }
        if(r.wrongStable<2 || id==r.corrected) return;
        r.wrongCount++;
        r.lastWrong=ShortControl(active);
        r.wrongActive=true;
        r.checking=false;
        r.corrected=id;
        r.observedChange=true;
        if(r.wrongCount>2) return;
        ShowInspection(r.point,"看看这里","现在选中的是“"+ShortControl(active)+"”。这一步要找的是“"+
            ShortControl(r.target)+"”。",false);
        SetReviewLocation(r);
    }

    bool readingProof;
    // Called by the dock timer. Only one sample may be in flight across pause, stop and re-pin.
    async void WatchReview()
    {
        var r=verifying;
        if(r==null || !r.active || !r.armed) return;
        if (paused || editing)
        {
            r.clock.Stop();
            r.consecutive=r.wrongStable=r.stateReads=0;
            return;
        }
        if (!ReviewOwnerAfterAction(r)) { StopVerification("window_changed"); return; }
        if (!r.clock.IsRunning) r.clock.Start();
        if (r.clock.ElapsedMilliseconds>=r.waitLimit)
        {
            StopVerification(r.wrongActive?"wrong_target":r.observedChange?"unconfirmed":"timeout");
            return;
        }
        if (readingProof || r.clock.ElapsedMilliseconds<r.nextSample) return;
        readingProof=true;
        var version=resumeSerial;
        try
        {
            var tick=r.clock.ElapsedMilliseconds;
            r.samples++;
            bool semantic=true, visual=true;
            if (r.expect!="appears")
            {
                var now=await ReadBoundControl(r.target,r.window,true);
                if(verifying!=r || paused || version!=resumeSerial) return;
                if(now==null)
                {
                    r.last="unavailable";
                    r.consecutive=r.stateReads=0;
                    if(++r.missing>=3) StopVerification("stale");
                    return;
                }
                r.missing=0;
                r.rebound|=now.identity!=r.target.identity;
                if(r.lastIdentity!=now.identity) r.consecutive=r.stateReads=0;
                r.lastIdentity=now.identity;
                r.last=StateOf(now,r.expect);
                semantic=r.last==r.expect;
                r.stateReads=semantic?r.stateReads+1:0;
                r.observedChange|=r.last!=r.initial;
                if (!semantic) await CheckPeer(r,now);
                else {r.wrongActive=false;r.corrected="";r.wrongStable=0;}
            }
            if(verifying!=r || paused || version!=resumeSerial) return;
            if(r.iconBaseline!=null && semantic)
            {
                DismissInspection();
                bool marker=await SelectionProof(r,false);
                if(verifying!=r || paused || version!=resumeSerial) return;
                r.iconChanged=marker;
                if(!marker)
                {
                    r.consecutive=0;
                    r.nextSample=tick+230;
                    return;
                }
                r.observedChange=true;
            }
            else if(!semantic) r.iconChanged=null;
            if (r.label!="" && semantic)
            {
                if(r.expect!="appears") ShowChecking(r);
                var box=await LabelProof(r,false);
                if(verifying!=r || paused || version!=resumeSerial) return;
                visual=!box.IsEmpty;
                // OCR work is asynchronous. The user may have switched away from
                // the requested control while the second frame was being read.
                if (visual && r.expect!="appears" && r.consecutive>0)
                {
                    var confirmed=await ReadBoundControl(r.target,r.window,true);
                    if(verifying!=r || paused || version!=resumeSerial) return;
                    r.last=StateOf(confirmed,r.expect);
                    semantic=r.last==r.expect && confirmed!=null && confirmed.identity==r.lastIdentity;
                    if(!semantic) r.stateReads=0;
                }
                if(visual && !r.lastBox.IsEmpty &&
                    (Math.Abs(r.lastBox.X-box.X)>6 || Math.Abs(r.lastBox.Y-box.Y)>6)) r.consecutive=0;
                r.lastBox=box;
                r.lastLabel=visual;
                if (r.expect=="appears") r.last=visual?"present":"absent";
                r.observedChange|=visual;
            }
            else if (!semantic) r.lastLabel=false;
            if (verifying!=r || paused || version!=resumeSerial) return;
            if (!ReviewSurface(r))
            {
                if (!ReviewOwnerAfterAction(r)) StopVerification("window_changed");
                return;
            }
            r.failures=0;
            r.nextSample=tick+(r.label!="" && !semantic?170:r.label!=""?330:170);
            if(!semantic || !visual) {r.consecutive=0;return;}
            if(r.consecutive==0) r.firstMatch=tick;
            r.consecutive++;
            r.longest=Math.Max(r.consecutive,r.longest);
            if (r.consecutive>=2 && tick-r.firstMatch>=180 &&
                r.clock.ElapsedMilliseconds<r.waitLimit) StopVerification("verified");
        }
        catch (Exception)
        {
            if (verifying==r && !paused && version==resumeSerial && ++r.failures>=3) StopVerification("unavailable");
            r.consecutive=0;
        }
        finally {readingProof=false;}
    }
}
