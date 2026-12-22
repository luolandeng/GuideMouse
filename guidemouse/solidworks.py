"""Two real circles in a new SOLIDWORKS part. A separate opt-in path teaches the setup steps.
The COM model is read-only here. Editing goes through visible mouse and keyboard actions.
"""

from __future__ import annotations

import ctypes
import math
import time

import pythoncom
import win32gui as gui
import win32process
from win32com.client import dynamic

ARC_IID = "{83A33DC3-27C5-11CE-BFD4-00400513BB57}"


def read(obj, name, *args):
    """SW Automation has both properties and parameterless methods across typelibs."""
    value = getattr(obj, name)
    if args or callable(value) and not hasattr(value, "_oleobj_"):
        return value(*args)
    return value


def inspect_arc(segment):
    if read(segment, "ConstructionGeometry"):
        raise RuntimeError("识别到构造线，请核对绘图选项。")
    try:
        radius = float(read(segment, "GetRadius"))
        center = read(segment, "GetCenterPoint2")
    except (AttributeError, pythoncom.com_error):
        arc = dynamic.Dispatch(
            segment._oleobj_.QueryInterface(pythoncom.MakeIID(ARC_IID), pythoncom.IID_IDispatch)
        )
        radius = float(read(arc, "GetRadius"))
        center = read(arc, "GetCenterPoint2")
    xyz = [round(float(read(center, key)) * 1000, 7) for key in ("X", "Y", "Z")]
    length = float(read(segment, "GetLength"))
    if radius <= 0 or not math.isclose(length, math.tau * radius, rel_tol=2e-5):
        raise RuntimeError("草图不是预期的完整圆。")
    if math.dist(xyz, [0, 0, 0]) > 0.0001:
        raise RuntimeError("圆心没有吸附到草图原点，已停止。")
    return {"center_mm": xyz, "radius_mm": round(radius * 1000, 6)}


