// Foreground-only semantic inspection. Never invoke a provider action or read a field value.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Linq;
using System.Text.RegularExpressions;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Automation;

partial class Guide
{
    sealed class UiItem
    {
        internal string label, kind, key, state, identity, token, source = "uia";
        internal string group = "", glyph = "", ink = "", location = "";
        internal string anchor = "";
        internal TabBand band;
        internal UiItem underlined;
        internal bool visualOnly, suppressedCaption, iconStrip, selectionHint;
        internal AutomationElement element;
        internal bool enabled;
        internal Rect box;
        internal Point at;
        internal object Export()
        {
            return new { reference = token, name = label, role = kind, enabled = visualOnly?(bool?)null:enabled, state = state,
                shortcut = key, source = source, visual = glyph == "" ? null : glyph,
                shape_hint = glyph == "" ? null : VisualName(glyph),
                location = location, auto_goal = AutoGoal(this), grouped=iconStrip, state_hint=selectionHint,
                x = (int)at.X, y = (int)at.Y,
                bounds = new [] {(int)box.Left, (int)box.Top, (int)Math.Ceiling(box.Right), (int)Math.Ceiling(box.Bottom)} };
        }
        internal bool Same(UiItem other)
        {
            return other != null && identity == other.identity && anchor==other.anchor && kind == other.kind && state == other.state &&
                   iconStrip==other.iconStrip && (!iconStrip || (group==other.group && selectionHint==other.selectionHint)) &&
                   (!visualOnly || (other.visualOnly && SameInk(ink,other.ink))) &&
                   enabled == other.enabled && label == other.label && source == other.source && box == other.box;
        }
    }

    sealed class UiResult
    {
        internal UiItem hit;
        internal readonly List<UiItem> items = new List<UiItem>();
        internal readonly List<UiItem> unnamed = new List<UiItem>();
        internal readonly List<UiItem> captions = new List<UiItem>();
        internal bool blocked, partial;
        internal bool inTools;
        internal Rect nearBounds = Rect.Empty;
        internal string appName;
    }

    string askKey = "", askPrompt = "", pinnedPrompt = "", pinTitle = "", boundTitle = "";
    long askSerial, inspectionId, boundTime, boundSerial;
    Surface pinWindow, boundWindow;
    Point pinPoint;
    object inspection;
    Task readingInterface;
    Card inspectionCard;
    UiItem watched;
    Task checkingCard;
    long nextCardCheck,cardExpiry;
    Surface presentation;
    string presentationTitle;
    void DismissInspection()
    {
        visible=false;
        watched=null;
        InvalidateVisual();
    }
    async void WatchInspection()
    {
        if (inspectionCard==null || card!=inspectionCard || !visible) return;
        if (!presentation.Matches(presentation.window,false) || WindowCaption(presentation.window)!=presentationTitle ||
            (askKey!="" && !editing && !paused && (InspectionWindow()!=presentation.window ||
             sessionClock.ElapsedMilliseconds>cardExpiry)))
        {
            DismissInspection();
            return;
        }
        PT p;
        if (!GetCursorPos(out p)) return;
        bool underMouse=(new Point(p.x,p.y)-Physical(tip)).Length<18;
        if (physical!=underMouse) { physical=underMouse; InvalidateVisual(); }
        if (verifying!=null || watched==null || paused || editing || busy || sessionClock.ElapsedMilliseconds<nextCardCheck ||
            (checkingCard!=null && !checkingCard.IsCompleted)) return;
        var previous=watched;
        var owner=presentation;
        nextCardCheck=sessionClock.ElapsedMilliseconds+750;
        var task=Task.Run(()=>RefreshItem(previous,owner));
        checkingCard=task;
        UiItem current=null;
        try { current=await task; } catch (Exception) { }
        if (!locked || stopped || !visible || previous!=watched || card!=inspectionCard || paused || busy ||
            editing || !owner.Matches(InspectionWindow(),false)) return;
        if (!previous.Same(current))
        {
            bool enabled=current!=null && current.identity==previous.identity && current.label==previous.label &&
                current.enabled && !previous.enabled;
            DismissInspection();
            Flash(enabled?"刚才的控件现在可以用了。":"界面已变化。需要讲解时请重新指一下。");
        }
    }
    readonly Dictionary<string, UiItem> uiTargets = new Dictionary<string, UiItem>();
    void ClearInspector()
    {
        askKey = askPrompt = pinnedPrompt = pinTitle = boundTitle = "";
        askSerial = 0;
        inspection = null;
        inspectionCard = null;
        watched=null;
        verifying=null;
        latestReview=null;
        actionTarget=null;
        uiTargets.Clear();
    }
    bool IsOwnWindow(IntPtr h)
    {
        uint pid;
        GetWindowThreadProcessId(h, out pid);
        return h == IntPtr.Zero || h == H(bar) || h == H(layer) || pid == Process.GetCurrentProcess().Id;
    }
    void PinQuestion()
    {
        if (!locked || stopped || editing || paused || busy || shared || !DesktopReady()) return;
        try
        {
            var fg = InspectionWindow();
            var point = Pos();
            Validate(point);
            if (IsOwnWindow(fg) || Target(point) != fg)
            {
                Flash("先切回要问的软件，再把鼠标放在控件上。");
                return;
            }
            pinWindow = new Surface(fg);
            StopVerification("superseded");
            latestReview=null;
            pinTitle = WindowCaption(fg);
            pinPoint = point;
            pinnedPrompt = askPrompt;
            askPrompt = "";
            uiTargets.Clear();
            visible = false;
            InvalidateVisual();
            askSerial++;
            Flash("已记住位置，可以移开鼠标。");
        }
        catch { Flash("请在主屏上指向当前软件中的控件。"); }
    }

