"""AutoCAD lesson. ActiveX prepares a blank document and reads results.
All circles are made with C, a native center click and dynamic radius entry.
"""

from __future__ import annotations

import ctypes as c
import math
import time
from ctypes import wintypes as wt
from pathlib import Path

import pythoncom
import win32api
import win32com.client as com
import win32gui as gui
import win32process


class GuiInfo(c.Structure):
    _fields_ = [
        ("size", wt.DWORD),
        ("flags", wt.DWORD),
        *[(field, wt.HWND) for field in ("active", "focus", "capture", "menu", "move", "caret")],
        ("rect", wt.RECT),
    ]


class NativeLesson:
    def __init__(self, request):
        self.request = request
        self.drawing = ""
        self.idx = 0
        self.canvas = 0
        self.session = None
        self.fields = []
        self.position = self.edit_origin = None
        self.resume_token = 0
        self.return_until = 0.0
        self.user = c.windll.user32
        try:
            self.app = com.GetActiveObject("AutoCAD.Application")
            self.owner = int(self.app.HWND)
        except pythoncom.com_error as exc:
            raise RuntimeError("未连接到 AutoCAD，请先打开它并选中一个空闲绘图窗口。") from exc
        self.thread, self.pid = win32process.GetWindowThreadProcessId(self.owner)

    def guard(self):
        """Continue only on the same drawing and surface, after any learner pause."""
        blocked_at = None
        while True:
            st = self.request("status")
            if not st["active"] or st["pointer"] != "shared" or self.session not in (None, st["session"]):
                raise RuntimeError("教学已停止或未启用系统鼠标。")
            self.session = st["session"]
            if st["paused"]:
                blocked_at = None
                time.sleep(0.045)
                continue
            active = gui.GetForegroundWindow()
            if not active or st.get("dock_active"):
                # Let Windows finish transferring focus back from the local panel.
                if blocked_at is None:
                    blocked_at = time.monotonic()
                if time.monotonic() - blocked_at > 0.55:
                    raise RuntimeError("未能回到 AutoCAD，请先核对前台窗口。")
                time.sleep(0.02)
                continue
            if win32process.GetWindowThreadProcessId(active)[1] != self.pid:
                raise RuntimeError("前台已离开 AutoCAD，已停止输入。")
            dynamic = active != self.owner
            if dynamic and not self.is_dynamic(active):
                # Some AutoCAD builds surface a short-lived owned window when the
                # edit closes. Never send it input. Wait for the real canvas.
                if blocked_at is None:
                    blocked_at = time.monotonic()
                if time.monotonic() - blocked_at < .32:
                    time.sleep(.02)
                    continue
                raise RuntimeError("检测到其他窗口，请检查 CAD 对话框。")
            if self.drawing and self.drawing.lower() not in gui.GetWindowText(self.owner).lower():
                raise RuntimeError("活动图纸已变化，已停止输入。")
            if self.canvas and (
                not gui.IsWindowVisible(self.canvas) or self.bounds != gui.GetWindowRect(self.canvas)
            ):
                raise RuntimeError("绘图区的位置或大小发生变化。")
            current = gui.GetCursorPos()
            if self.position is None or math.dist(current, self.position) <= 6:
                self.resume_token = st["resume_token"]
                return st
            # AutoCAD can restore the exact pre-edit pixel when its dynamic edit
            # closes. Accept this one position only, after Enter, on the same canvas.
            if (
                self.edit_origin is not None
                and not dynamic
                and time.monotonic() < self.return_until
                and math.dist(current, self.edit_origin) <= 2
                and self.focus() == self.canvas
            ):
                self.position = self.edit_origin
                self.edit_origin = None
                self.resume_token = st["resume_token"]
                return st
            if st["resume_token"] == self.resume_token:
                self.request("takeover")
                continue
            if dynamic:
                # Leave the edit alone. Its handle and prefix will be checked before
                # sending any further keys. The next glide starts at the new cursor.
                if self.focus() == self.canvas:
                    raise RuntimeError("原生输入框焦点已变化。")
                if self.edit_origin is None:
                    self.edit_origin = self.position
                self.position = current
                self.resume_token = st["resume_token"]
                continue
            x, y = self.position
            back = self.request(
                "cad_position",
                owner=self.owner,
                x=x,
                y=y,
                step=self.idx,
                total=getattr(self, "total_steps", 7),
                text="回到刚才的输入位置。",
                floor=self.bounds[3],
            )
            self.resume_token = back["resume_token"]

    def is_dynamic(self, hwnd):
        return (
            gui.GetAncestor(hwnd, 3) == self.owner
            and gui.GetWindowText(gui.GetAncestor(hwnd, 2)) == "CAcDynInputWndControl"
        )

    def focus(self):
        info = GuiInfo()
        info.size = c.sizeof(info)
        if not self.user.GetGUIThreadInfo(self.thread, c.byref(info)):
            raise RuntimeError("无法核对 CAD 输入焦点。")
        h = info.focus
        if not h or not gui.IsWindow(h) or win32process.GetWindowThreadProcessId(h)[1] != self.pid:
            raise RuntimeError("输入焦点已离开 AutoCAD。")
        if h != self.canvas and not (gui.GetClassName(h) == "Edit" and self.is_dynamic(h)):
            raise RuntimeError("焦点不在绘图区或动态输入框，请先核对当前命令。")
        return h

    def focused(self, field: bool, timeout=1.5):
        deadline = time.monotonic() + timeout
        while True:
            self.guard()
            h = self.focus()
            if (h != self.canvas) == field:
                return h
            if time.monotonic() > deadline:
                raise RuntimeError("动态输入框未就绪。" if field else "未返回 CAD 绘图区。")
            time.sleep(0.035)

    def edit_value(self, handle):
        if handle == self.canvas or self.focus() != handle or not self.is_dynamic(handle):
            raise RuntimeError("输入框已改变，未发送回车。")
        value = c.create_unicode_buffer(64)
        result = c.c_size_t()
        if not self.user.SendMessageTimeoutW(wt.HWND(handle), 13, 64, value, 2, 300, c.byref(result)):
            raise RuntimeError("无法核对原生输入框内容，未提交。")
        return value.value.strip()

    def key(self, code, expected, prefix=None):
        self.guard()
        if any(win32api.GetAsyncKeyState(v) & 0x8000 for v in (1, 2, 4, 16, 17, 18, 91, 92)):
            raise RuntimeError("检测到其他输入，已停止。")
        if self.focus() != expected:
            raise RuntimeError("目标输入框发生变化，已停止。")
        if prefix is not None and self.edit_value(expected) != prefix:
            raise RuntimeError("暂停前后的输入内容不一致，已取消提交。")
        # Do not dispatch a chord to an arbitrary active application. These two messages go
        # only to the CAD canvas or the verified CAD dynamic edit it just opened.
        scan = win32api.MapVirtualKey(code, 0) << 16
        if code == 13 and self.edit_origin is not None:
            self.return_until = time.monotonic() + 0.85
        gui.PostMessage(expected, 0x100, code, scan | 1)
        time.sleep(0.04)
        if gui.IsWindow(expected) and gui.GetAncestor(expected, 3) == self.owner:
            gui.PostMessage(expected, 0x101, code, scan | 0xC0000001)
        time.sleep(0.075)

    def hold(self, seconds):
        """Keep the typed number legible, including at fast playback speeds."""
        left = seconds
        while left > 0:
            st = self.guard()
            scale = st["speed"] * (1.55 if st["mode"] == "fast" else 1)
            dt = min(0.05, left / scale)
            time.sleep(dt)
            left -= dt * scale
        self.guard()

    def new_drawing(self, outer):
        st = self.guard()
        app = self.app
        if not app.Documents.Count or not app.GetAcadState().IsQuiescent:
            raise RuntimeError("请打开一个空闲的 CAD 绘图窗口。")
        old = app.ActiveDocument
        if old.GetVariable("CMDACTIVE") or old.GetVariable("SDI"):
            raise RuntimeError("请先结束当前命令，并使用多文档模式。")
        if old.GetVariable("DYNMODE") != 3 or old.GetVariable("DYNPROMPT") != 1:
            raise RuntimeError("请先启用动态输入和动态提示（DYNMODE 3，DYNPROMPT 1）。")
        template = Path(app.Preferences.Files.TemplateDwgPath) / "acadiso.dwt"
        if not template.is_file():
            raise RuntimeError("未找到公制模板 acadiso.dwt。")
        previous = {doc.Name for doc in app.Documents}
        self.initial = gui.GetCursorPos()
        self.guard()
        app.Documents.Add(str(template))
        time.sleep(0.5)
        self.doc = d = app.ActiveDocument
        self.drawing = d.Name
        if (
            self.drawing in previous
            or d.GetVariable("DWGTITLED")
            or d.ModelSpace.Count
            or d.GetVariable("CMDACTIVE")
        ):
            raise RuntimeError("尚未进入新的空白模型空间。")
        self.guard()
        point = com.VARIANT(pythoncom.VT_ARRAY | pythoncom.VT_R8, (100.0, 100.0, 0.0))
        app.ZoomCenter(point, outer * 4.0)
        time.sleep(0.4)
        self.view = self.viewport()
        x, y, scale = self.view
        self.canvas = gui.WindowFromPoint((x, y))
        self.bounds = gui.GetWindowRect(self.canvas)
        if (
            gui.GetAncestor(self.canvas, 2) != self.owner
            or not gui.GetClassName(self.canvas).startswith("Afx:")
            or not (0 <= x - outer * scale < x + outer * scale < st["width"])
            or not (0 <= y - outer * scale < y + outer * scale < st["height"])
        ):
            raise RuntimeError("请将 AutoCAD 的绘图区完整放在主屏。")
        self.guard()

    def viewport(self):
        width, height = map(int, self.doc.GetVariable("SCREENSIZE"))
        mdi = gui.FindWindowEx(self.owner, 0, "MDIClient", None)
        if not mdi or gui.GetClientRect(mdi)[2:] != (width, height):
            raise RuntimeError("未识别到单一模型视口。")
        left, top = gui.ClientToScreen(mdi, (0, 0))
        return left + width // 2, top + height // 2, height / self.doc.GetVariable("VIEWSIZE")

    def stage(self, kind, x, y, title, body, keys=""):
        self.focused(False)
        self.idx += 1
        state = self.request(
            "cad_" + kind,
            owner=self.owner,
            x=x,
            y=y,
            step=self.idx,
            total=7,
            text=body,
            title=title,
            keys=keys,
            floor=self.bounds[3],
            x2=round(self.view[2] * self.outer) if kind == "finish" else 0,
        )
        self.edit_origin = None
        self.return_until = 0.0
        self.position = (x, y) if kind != "finish" else None
        self.resume_token = state["resume_token"]
        self.guard()

    def draw(self, outer, inner):
        self.outer = outer
        self.new_drawing(outer)
        x, y, scale = self.view
        distance = round(outer * scale)
        results = []
        for i, r in enumerate((outer, inner)):
            self.guard()
            if (
                self.doc.ModelSpace.Count != i
                or self.doc.GetVariable("CMDACTIVE")
                or self.viewport() != self.view
            ):
                raise RuntimeError("模型或视口已变化，已停止。")
            self.stage(
                "start",
                x + round(distance * (0.57 if i else -0.65)),
                y - round(distance * 0.42),
                "画内圆" if i else "画外圆",
                "再输入 C，按回车画第二个圆。" if i else "输入 C，按回车启动圆命令。",
                "C   ↵",
            )
            self.key(67, self.canvas)
            command = self.focused(True)
            self.hold(0.36)
            if self.edit_value(command).upper() not in {"C", "CIRCLE"}:
                raise RuntimeError("输入内容不是圆命令，未发送回车。")
            self.key(13, command)
            self.hold(0.28)
            self.stage(
                "center",
                x,
                y,
                "对准原圆心" if i else "指定圆心",
                "回到刚才的圆心单击，让两个圆同心。" if i else "单击定下圆心，然后松开左键。",
            )
            end = x + max(32, round(r * scale * 0.84))
            self.stage(
                "preview",
                end,
                y,
                "内圆半径" if i else "外圆半径",
                f"输入 {r}，按回车确定内圆大小。" if i else f"向右移动看预览。输入 {r}，按回车。",
                f"{r}   ↵",
            )
            if math.dist(gui.GetCursorPos(), (end, y)) > 4:
                raise RuntimeError("系统指针已被接管。")
            target = self.canvas
            for index, ch in enumerate(str(r)):
                self.key(ord(ch), target, str(r)[:index] if index else None)
                self.hold(0.105)
                target = self.focused(True)
            if self.edit_value(target) != str(r):
                raise RuntimeError("半径输入框与目标数值不符，未发送回车。")
            self.hold(1.05)
            if self.edit_value(target) != str(r):
                raise RuntimeError("半径输入框已改变，未发送回车。")
            self.key(13, target, str(r))
            self.fields.append(r)
            self.hold(0.36)
            self.focused(False)
            if self.doc.GetVariable("CMDACTIVE") or self.doc.ModelSpace.Count != i + 1:
                raise RuntimeError("圆命令尚未完成。")
            obj = self.doc.ModelSpace.Item(i)
            if obj.ObjectName != "AcDbCircle" or not math.isclose(obj.Radius, r):
                raise RuntimeError("圆的半径与目标值不符。")
            results.append(dict(handle=obj.Handle, center=list(obj.Center), radius=obj.Radius))
        if math.dist(results[0]["center"], results[1]["center"]) > 1e-6:
            raise RuntimeError("实测圆心有偏差，请核对捕捉设置。")
        self.stage("finish", x, y, "检查结果", f"两个圆的圆心重合，半径分别是 {outer} 和 {inner}。")
        px, py = self.initial
        reason = "outside-primary"
        if 0 <= px < self.user.GetSystemMetrics(0) and 0 <= py < self.user.GetSystemMetrics(1):
            pos = self.request("cad_restore", owner=self.owner, x=px, y=py, x2=x, y2=y)
            reason = pos["restore_result"]
        return dict(
            document=self.drawing,
            entities=results,
            verified_fields=self.fields,
            restored=gui.GetCursorPos() == self.initial,
            restore_reason=reason,
            units=self.doc.GetVariable("INSUNITS"),
        )


def run(request, outer=40, inner=20):
    if type(inner) is not int or type(outer) is not int or not 1 <= inner < outer <= 9999:
        raise ValueError("请使用 1 到 9999 之间的整数半径，内圆小于外圆。")
    pythoncom.CoInitialize()
    u = c.windll.user32
    u.SetThreadDpiAwarenessContext.restype = c.c_void_p
    previous = u.SetThreadDpiAwarenessContext(c.c_void_p(-4))
    try:
        lesson = NativeLesson(request)
        try:
            return lesson.draw(outer, inner)
        except Exception as exc:
            raise RuntimeError(
                f"{exc} 后续输入已取消。请检查{lesson.drawing or '当前窗口'}，不要自动重试。"
            ) from exc
    finally:
        if previous:
            u.SetThreadDpiAwarenessContext(c.c_void_p(previous))
        pythoncom.CoUninitialize()