def circle_tool(hwnd):
    buttons = {}

    def visit(h, _):
        if gui.IsWindowVisible(h) and gui.GetClassName(h) == "Button":
            name = gui.GetWindowText(h).lower().replace("&", "")
            buttons.setdefault(name, []).append(h)

    gui.EnumChildWindows(hwnd, visit, None)
    if not any(k in buttons for k in ["圆类型", "circle type"]) or not any(
        k in buttons for k in ["圆", "circle"]
    ):
        raise RuntimeError("请在空白草图中点选「圆」，核对左侧圆类型面板。")
    for k in ("c1", "c2"):
        if len(buttons.get(k, [])) != 1:
            raise RuntimeError("找不到唯一的圆类型按钮。")
    a, b = buttons["c1"][0], buttons["c2"][0]
    x, y, right, bottom = gui.GetWindowRect(a)
    if gui.GetParent(a) != gui.GetParent(b) or x >= gui.GetWindowRect(b)[0] or not gui.IsWindowEnabled(a):
        raise RuntimeError("当前圆类型面板布局未经验证。")
    for label, controls in buttons.items():
        if "作为构造线" in label or "for construction" in label:
            if gui.SendMessageTimeout(controls[0], 0xF0, 0, 0, 2, 250)[1]:
                raise RuntimeError("请取消构造线选项再演示。")
    p = ((x + right) // 2, (y + bottom) // 2)
    if gui.WindowFromPoint(p) != a:
        raise RuntimeError("圆工具被遮挡。")
    return p


class Sketch:
    def __init__(self, request):
        self.request = request
        self.initial = gui.GetCursorPos()
        self.epoch = None
        try:
            self.app = dynamic.Dispatch(
                pythoncom.GetActiveObject("SldWorks.Application").QueryInterface(pythoncom.IID_IDispatch)
            )
            doc = self.app.ActiveDoc
        except pythoncom.com_error as exc:
            raise RuntimeError("未连接到 SOLIDWORKS。") from exc
        if doc is None or read(doc, "GetType") != 1 or read(doc, "GetPathName"):
            raise RuntimeError("仅支持新建且尚未保存的零件，请勿打开已有工程文件进行测试。")
        self.title = read(doc, "GetTitle")
        self.view = int(read(doc.ActiveView, "GetViewHWnd"))
        self.window = gui.GetAncestor(self.view, 2)
        frame = int(read(self.app.Frame, "GetHWnd"))
        if self.window != frame or not gui.IsWindow(self.view):
            raise RuntimeError("模型视图未在主窗口内。")
        self.pid = win32process.GetWindowThreadProcessId(self.window)[1]
        self.doc = doc
        self.bounds = None
        self.layout = None
        self.setup_steps = 0

    def guard_document(self):
        while True:
            state = self.request("status")
            if (
                not state["active"]
                or state["pointer"] != "shared"
                or self.epoch not in (None, state["session"])
            ):
                raise RuntimeError("需要获准使用系统鼠标的教学会话。")
            self.epoch = state["session"]
            if not state["paused"]:
                break
            time.sleep(0.045)
        # A PropertyManager expansion can temporarily hide the model view. Only
        # wait for the same frame and view. Never refocus, retry a click, or
        # tolerate a different application during this transition.
        until = time.monotonic() + 0.65
        while True:
            fg = gui.GetForegroundWindow()
            if fg == self.window and gui.IsWindowVisible(self.view):
                break
            if fg and (not gui.IsWindow(fg) or gui.GetAncestor(fg, 3) != self.window):
                raise RuntimeError("前台已离开 SOLIDWORKS，未继续输入。")
            if time.monotonic() >= until or not gui.IsWindow(self.view):
                raise RuntimeError("SOLIDWORKS 绘图区尚未恢复，请先核对当前窗口。")
            time.sleep(0.04)
            current = self.request("status")
            if not current["active"] or current["session"] != self.epoch:
                raise RuntimeError("教学已停止。")
        doc = self.app.ActiveDoc
        if (
            not doc
            or read(doc, "GetTitle") != self.title
            or read(doc, "GetPathName")
            or read(doc.ActiveView, "GetViewHWnd") != self.view
        ):
            raise RuntimeError("活动零件已变化，已取消后续操作。")
        return doc, state

    def guard(self):
        doc, state = self.guard_document()
        sketch = read(doc, "GetActiveSketch2")
        if not sketch or read(sketch, "Is3D"):
            raise RuntimeError("请在前视基准面进入空白二维草图。")
        sketch_matrix = sketch.ModelToSketchTransform.ArrayData
        eye = [1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1]
        if not all(abs(value - t) < 1e-7 for value, t in zip(sketch_matrix[: len(eye)], eye, strict=True)):
            raise RuntimeError("此练习仅支持原始前视基准面的草图。")
        view = doc.ActiveView
        transform = tuple(view.Transform.ArrayData)
        if not (abs(transform[0] - 1) < 1e-5 and abs(transform[4] + 1) < 1e-5 and transform[12] > 0):
            raise RuntimeError("请将草图正视于屏幕。")
        viewport = gui.GetWindowRect(self.view)
        if self.bounds is not None and (viewport != self.bounds or transform != self.layout):
            raise RuntimeError("视口位置或缩放已变化。")
        self.layout = transform
        self.bounds = viewport
        return sketch, state

    def act(self, op, n, title, text, **kw):
        self.guard()
        self.request(
            op, step=n + self.setup_steps, total=4 + self.setup_steps, title=title, text=text, **kw
        )
        time.sleep(0.16)
        self.guard()

    def segments(self):
        sketch, _ = self.guard()
        return list(read(sketch, "GetSketchSegments") or ())

    def run(self, prepare=False):
        if prepare:
            from .sw_setup import prepare_sketch

            self.setup_steps = prepare_sketch(self)
        sketch, state = self.guard()
        if read(sketch, "GetSketchSegments"):
            raise RuntimeError("当前草图不是空白草图。")
        bx, by = circle_tool(self.window)
        ox, oy = gui.ClientToScreen(self.view, (0, 0))
        x, y = round(ox + self.layout[9]), round(oy + self.layout[10])
        left, top, right, bottom = map(int, read(self.doc.ActiveView, "GetVisibleBox"))
        r = 2 * round(
            min((bottom - top) * 0.14, (right - left) * 0.11, (bottom - y) * 0.31, (y - top) * 0.31)
        )
        if r < 60 or not (
            0 <= left < x - r < x + r < right <= state["width"]
            and 0 <= top < y - r < y + r < bottom <= state["height"]
        ):
            raise RuntimeError("当前视图未完整显示草图原点或练习区域。")

        def clear_canvas(radius):
            return all(gui.WindowFromPoint((x + i, y)) == self.view for i in (0, radius // 2, radius))

        if not clear_canvas(r):
            raise RuntimeError("草图原点或拖动路径被遮挡。")
        self.act("click", 1, "选圆心圆", "点左侧第一种圆。先定圆心，再定半径。", x=bx, y=by)
        results = []
        for i, distance in enumerate([r, r // 2]):
            if not clear_canvas(distance) or len(self.segments()) != i:
                raise RuntimeError("当前草图内容已改变。")
            circle_tool(self.window)
            self.act(
                "drag",
                i + 2,
                "画内圆" if i else "画外圆",
                "对准同一个原点，这次只拖一半的距离。" if i else "对准红色原点，按住左键向右拖出外圆。",
                x=x,
                y=y,
                x2=x + distance,
                y2=y,
            )
            entities = self.segments()
            if len(entities) != i + 1:
                raise RuntimeError("没有检测到预期的圆。请检查工具和自动标注设置。")
            results = [inspect_arc(arc) for arc in entities]
        results.sort(key=lambda obj: obj["radius_mm"], reverse=True)
        if not math.isclose(results[0]["radius_mm"], results[1]["radius_mm"] * 2, rel_tol=0.035):
            raise RuntimeError("两个圆的半径比与演示预期不符。")
        self.act("hotkey", 4, "退出圆工具", "按 Esc 结束画圆。草图保持打开，方便检查。", keys="Esc")
        result = {
            "part": self.title,
            "entities": results,
            "dimensioned": False,
            "setup_steps": self.setup_steps,
            "verified_steps": 4 + self.setup_steps,
        }
        px, py = self.initial
        if 0 <= px < state["width"] and 0 <= py < state["height"]:
            r = self.request("cad_restore", owner=self.window, x=px, y=py, x2=x + r // 2, y2=y)
            result["restore_reason"] = r["restore_result"]
        return result


def run(request, prepare=False):
    pythoncom.CoInitialize()
    u = ctypes.windll.user32
    u.SetThreadDpiAwarenessContext.restype = ctypes.c_void_p
    previous = u.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))
    try:
        sk = Sketch(request)
        try:
            return sk.run(prepare)
        except Exception as exc:
            raise RuntimeError(
                f"{exc} 已取消后续输入。请检查「{sk.title}」当前草图，不要重复刚才的操作。"
            ) from exc
    finally:
        if previous:
            u.SetThreadDpiAwarenessContext(ctypes.c_void_p(previous))
        pythoncom.CoUninitialize()