    // Do not serialize window captions, internal automation IDs, paths, field contents or free text.
    static string SafeUiName(string value)
    {
        if (String.IsNullOrWhiteSpace(value)) return "";
        var name = value.Trim().Replace("&&", "\u0001").Replace("&", "").Replace("\u0001","&");
        if (name.Length > 42 || name.Any(c => Char.IsControl(c) || (c >= 0x202A && c <= 0x202E) ||
                (c >= 0x2066 && c <= 0x2069)) ||
            Regex.IsMatch(name, @"[\\/@<>]|\d{6}|(?i:secret|password|token=|验证码|口令|密钥|密码|https?:|www\.)") ||
            Regex.IsMatch(name, @"\.[a-zA-Z0-9]{2,6}(?:\s|$|[,，])")) return "";
        return name;
    }

    static string UiRole(ControlType t)
    {
        if (t == ControlType.Button) return "button";
        if (t == ControlType.SplitButton) return "split_button";
        if (t == ControlType.CheckBox) return "checkbox";
        if (t == ControlType.RadioButton) return "radio";
        if (t == ControlType.TabItem) return "tab";
        if (t == ControlType.MenuItem) return "menu_item";
        if (t == ControlType.ComboBox) return "combo_box";
        if (t == ControlType.Slider) return "slider";
        if (t == ControlType.Spinner) return "spinner";
        if (t == ControlType.ScrollBar) return "scrollbar";
        if (t == ControlType.Hyperlink) return "link";
        if (t == ControlType.ProgressBar) return "progress";
        return "";
    }
    static bool PrivateUi(AutomationElement el,bool cached=false)
    {
        var info=cached ? el.Cached : el.Current;
        var t = info.ControlType;
        return info.IsPassword || t == ControlType.Edit || t == ControlType.Document ||
            (t==ControlType.Pane && info.ClassName=="Edit") ||
            t == ControlType.ListItem || t == ControlType.DataItem || t == ControlType.TreeItem ||
            t == ControlType.DataGrid || t == ControlType.Table;
    }
    static bool IsStrip(ControlType t)
    {
        return t==ControlType.ToolBar || t==ControlType.MenuBar || t==ControlType.Menu || t==ControlType.Tab;
    }
    static bool StructuralDocument(AutomationElement el,bool cached=false)
    {
        // Electron and web views can wrap the whole toolbar in a Document. A document
        // itself never supplies a label. Only explicitly grouped controls can be returned.
        var info=cached ? el.Cached : el.Current;
        return info.ControlType==ControlType.Document && !info.IsPassword && info.ClassName!="Edit";
    }
    static string UiIdentity(AutomationElement el)
    {
        return String.Join(".",el.GetRuntimeId());
    }
    static bool HasEditBox(AutomationElement field)
    {
        if (field==null) return false;
        var kind=field.Current.ControlType;
        return kind==ControlType.Edit || (kind==ControlType.Document && field.Current.ClassName=="Edit");
    }
    static string LocationInWindow(Point p, Surface window)
    {
        var r=window.rect;
        double x=(p.X-r.x)/Math.Max(1,r.right-r.x);
        double y=(p.Y-r.y)/Math.Max(1,r.bottom-r.y);
        string a=y<.25?"top":y>.75?"bottom":"";
        string b=x<.25?"left":x>.75?"right":"";
        if(a=="") return b==""?"center":b;
        return b==""?a:a+"_"+b;
    }
    UiItem DescribeUi(AutomationElement el, Surface window,bool grouped=false)
    {
        var info = el.Current;
        string role = grouped?"button":UiRole(info.ControlType);
        // Only a short visible caption immediately preceding an edit. Never ask for the edit's
        // Name, Value, TextPattern, selection, or the contents of a document or list item.
        if ((info.ControlType==ControlType.Text || (info.ControlType==ControlType.Pane && info.ClassName=="Static"))
            && !info.IsPassword && !info.IsOffscreen)
        {
            var labelBox=info.BoundingRectangle;
            if (labelBox.IsEmpty || labelBox.Width>280*scale || labelBox.Height>56*scale) return null;
            var field=TreeWalker.ControlViewWalker.GetNextSibling(el);
            if (!HasEditBox(field))
            {
                // A Win32 static and edit can live in different accessibility subtrees.
                var near=new Point(labelBox.Right+6*scale,labelBox.Top+labelBox.Height/2);
                if (Target(near)!=window.window) return null;
                field=AutomationElement.FromPoint(near);
            }
            if (!HasEditBox(field) || field.Current.IsPassword ||
                field.Current.IsOffscreen || field.Current.ProcessId!=info.ProcessId) return null;
            var caption=SafeUiName(info.Name);
            var fieldBox=field.Current.BoundingRectangle;
            if (caption.Length>18 || !(caption.EndsWith(":") || caption.EndsWith("：")) ||
                fieldBox.IsEmpty || labelBox.IsEmpty || fieldBox.Left<labelBox.Left ||
                Math.Abs(fieldBox.Top-labelBox.Top)>Math.Max(labelBox.Height,fieldBox.Height)) return null;
            role="field_label";
        }
        if (role == "" || info.IsPassword || info.IsOffscreen) return null;
        var box = info.BoundingRectangle;
        if (box.IsEmpty || box.Width < 3 || box.Height < 3 || box.Left < 0 || box.Top < 0 ||
                box.Right > sw || box.Bottom > sh || box.Left < window.rect.x - 1 || box.Top < window.rect.y - 1 ||
                box.Right > window.rect.right + 1 || box.Bottom > window.rect.bottom + 1) return null;
        var point = new Point(Math.Floor(box.Left + box.Width/2), Math.Floor(box.Top + box.Height/2));
        if ((role=="checkbox" || role=="radio") && box.Width>2*box.Height)
            point.X=Math.Floor(box.Left+Math.Min(box.Height*.5, 9*scale));
        if (role=="field_label") point.X=Math.Floor(box.Left+Math.Min(box.Width*.5,24*scale));
        if (Target(point) != window.window) return null;
        string state = "";
        var toggle = el.GetCurrentPropertyValue(TogglePattern.ToggleStateProperty, true);
        if (toggle is ToggleState) state = ((ToggleState)toggle).ToString().ToLowerInvariant();
        else
        {
            var selected = el.GetCurrentPropertyValue(SelectionItemPattern.IsSelectedProperty,true);
            if (selected is bool) state = (bool)selected ? "selected" : "not_selected";
        }
        var expand = el.GetCurrentPropertyValue(ExpandCollapsePattern.ExpandCollapseStateProperty,true);
        if (expand is ExpandCollapseState && (ExpandCollapseState)expand != ExpandCollapseState.LeafNode)
            state = ((ExpandCollapseState)expand).ToString().ToLowerInvariant();
        var key = info.AcceleratorKey;
        if (String.IsNullOrEmpty(key)) key = info.AccessKey;
        if (key == null || !Regex.IsMatch(key, @"\A(?:Ctrl\+|Alt\+|Shift\+)*(?:[A-Z0-9]|F[1-9][0-9]?|Esc|Enter|Space|Tab)\z", RegexOptions.IgnoreCase))
            key = "";
        string captionName = info.Name ?? "";
        var chord = Regex.Match(captionName, @"\s+[(（]((?:(?:Ctrl|Alt|Shift)\+)+[A-Z0-9]+(?: [A-Z0-9]+)?)[)）](?:\s+\[Alt\].*)?$", RegexOptions.IgnoreCase);
        if (chord.Success)
        {
            if (key=="") key=chord.Groups[1].Value;
            captionName=captionName.Substring(0,chord.Index);
        }
        var group=role=="tab" || role=="radio" || role=="button" || role=="checkbox" ?
            TreeWalker.ControlViewWalker.GetParent(el) : null;
        string safeCaption=SafeUiName(captionName);
        return new UiItem { element=el,kind = role, enabled = info.IsEnabled, box = box, at = point, iconStrip=grouped,
            location=LocationInWindow(point,window),
            suppressedCaption=safeCaption=="" && !String.IsNullOrWhiteSpace(captionName),
            identity = UiIdentity(el), group=group==null?"":UiIdentity(group), label=safeCaption, key=key, state=state };
    }
    // One provider round trip per node for non-content properties. Never
    // prefetch Name, HelpText, Value, TextPattern or descendants of a field.
    static CacheRequest StructureOnly()
    {
        var cache=new CacheRequest {TreeScope=TreeScope.Element};
        cache.Add(AutomationElement.ControlTypeProperty);
        cache.Add(AutomationElement.IsPasswordProperty);
        cache.Add(AutomationElement.IsOffscreenProperty);
        cache.Add(AutomationElement.ClassNameProperty);
        cache.Add(AutomationElement.BoundingRectangleProperty);
        cache.Add(AutomationElement.IsInvokePatternAvailableProperty);
        return cache;
    }

