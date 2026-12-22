"""A narrowly scoped AutoCAD lesson. Only creates entities in its own new, unsaved drawing."""

import ctypes
import math
import time
from pathlib import Path


def run(request, outer, inner):
    import pythoncom
    import win32com.client as com
    import win32gui as gui

    if not (0.01 <= inner < outer <= 100000):
        raise ValueError("Require 0.01 <= inner < outer <= 100000.")
    pythoncom.CoInitialize()
    u = ctypes.windll.user32
    prev = u.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))

    def pt(*v):
        return com.VARIANT(pythoncom.VT_ARRAY | pythoncom.VT_R8, v)

    def ready():
        while True:
            s = request("status")
            if not s["active"] or s["pointer"] != "virtual":
                raise RuntimeError("请先启动独立指针教学。")
            if not s["paused"]:
                return s
            time.sleep(0.06)

    try:
        ready()
        a = com.GetActiveObject("AutoCAD.Application")
        hwnd = int(a.HWND)
        if gui.GetForegroundWindow() != hwnd or not a.GetAcadState().IsQuiescent:
            raise RuntimeError("请将空闲的 AutoCAD 窗口置于前台。")
        if a.Documents.Count and (
            a.ActiveDocument.GetVariable("SDI") or a.ActiveDocument.GetVariable("CMDACTIVE")
        ):
            raise RuntimeError("请先结束当前命令，并使用多文档模式。")
        template = Path(a.Preferences.Files.TemplateDwgPath) / "acadiso.dwt"
        if not template.is_file():
            raise RuntimeError("未找到 acadiso.dwt。")
        prior = [d.Name for d in a.Documents]
        initial = gui.GetCursorPos()
        samples = [initial]
        d = a.Documents.Add(str(template))
        name = d.Name
        if name in prior or d.GetVariable("DWGTITLED") or d.ModelSpace.Count:
            raise RuntimeError("新绘图校验失败，未添加图形。")

        def check(count):
            ready()
            if (
                gui.GetForegroundWindow() != hwnd
                or a.ActiveDocument.Name != name
                or d.GetVariable("DWGTITLED")
                or d.GetVariable("CMDACTIVE")
                or d.ModelSpace.Count != count
            ):
                raise RuntimeError("绘图或活动窗口已改变，已中止后续操作。")
            samples.append(gui.GetCursorPos())

        check(0)
        center = (100.0, 100.0, 0.0)
        a.ZoomCenter(pt(*center), outer * 3.65)
        d.Regen(0)
        time.sleep(0.45)

        def viewport():
            w, h = map(int, d.GetVariable("SCREENSIZE"))
            mdi = gui.FindWindowEx(hwnd, 0, "MDIClient", None)
            if not mdi or gui.GetClientRect(mdi)[2:] != (w, h):
                raise RuntimeError("无法确认模型视口，未继续绘制。")
            left, top = gui.ClientToScreen(mdi, (0, 0))
            cx, cy, _ = d.GetVariable("VIEWCTR")
            factor = h / d.GetVariable("VIEWSIZE")
            return (
                round(left + w / 2 + (center[0] - cx) * factor),
                round(top + h / 2 - (center[1] - cy) * factor),
                factor,
            )

        x, y, scale = viewport()

        def teach(op, text, **extra):
            return request(op, x=x, y=y, text=text, **extra)

        teach("move", "在新图里画同心圆。两个圆都用坐标（100，100）作为圆心。")
        results = []
        for i, r in enumerate([outer, inner]):
            check(i)
            if viewport() != (x, y, scale):
                raise RuntimeError("视口已变化，请重新定位。")
            if i == 0:
                teach("click", "输入 C，回车，指定圆心 100,100。接下来输入半径。")
            else:
                teach("click", "再输入 C，指定同一个圆心 100,100，这样两个圆就不会偏。")
            teach(
                "drag",
                (
                    "向右移动，输入 %g，回车画出外圆。"
                    if not i
                    else "这次输入 %g，回车画内圆。圆心保持不变。"
                )
                % r,
                shape="circle",
                x2=x + round(r * scale),
                y2=y,
            )
            check(i)
            if viewport() != (x, y, scale):
                raise RuntimeError("视口已变化。")
            entity = d.ModelSpace.AddCircle(pt(*center), float(r))
            entity.Update()
            request("clear")
            d.Regen(0)
            obj = d.HandleToObject(entity.Handle)
            if (
                obj.ObjectName != "AcDbCircle"
                or tuple(obj.Center) != center
                or not math.isclose(obj.Radius, r)
            ):
                raise RuntimeError("实体校验未通过。")
            results.append(
                dict(handle=obj.Handle, center=list(obj.Center), radius=obj.Radius, type=obj.ObjectName)
            )
        check(2)
        request(
            "move",
            x=x + round(outer * scale),
            y=y,
            text="两个圆都是 CAD 实体。选中任意一个圆，按 Ctrl+1 可以查看圆心和半径。",
        )
        request("hide")
        return dict(
            document=name,
            entities=results,
            cursor_samples=len(samples),
            cursor_stationary=all(p == initial for p in samples),
            prior=prior,
            units=d.GetVariable("INSUNITS"),
        )
    finally:
        if prev:
            u.SetThreadDpiAwarenessContext(ctypes.c_void_p(prev))
        pythoncom.CoUninitialize()
