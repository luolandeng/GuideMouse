using System;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Media;
using System.Windows.Shapes;
using Microsoft.Win32;

partial class Guide
{
    // The real canvas is unknown. Both variants have opaque surfaces so that
    // contrast never depends on a CAD grid, photograph or application underneath.
    bool night, lessMotion, keyboardPanel, panelHotkey;
    bool? nightOverride;
    bool? motionOverride;
    string Ink { get { return night ? "#F5F5F7" : "#1D1D1F"; } }
    string Muted { get { return night ? "#C7C7CC" : "#56565B"; } }
    string Accent { get { return night ? "#A2C5F2" : "#235EAB"; } }
    string OnAccent { get { return night ? "#142842" : "#FFFFFF"; } }
    string PanelSurface { get { return night ? "#242426" : "#FAFAFB"; } }
    string Well { get { return night ? "#363639" : "#ECECEE"; } }
    string Signal { get { return night ? "#E7C291" : "#824605"; } }
    string Ready { get { return night ? "#A8CFB9" : "#286449"; } }
    string EdgeColor { get { return night ? "#515154" : "#DADADD"; } }
    string Danger { get { return night ? "#FF8F86" : "#C23B32"; } }

    static bool WindowsDark()
    {
        if (SystemParameters.HighContrast)
            return SystemColors.WindowColor.R < 128;
        try
        {
            object light = Registry.GetValue(
                @"HKEY_CURRENT_USER\Software\Microsoft\Windows\CurrentVersion\Themes\Personalize",
                "AppsUseLightTheme", 1);
            return light is int && (int)light == 0;
        }
        catch (System.Security.SecurityException) { return false; }
        catch (UnauthorizedAccessException) { return false; }
        catch (System.IO.IOException) { return false; }
    }

    void ConfigureAppearance(Request r, bool reset)
    {
        if (reset || r.appearance != null)
            nightOverride = r.appearance == "dark" ? true : r.appearance == "light" ? false : (bool?)null;
        if (reset || r.motion != null)
            motionOverride = r.motion == "reduced" ? true : r.motion == "standard" ? false : (bool?)null;
    }

    bool WindowsReduceMotion
    {
        get { return !SystemParameters.ClientAreaAnimation || SystemParameters.HighContrast; }
    }

    void ApplyAppearance()
    {
        night = nightOverride ?? WindowsDark();
        lessMotion = motionOverride ?? WindowsReduceMotion;
        var resources = bar.Resources;
        resources["Ink"] = B(Ink);
        resources["Muted"] = B(Muted);
        resources["Surface"] = B(PanelSurface);
        resources["Well"] = B(Well);
        resources["Accent"] = B(Accent);
        resources["OnAccent"] = B(OnAccent);
        resources["Rim"] = B(EdgeColor);
        resources["Divider"] = B(night ? "#555559" : "#CCCCCF");
        resources["Hover"] = B(night ? "#FFFFFF" : "#161618");
        resources["Danger"] = B(Danger);
        var button = Part<Button>("Theme");
        string next = night ? "切换到浅色" : "切换到深色";
        button.ToolTip = next + " · 右键跟随系统";
        AutomationProperties.SetName(button, next);
        Part<Path>("ThemeGlyph").Data = Geometry.Parse(night ?
            "M10 5 A5 5 0 1 0 10 15 A5 5 0 1 0 10 5 M10 0 V2 M10 18 V20 M0 10 H2 M18 10 H20 M3 3 L4.3 4.3 M15.7 15.7 L17 17 M3 17 L4.3 15.7 M15.7 4.3 L17 3"
            : "M10 1 A9 9 0 1 0 19 10 Q8 12 10 1 Z");
        PaintSend();
        InvalidateVisual();
    }

    void PaintSend()
    {
        bool empty = String.IsNullOrWhiteSpace(entry.Text);
        sendButton.Background = empty ? B(night ? "#4A4A4E" : "#DCDCDF") : B(Accent);
        sendButton.Foreground = B(empty ? Muted : OnAccent);
    }