    sealed class UiBranch
    {
        public AutomationElement node;
        public bool document, strip;
        public UiBranch(AutomationElement el,bool doc,bool bar) {node=el; document=doc; strip=bar;}
    }
    UiResult ScanUi(Surface window, Point? point, bool context, bool discover=false)
    {
        var result = new UiResult();
        var clock = Stopwatch.StartNew();
        using (var process = Process.GetProcessById((int)window.pid))
            result.appName = SafeUiName(process.ProcessName);
        var walk = TreeWalker.ControlViewWalker;
        bool documentHit=false;
        if (point.HasValue)
        {
            var node = AutomationElement.FromPoint(point.Value);
            for (int i=0; i<32 && node != null; i++,node=walk.GetParent(node))
            {
                if (StructuralDocument(node))
                {
                    documentHit=true;
                    if (!result.inTools) result.hit=null;
                    break;
                }
                if (PrivateUi(node)) { result.blocked=true; return result; }
                if (node.Current.ControlType == ControlType.Window) break;
                if (IsStrip(node.Current.ControlType))
                {
                    result.inTools=true;
                    if(result.nearBounds.IsEmpty) result.nearBounds=node.Current.BoundingRectangle;
                }
                if (result.hit == null)
                {
                    var row=DescribeUi(node,window) ?? GlyphButton(node,window);
                    if (row!=null && row.box.Contains(point.Value)) result.hit = row;
                }
                if (node.Current.NativeWindowHandle == (int)window.window) break;
            }
        }
        var possible=new List<UiItem>();
        if (context || result.hit == null)
        {
            var root = AutomationElement.FromHandle(window.window);
            var cache=discover ? StructureOnly() : null;
            var queue=new Queue<UiBranch>();
            queue.Enqueue(new UiBranch(root,false,false));
            int count=0;
            while (queue.Count>0 && count<240 && clock.ElapsedMilliseconds<950)
            {
                var branch=queue.Dequeue();
                var parent=branch.node;
                var icons=new List<IconPart>();
                for (var elem=discover ? walk.GetFirstChild(parent,cache) : walk.GetFirstChild(parent);
                    elem!=null;elem=discover ? walk.GetNextSibling(elem,cache) : walk.GetNextSibling(elem))
                {
                    if (++count>240 || clock.ElapsedMilliseconds>950) { result.partial=true; break; }
                    try
                    {
                        var metadata=discover ? elem.Cached : elem.Current;
                        bool container=StructuralDocument(elem,discover);
                        if ((!container && PrivateUi(elem,discover)) || metadata.IsOffscreen) continue;
                        var t=metadata.ControlType;
                        bool doc=branch.document || container;
                        bool strip=!container && (branch.strip || IsStrip(t));
                        if(!doc && (discover || point.HasValue) && t==ControlType.Group &&
                            result.unnamed.Count<72)
                        {
                            var empty=GlyphButton(elem,window,discover);
                            if(empty!=null)
                            {
                                if(discover)
                                {
                                    if(CompactGlyph(empty.box,window))result.unnamed.Add(empty);
                                    else if(result.captions.Count<32)result.captions.Add(empty);
                                }
                                if(point.HasValue && result.hit==null && empty.box.Contains(point.Value))
                                    possible.Add(empty);
                                continue;
                            }
                        }
                        if(!strip && !container && (doc || t==ControlType.Group || t==ControlType.Custom))
                        {
                            var candidate=IconCandidate(elem,window,discover);
                            if(candidate!=null) {icons.Add(candidate);continue;}
                        }
                        bool describe=!(doc && !strip) && (UiRole(t)!="" || !discover);
                        var row=describe ? DescribeUi(elem,window) : null;
                        if (row != null)
                        {
                            if (context && row.label!="") result.items.Add(row);
                            else if(discover && !doc && row.kind=="button" && row.label=="" &&
                                !row.suppressedCaption && CompactGlyph(row.box,window) && result.unnamed.Count<72)
                                result.unnamed.Add(row);
                            // Some providers return the parent at a disabled button or title-bar edge.
                            if (point.HasValue && row.box.Contains(point.Value) && result.hit==null &&
                                (strip || (!doc && !documentHit && !row.enabled)))
                                possible.Add(row);
                        }
                        else
                        {
                            if (t!=ControlType.Text && t!=ControlType.Image && t!=ControlType.List &&
                                t!=ControlType.Tree && t!=ControlType.TitleBar && t!=ControlType.Hyperlink &&
                                t!=ControlType.StatusBar && (!doc || UiRole(t)==""))
                                queue.Enqueue(new UiBranch(elem,doc,strip));
                        }
                    }
                    catch (ElementNotAvailableException) { result.partial=true; }
                }
                foreach(var row in GroupedIcons(icons,window))
                {
                    if(context && row.label!="") result.items.Add(row);
                    if (point.HasValue && result.hit==null && row.box.Contains(point.Value)) possible.Add(row);
                }
            }
            result.partial |= queue.Count>0;
        }
        if(result.hit==null && possible.Count==1) result.hit=possible[0];
        if(documentHit && result.hit==null && !result.inTools)
        {
            result.blocked=true;
            result.items.Clear();
            return result;
        }
        if (result.hit!=null)
        {
            result.hit.at=point.Value;
            result.items.RemoveAll(it=>it.identity==result.hit.identity || it.box==result.hit.box);
            result.items.Sort((a,b)=>(a.at-point.Value).Length.CompareTo((b.at-point.Value).Length));
        }
        return result;
    }

