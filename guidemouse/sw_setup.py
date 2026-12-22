"""Native SolidWorks setup for a new, unmodified Chinese-language part.

Use a named MSAA tree node, OCR of the sketch tab, shape recognition of the
owner-drawn circle, and a real application tooltip. No hard-coded screen points.
No programmatic feature creation, selection, command execution or file writing.
"""

from __future__ import annotations

import ctypes
import time

import win32gui as gui
import win32process

from .solidworks import circle_tool, read

# Document templates may add their own features. Only accept the base design tree.
_BLANK_FEATURES = frozenset(
    """
FavoriteFolder HistoryFolder SelectionSetFolder SensorFolder DocsFolder DetailCabinet
InkMarkupFolder EnvFolder SolidBodyFolder SurfaceBodyFolder CommentsFolder EqnFolder
MaterialFolder RefPlane OriginProfileFeature ConfigTableFolder
""".split()
)


def unique(items, label):
    if len(items) != 1:
        raise RuntimeError(f"没有定位到唯一的「{label}」，已停止。")
    return items[0]


def point(hit, window):
    pos = (hit["x"], hit["y"])
    if gui.WindowFromPoint(pos) != window:
        raise RuntimeError("教学目标已被其他窗口遮挡。")
    return pos


def require_blank(doc):
    if read(doc, "GetSaveFlag") or read(doc, "GetActiveSketch2") or read(doc, "GetBodies2", -1, False):
        raise RuntimeError("请从新建、未修改的空白零件开始。")
    if read(doc.SelectionManager, "GetSelectedObjectCount2", -1):
        raise RuntimeError("请先单击绘图区空白处取消选择。")
    feature = read(doc, "FirstFeature")
    planes = 0
    for _ in range(60):
        if not feature:
            break
        kind = read(feature, "GetTypeName2")
        if kind not in _BLANK_FEATURES:
            raise RuntimeError("零件包含已有特征，请另建空白零件。")
        if kind == "RefPlane":
            planes += 1
        feature = read(feature, "GetNextFeature")
    if feature or planes != 3:
        raise RuntimeError("当前零件的特征树与默认模板不符。")


def verify_selection(doc):
    sel = doc.SelectionManager
    if read(sel, "GetSelectedObjectCount2", -1) == 1 and read(sel, "GetSelectedObjectType3", 1, -1) == 4:
        obj = read(sel, "GetSelectedObject6", 1, -1)
        if read(obj, "Name") in {"前视基准面", "Front Plane"} and read(obj, "GetTypeName2") == "RefPlane":
            return
    raise RuntimeError("选中项不是前视基准面，未创建草图。")