    void ChangeAppearance(bool? dark)
    {
        nightOverride = dark;
        ApplyAppearance();
        RefreshPanel();
    }

    void PaintOrbit()
    {
        var orbit = Part<Path>("Orbit");
        if (totalSteps <= 1 || currentStep <= 0)
        {
            orbit.Data = null;
            return;
        }
        double ratio = Limit((double)currentStep / totalSteps, 0, 1);
        var arc = new StreamGeometry();
        using (var g = arc.Open())
        {
            double rad = Math.Min(.9999, ratio) * 2 * Math.PI;
            g.BeginFigure(new Point(21,3), false, false);
            g.ArcTo(new Point(21 + 18 * Math.Sin(rad),21 - 18 * Math.Cos(rad)),
                    new Size(18,18),0,ratio>.5,SweepDirection.Clockwise,true,false);
        }
        arc.Freeze();
        orbit.Data = arc;
        orbit.Stroke = B(Ink);
    }

    void KeyBadge(string name, TextBlock label, string key)
    {
        var cap = Part<Border>(name);
        bool alt = key.Length > 3;
        cap.Visibility = key.Length == 0 ? Visibility.Collapsed : Visibility.Visible;
        cap.Margin = new Thickness(alt ? 4 : 8,0,0,0);
        cap.Padding = new Thickness(alt ? 1 : 4,1,alt ? 1 : 4,1);
        label.FontSize = alt ? 10.5 : 12;
        label.Text = key;
    }

    void LabelControls()
    {
        AutomationProperties.SetName(pauseButton, pauseText.Text);
        AutomationProperties.SetAcceleratorKey(pauseButton,pauseKey);
        AutomationProperties.SetAcceleratorKey(Part<Button>("Stop"),stopKey);
        AutomationProperties.SetName(tempo, "播放速度 " + tempo.Content);
        AutomationProperties.SetName(foldButton,compact ? "展开控制台" : "收起控制台");
        AutomationProperties.SetItemStatus(teach,fast ? "" : "已选中");
        AutomationProperties.SetItemStatus(fastButton,fast ? "已选中" : "");
        AutomationProperties.SetItemStatus(Part<Button>("Step"),manual ? "开启" : "关闭");
        Part<StackPanel>("Grip").ToolTip = panelHotkey ?
            "拖动控制台 · Ctrl+Alt+G 暂停并进入键盘操作" : "拖动控制台";
    }

    // Do not focus the dock during ordinary mouse use: that steals the CAD
    // command line. Enable tab stops only in an explicitly activated panel.
    void TabStops(bool enabled)
    {
        keyboardPanel = enabled;
        foreach (string key in new[] {"Teach","Fast","Tempo","Pause","Stop","Fold","Send",
                                       "Theme","Repeat","Step","SelectApp"})
            Part<Button>(key).Focusable = enabled;
    }
    void EnterPanel()
    {
        if (stopped || !locked || down || waitingFor != IntPtr.Zero || (busy && AwayFromLesson())) return;
        if (GetForegroundWindow() != H(bar))
            returnWindow = GetForegroundWindow();
        if (!paused) SetPaused(true,"panel");
        if (compact) ResizeDock(false);
        if (!bar.Activate()) return;
        TabStops(true);
        if (askKey!="")
        {
            Keyboard.Focus(entry);
            return;
        }
        Keyboard.Focus(teach);
        Flash("Tab 切换控件，Esc 返回。演示保持暂停");
    }
    void PanelKey(object sender, KeyEventArgs e)
    {
        if (e.Key==Key.Tab && !keyboardPanel && editing) TabStops(true);
        if (e.Key==Key.Escape && keyboardPanel && !entry.IsKeyboardFocused)
        {
            e.Handled = true;
            LeavePanel();
            RefreshPanel();
        }
    }
}