    static bool SameInk(string a,string b)
    {
        if (String.IsNullOrEmpty(a) || a.Length!=b.Length) return false;
        int diff=0;
        for(int i=0;i<a.Length;i++) if(a[i]!=b[i]) diff++;
        return diff*100<=a.Length*7;
    }
    void ShowInspection(UiItem item,string title,string text,bool remember)
    {
        var origin=ToDip(item.at);
        area=Rect.Empty;
        var box=new Rect(ToDip(item.box.TopLeft),ToDip(item.box.BottomRight));
        box.Inflate(6,6);
        Avoid(box);
        tip=origin;
        visible=true;
        right=physical=hiddenBySwitch=false;
        reveal=1;
        var message=new Card(tip,title,text,"","pointer",0,0);
        if(item.source=="proof" && box.Bottom<tall-48)
        {
            message.focusFrame=box;
            message.focusFrame.Inflate(-2,-2);
        }
        if(item.band!=null)
        {
            message.focusFrame=box;
            message.focusFrame.Inflate(-3,-3);
            var band=item.band.region;
            box=new Rect(ToDip(new Point(band.Left,band.Top)),ToDip(new Point(band.Right,band.Bottom)));
            box.Inflate(6,8);
        }
        inspectionCard=message;
        watched=askKey!="" && item.source=="uia" && item.element!=null?item:null;
        nextCardCheck=sessionClock.ElapsedMilliseconds+900;
        cardExpiry=sessionClock.ElapsedMilliseconds+(remember?18000:40000);
        presentation=front;
        presentationTitle=WindowCaption(front.window);
        physical=(Pos()-item.at).Length<18;
        message.reserve=box;
        if (remember) AddCard(message);
        else { card=message; reviewIndex=-1; answer=null; InvalidateVisual(); }
    }