def controls(window):
    trees = []
    ribbon = []

    def visit(h, _):
        if not gui.IsWindowVisible(h):
            return
        x, y, r, b = gui.GetWindowRect(h)
        if r - x < 90 or b - y < 60:
            return
        # In MDI, a background document can retain WS_VISIBLE even when covered.
        if (
            gui.GetClassName(h) == "SysTreeView32"
            and gui.WindowFromPoint(((x + r) // 2, (y + b) // 2)) == h
        ):
            trees.append(h)
        if gui.GetWindowText(h) == "swCmdMgr":
            ribbon.append(h)

    gui.EnumChildWindows(window, visit, None)
    return unique(trees, "特征树"), unique(ribbon, "命令管理器")


def get_native_tip(pid, pos, deadline=1.8):
    """Only use the tip displayed by the actual app near this pointer."""
    end = time.monotonic() + deadline
    while True:
        rects = []

        def visit(h, _, rects=rects):
            if (
                gui.IsWindowVisible(h)
                and gui.GetClassName(h) == "swBalloonTip"
                and win32process.GetWindowThreadProcessId(h)[1] == pid
            ):
                left, t, r, b = gui.GetWindowRect(h)
                if left - 48 <= pos[0] <= r + 48 and abs(t - pos[1]) < 120:
                    rects.append((left, t, r, b))

        gui.EnumWindows(visit, None)
        if len(rects) == 1:
            return rects[0]
        if time.monotonic() >= end:
            raise RuntimeError("没有看到 SOLIDWORKS 的圆工具提示，请核对工具栏或手动打开圆工具。")
        time.sleep(0.06)


def prepare_sketch(sk):
    doc, state = sk.guard_document()
    require_blank(doc)
    tree, ribbon = controls(sk.window)
    dpi = ctypes.windll.user32.GetDpiForWindow(sk.window) / 96
    left, top, right, bottom = gui.GetWindowRect(ribbon)
    if not (
        dpi > 0
        and 0 <= left < right <= state["width"]
        and 0 <= top < bottom <= state["height"]
        and 82 * dpi < bottom - top < 175 * dpi
    ):
        raise RuntimeError("请把完整展开的横向命令管理器放在主屏上方。")
    # Generate the rectangle relative to the live ribbon and DPI.
    stop_x = min(right, left + round(420 * dpi))
    row_y = bottom - round(26 * dpi)

    def labels(text, rect):
        sk.guard_document()
        x, y, x2, y2 = rect
        return sk.request("find_text", text=text, value="zh", x=x, y=y, x2=x2, y2=y2)["matches"]

    def tab():
        hits = labels(
            "草图", (left, bottom - round(32 * dpi), stop_x, min(state["height"], bottom + round(7 * dpi)))
        )
        return point(unique([m for m in hits if m["y"] > row_y], "草图选项卡"), ribbon)

    def sketch_button():
        hits = labels("草图", (left, top, stop_x, row_y))
        options = [m for m in hits if m["x"] < left + round(51 * dpi)]
        if not options:
            return None
        label = point(unique(options, "草图绘制"), ribbon)
        icon = (label[0], top + round(14 * dpi))
        if gui.WindowFromPoint(icon) != ribbon:
            raise RuntimeError("草图绘制按钮已被遮挡。")
        return icon

    def act(n, op, pos, title, text):
        sk.guard_document()
        if gui.GetWindowRect(ribbon) != (left, top, right, bottom):
            raise RuntimeError("命令管理器已移动。")
        sk.request(op, step=n, total=9, x=pos[0], y=pos[1], title=title, text=text, ribbon=n in (3, 4, 5))
        time.sleep(0.13)
        sk.guard_document()

    # Verify both navigation areas before the first click.
    tab()
    front = point(unique(sk.request("sw_plane", owner=tree)["matches"], "前视基准面"), tree)
    require_blank(doc)
    act(1, "click", front, "选择基准面", "点前视基准面，让两个圆画在同一个平面上。")
    verify_selection(doc)
    selected = sketch_button() is not None
    act(
        2,
        "hover" if selected else "click",
        tab(),
        "找到草图",
        "上方已选中「草图」，画圆会用到这组工具。" if selected else "点上方的「草图」，展开绘图工具。",
    )
    verify_selection(doc)
    button = sketch_button()
    if button is None:
        raise RuntimeError("未找到可用的草图绘制按钮。")
    act(3, "click", button, "进入草图", "点「草图绘制」，等视图转到正面。")
    end = time.monotonic() + 4
    while True:
        doc, _ = sk.guard_document()
        sketch = read(doc, "GetActiveSketch2")
        matrix = tuple(doc.ActiveView.Transform.ArrayData)
        if sketch and abs(matrix[0] - 1) < 1e-5 and abs(matrix[4] + 1) < 1e-5:
            break
        if time.monotonic() > end:
            raise RuntimeError("没有进入正视草图，后续动作已取消。")
        time.sleep(0.08)
    time.sleep(0.24)
    if sk.segments():
        raise RuntimeError("请用空白草图演示。")
    candidates = sk.request("sw_ring", owner=ribbon, x=left, y=top, x2=stop_x, y2=row_y)["matches"]
    target = point(unique(candidates, "圆图标"), ribbon)
    act(4, "hover", target, "找到圆工具", "鼠标停在圆图标上，看它现在用的是哪种画法。")
    x, y, r, b = get_native_tip(sk.pid, target)
    tip = (max(0, x), max(0, y), min(state["width"], r), min(b, state["height"], y + round(43 * dpi)))
    if not labels("圆", tip):
        raise RuntimeError("原生工具提示未能确认圆工具，已取消点击。")
    if gui.WindowFromPoint(target) != ribbon or sk.segments():
        raise RuntimeError("绘图工具或草图已变化。")
    act(5, "click", target, "打开圆工具", "点圆图标，左侧会出现两种画法。")
    circle_tool(sk.window)
    return 5