    async Task InspectInterface(Request r)
    {
        bool reply=r.op!="ui_probe", pinned=!reply && r.value=="pinned";
        if (r.op=="ui_act" && !shared)
            throw new ArgumentException("真实单击需要明确授权并使用共享鼠标。");
        if (quietTest || (shared && r.op!="ui_probe" && r.op!="ui_act") || editing || paused || practicing || !DesktopReady())
            throw new ArgumentException("请使用正在运行的独立指针，并让目标软件保持前台。");
        UiItem old=null;
        var fg=InspectionWindow();
        if (IsOwnWindow(fg)) throw new ArgumentException("请先切回要问的窗口。");
        var window=new Surface(fg);
        string caption=WindowCaption(fg);
        Point? point=null;
        if (reply)
        {
            if (String.IsNullOrWhiteSpace(r.text) || r.text.Length>96 ||
                (r.title??"").Length>16 || String.IsNullOrEmpty(r.target))
                throw new ArgumentException("请使用短句和有效的控件编号。");
            if (!uiTargets.TryGetValue(r.target,out old) || sessionClock.ElapsedMilliseconds-boundTime>45000 ||
                boundSerial!=askSerial || !boundWindow.Matches(fg,false) || boundTitle!=caption)
                throw new ArgumentException("定位已过期或窗口已变化，请重新指认。");
            if(old.visualOnly && (r.op!="ui_show" || r.check!=null))
                throw new ArgumentException("仅凭图案只能指示位置，请先核对控件。");
            point=old.at;
        }
        else
        {
            StopVerification("superseded");
            latestReview=null;
            uiTargets.Clear();
            if (pinned)
            {
                if (askKey=="" || askSerial==0 || r.owner!=askSerial || !pinWindow.Matches(fg,false) || caption!=pinTitle)
                    throw new ArgumentException("请重新指向当前窗口。");
                point=pinPoint;
            }
            else if (r.value=="cursor") point=Pos();
            else if (r.value=="point") point=new Point(r.x,r.y);
            else if (r.value!="overview" && r.value!="outline") throw new ArgumentException("请指定识别范围。");
        }
        if (point.HasValue)
        {
            Validate(point.Value);
            if (Target(point.Value)!=fg) throw new ArgumentException("这里被遮挡，或不在当前窗口。");
        }
        if (readingInterface!=null && !readingInterface.IsCompleted)
            throw new ArgumentException("窗口仍在响应，请稍后再问。");
        var serial=resumeSerial;
        bool discover=!reply && r.value=="outline" && r.cue=="auto";
        var scan=Task.Run(async ()=>{
            var initial=ScanUi(window,point,!reply,discover);
            // A cold accessibility provider may initially expose only window chrome.
            // Give it one short chance to populate without slowing down normal scans.
            if(!reply && !initial.blocked && !initial.partial && initial.hit==null && initial.items.Count<=3)
            {
                await Task.Delay(270);
                if(window.Matches(InspectionWindow(),false) && WindowCaption(fg)==caption)
                    return ScanUi(window,point,true,discover);
            }
            return initial;
        });
        readingInterface=scan;
        if (await Task.WhenAny(scan,Task.Delay(2200))!=scan)
        {
            inspectionId=r.id;
            inspection=new { state="unavailable", reason="timeout" };
            return;
        }
        UiResult result;
        try { result=await scan; }
        catch (Exception)
        {
            inspectionId=r.id;
            inspection=new { state="unavailable", reason="provider" };
            return;
        }
        CheckStop();
        if (!window.Matches(InspectionWindow(),false) || WindowCaption(fg)!=caption ||
            serial!=resumeSerial || paused || editing || (point.HasValue && Target(point.Value)!=fg))
            throw new ArgumentException("当前窗口已变化，请重新指认。");
        if (!result.blocked && point.HasValue && (reply ? old.visualOnly :
            pinned || r.capture==true || r.cue=="auto" || r.cue=="pixels"))
            await SupplementUi(result,point.Value,window,reply?old.visualOnly:r.cue=="pixels",
                reply?old.source=="ocr":r.capture==true || pinned);
        if(!reply && !result.blocked && r.value=="point" && r.cue=="auto")
            await CompareIcons(result,window);
        if(!reply && !result.blocked && !point.HasValue)
        {
            // Account menus and document captions can be short names near the
            // window controls. Don't put that title strip in a model inventory.
            var bounds=window.rect;
            result.items.RemoveAll(c=> !c.iconStrip && c.kind!="tab" &&
                c.at.Y<Math.Max(0,bounds.y)+31*scale && c.at.X>bounds.x+(bounds.right-bounds.x)*.64);
            if(discover)
            {
                await DetectTabs(result.items,window);
                // Only skip visual supplementation for an explicit tab
                // question with a named group and one known active member.
                // Preserve every named control. The model still picks the target.
                bool tabs=r.shape=="tabs" && result.items.Where(i=>i.kind=="tab" && i.group!="")
                    .GroupBy(i=>i.group).Any(g=>g.Count()>=3 && g.Count(i=>i.state=="selected")==1);
                if(!tabs && r.shape!="names")
                {
                    await OutlineIcons(result,window);
                    if(r.capture==true)await CaptionButtons(result,window);
                }
                else if(result.unnamed.Count>0 || result.captions.Count>0)result.partial=true;
            }
        }
        if(reply && !result.blocked && old.band!=null && result.hit!=null &&
            result.hit.identity==old.identity && result.hit.box==old.box)
            result.hit=await ReadBoundControl(old,window);
        CheckStop();
        if (!window.Matches(InspectionWindow(),false) || WindowCaption(fg)!=caption ||
            serial!=resumeSerial || paused || editing || (point.HasValue && Target(point.Value)!=fg))
            throw new ArgumentException("界面已改变，请重新指认。");
        inspectionId=r.id;
        if (reply)
        {
            uiTargets.Remove(r.target);
            if (result.blocked || !old.Same(result.hit))
            {
                visible=false;
                InvalidateVisual();
                inspection=new { state="stale", shown=false };
                return;
            }
            front=window; returnWindow=fg;
            string heading=Regex.Replace(old.label,@"\([A-Za-z]\)[:：]?$","").TrimEnd(':','：');
            // The card measures the real font and ellipsizes long headings. A Latin
            // caption often fits even when it has more than 16 characters.
            if (heading.Length==0) heading="当前控件";
            string suffix=old.visualOnly?"待确认":!old.enabled?"暂不可用":old.state=="off"?"未勾选":old.state=="on"?"已勾选":
                old.state=="collapsed"?"已收起":old.state=="expanded"?"已展开":old.state=="selected"?"已选中":"";
            if (suffix!="" && heading.Length+suffix.Length<14) heading+=" · "+suffix;
            if(r.check!=null)
            {
                var plan=await MakeReview(r,old,window,caption);
                CheckStop();
                if (plan!=null)
                {
                    await RunReview(r,old,plan,heading);
                    return;
                }
            }
            if(r.op!="ui_show") throw new ArgumentException("请先指定核对条件。");
            ShowInspection(old,heading,r.text,true);
            if(r.cue=="quick" && askKey=="" && !shared)
            {
                // The foreground owner holds this card for the usual reading
                // interval while DSH receives the result and finishes its reply.
                phase="reading";
                virtualOnly=true;
                inspection=new {state="shown",shown=true,source=old.source,
                    hold_ms=(int)Math.Max(2900,Math.Min(4800,ReadingTime(card)*1.20))};
                return;
            }
            if (askKey=="")
            {
                // A client may call stop as soon as this operation returns.
                phase="reading";
                virtualOnly=true;
                await Animate(Math.Max(2900,Math.Min(4800,ReadingTime(card)*1.20)),null,true);
            }
            inspection=new { state="shown", shown=true, source=old.source };
            return;
        }
        if (result.blocked || (point.HasValue && (result.hit==null || result.hit.label=="")))
        {
            var status=result.blocked?"protected":"unknown";
            inspection=new { state=status, target=(object)null };
            if (pinned)
            {
                var reason=result.blocked?"这里可能含有私人内容。请指向旁边的功能按钮。":"这里没有清楚的控件名称。试试指向图标或菜单按钮。";
                front=window; returnWindow=fg;
                ShowInspection(new UiItem { at=point.Value,box=new Rect(point.Value,new Size(1,1)) },"换个位置试试",reason,false);
            }
            return;
        }
        boundWindow=window;
        boundTitle=caption;
        boundSerial=askSerial;
        boundTime=sessionClock.ElapsedMilliseconds;
        string prefix=Guid.NewGuid().ToString("N").Substring(0,12);
        if (result.hit!=null)
        {
            result.hit.location=LocationInWindow(result.hit.at,window);
            result.hit.token=prefix+"-0";
            uiTargets.Add(result.hit.token,result.hit);
        }
        var neighbors=new List<object>();
        bool outline=!point.HasValue && r.value=="outline";
        int max=point.HasValue?5:outline?80:24;
        int skip=point.HasValue ? 0 : r.offset;
        if(skip<0 || skip>216 || skip%24!=0) throw new ArgumentException("界面页码无效。");
        bool more=result.items.Count>skip+max;
        foreach(var entry in result.items.Skip(skip).Take(max))
        {
            entry.token=prefix+"-"+(neighbors.Count+1);
            uiTargets.Add(entry.token,entry);
            neighbors.Add(entry.Export());
        }
        if (pinned)
        {
            front=window; returnWindow=fg;
            var item=result.hit;
            var name=String.IsNullOrWhiteSpace(item.label)?"当前控件":item.label;
            var note=item.visualOnly?"只看到了局部图案或文字，功能还需要核实。":!item.enabled?"现在呈灰色，暂时不能用。正在看下一步怎么做。":
                item.state=="off"?"当前未勾选。正在看它的用途。":
                item.state=="on"?"当前已勾选。正在看它的用途。":"已经定位，正在整理用法。";
            ShowInspection(item,name,note,false);
        }
        inspection=new { state=point.HasValue?"identified":"overview", application=result.appName,
            target=result.hit==null?null:result.hit.Export(), controls=neighbors,
            partial=result.partial || more, page=point.HasValue?(int?)null:skip/24+1,
            next_page=!point.HasValue && !outline && more?(int?)(skip/24+2):null, question=pinned?pinnedPrompt:"" };
        pinnedPrompt="";
    }
}
