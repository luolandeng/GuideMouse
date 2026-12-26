"""Real ribbon clicks and dynamic input on a new, unsaved AutoCAD metric sheet.

COM is used for document setup, drafting preferences and readback. No SendCommand,
entity-creation APIs, screen-coordinate macros or edits to the source drawing.
"""

from __future__ import annotations

import ctypes as c
import math
import time
from contextlib import contextmanager
from pathlib import Path

import pythoncom
import win32com.client as com
import win32gui as gui

from . import shaft_progress as progress
from .native_cad import NativeLesson

FRAME, AXIS, EDGE, FINE = "01 图框", "02 轴线", "03 轮廓", "04 尺寸"
LAYERS = [(FRAME, 7, 50), (AXIS, 4, 25), (EDGE, 7, 50), (FINE, 2, 25)]
REQUIRED = {"直线": "LINE", "矩形": "RECTANG", "圆": "CIRCLE", "标注": "DIM", "文字": "MTEXT"}
CENTER = (210.0, 148.5)
PROFILE = [
    (70, 155),
    (70, 170),
    (130, 170),
    (130, 175),
    (210, 175),
    (210, 195),
    (230, 195),
    (230, 115),
    (210, 115),
    (210, 135),
    (130, 135),
    (130, 140),
    (70, 140),
    (70, 155),
]


def buttons(hits, names=REQUIRED):
    out = {}
    for name in names:
        boxes = hits.get(name, [])
        if not boxes:
            raise RuntimeError(f"请在默认选项卡展开功能区，未找到「{name}」。")
        # Split button body starts at the upper left. Never click its drop-down.
        item = max(boxes, key=lambda b: (b["right"] - b["left"]) * (b["bottom"] - b["top"]))
        if any(
            not (item["left"] <= b["x"] <= item["right"] and item["top"] <= b["y"] <= item["bottom"])
            for b in boxes
        ):
            raise RuntimeError(f"「{name}」有多个不同位置。")
        w, h = item["right"] - item["left"], item["bottom"] - item["top"]
        if w < 20 or h < 16 or w > 180 or h > 230:
            raise RuntimeError(f"未识别「{name}」的图标。")
        out[name] = item["left"] + min(h, w) // 2, item["top"] + min(h, w) // 2
    return out


def put_property(obj, name, value):
    # Late-bound AutoCAD dispatch can omit the property put from its generated type map.
    key = obj._oleobj_.GetIDsOfNames(name)
    obj._oleobj_.Invoke(key, 0, pythoncom.DISPATCH_PROPERTYPUT, False, value)


def array(values):
    return com.VARIANT(pythoncom.VT_ARRAY | pythoncom.VT_R8, tuple(map(float, values)))


def equal(actual, expected, label):
    if len(actual) < len(expected) or math.dist(tuple(actual[: len(expected)]), expected) > 0.001:
        raise RuntimeError(f"{label}实测 {actual}，预期 {expected}。")


def project(view, center, point):
    x, y, k = view
    return round(x + (point[0] - center[0]) * k), round(y - (point[1] - center[1]) * k)


PLAN = progress.blueprint(PROFILE, (FRAME, AXIS, EDGE, FINE))


def validate_view(center, height, scale, twist):
    # AutoCAD rounds VIEWSIZE slightly when switching drawing tabs.
    # Accept only subpixel drift at the sheet corners. Projection always uses
    # the freshly measured camera. Keep geometry and angle checks separate.
    if not math.isfinite(twist) or abs(twist) > 1e-8:
        raise RuntimeError("视图已旋转，请恢复教学视图。")
    error = (math.dist(center, CENTER) + math.hypot(*CENTER) * abs(height / 360.0 - 1)) * scale
    if not math.isfinite(error) or error > 0.5:
        raise RuntimeError("视图缩放或中心已变化，请恢复原教学视图。")


class Milestone(Exception):
    """The learner requested a clean break after a verified command."""


class ShaftLesson(NativeLesson):
    total_steps = 86
    journal = None
    start_count = 0
    stop_at = None
    resuming = False
    rejoining = False

    def attach(self):
        """Read the current model only. No escape, implicit focus change or forced zoom."""
        self.guard()
        if not self.app.Documents.Count:
            raise RuntimeError("没有打开的教学图纸。")
        if not self.app.GetAcadState().IsQuiescent:
            raise RuntimeError("CAD 仍在等待输入。请核对当前命令，结束后再检查断点。")
        d = self.doc = self.app.ActiveDocument
        if d.GetVariable("CMDACTIVE") or d.GetVariable("DWGTITLED") or d.GetVariable("TILEMODE") != 1:
            raise RuntimeError("只支持原来打开、未另存且命令已结束的教学模型。")
        self.drawing = d.Name
        self.view = self.viewport()
        self.center = tuple(d.GetVariable("VIEWCTR")[:2])
        self.canvas = gui.WindowFromPoint(self.view[:2])
        self.bounds = gui.GetWindowRect(self.canvas)
        if gui.GetAncestor(self.canvas, 2) != self.owner or not gui.GetClassName(self.canvas).startswith(
            "Afx:"
        ):
            raise RuntimeError("当前视口被遮住。")
        self.pin()
        journal = progress.Journal(progress.identity(self), PLAN)
        journal.load()
        validate_view(self.center, d.GetVariable("VIEWSIZE"), self.view[2], d.GetVariable("VIEWTWIST"))
        equal(d.GetVariable("VIEWDIR"), [0, 0, 1], "视线方向")
        if (
            d.GetVariable("INSUNITS") != 4
            or d.GetVariable("WORLDUCS") != 1
            or d.GetVariable("DYNMODE") != 3
            or d.GetVariable("DYNPROMPT") != 1
            or d.GetVariable("AUTOSNAP") & 3 != 3
            or d.GetVariable("SNAPTYPE") != 0
        ):
            raise RuntimeError("单位、坐标系或捕捉设置与课程要求不一致。")
        if self.view[2] < 2 or not self.inside((0, 0)) or not self.inside((420, 297)):
            raise RuntimeError("请将整个 A3 视口放到主屏。")
        for name, color, weight in LAYERS:
            layer = d.Layers.Item(name)
            if (
                not layer.LayerOn
                or layer.Lock
                or layer.Freeze
                or layer.color != color
                or layer.Lineweight != weight
                or layer.Linetype.upper() != ("CENTER2" if name == AXIS else "CONTINUOUS")
            ):
                raise RuntimeError(f"图层 {name} 的状态或线型不匹配。")
        rows = journal.inspect(d.ModelSpace)
        if len(rows) > 26:
            self.verify_style(d.TextStyles.Item("GM-Title"))
        self.pin()
        return journal, rows

    def resume_from(self, token):
        journal, rows = self.attach()
        if self.stop_at and len(rows) >= self.stop_at:
            raise RuntimeError("本图已经达到所选断点，请选择后面的阶段。")
        self.tools = buttons(self.request("cad_tools", owner=self.owner)["tools"])
        self.pin()
        if journal.inspect(self.doc.ModelSpace) != rows:
            raise RuntimeError("读取工具栏时图元发生了变化。")
        progress.consume(token, journal, rows)
        self.journal = journal
        self.resuming = True
        self.start_count = len(rows)
        self.idx = progress.STEPS[self.start_count]

    def arm(self, count):
        if self.journal:
            self.pin()
            self.journal.arm(self.doc.ModelSpace.Count, count, self.changed_osmode)

    def commit(self):
        if self.journal:
            self.pin()
            self.journal.commit(self.doc.ModelSpace)
            if self.stop_at == len(self.journal.rows):
                raise Milestone

    def progress_report(self):
        rows = self.journal.inspect(self.doc.ModelSpace)
        n = len(rows)
        self.rejoining = True
        self.note(
            (253, 83), "断点已保存", f"已核对 {n} 个图元。下次从{progress.section(n)}继续，请保留这张图。"
        )
        return dict(
            document=self.drawing,
            entities=n,
            verified_step=progress.STEPS[n],
            complete=False,
            next_section=progress.section(n),
            resumed_from=self.start_count,
            handles=[row[0] for row in rows],
        )

    def inspect(self):
        self.guard()
        if not self.app.Documents.Count:
            raise RuntimeError("当前只有开始页，请先新建或打开一个空闲绘图窗口。")
        doc = self.app.ActiveDocument
        result = self.request("cad_tools", owner=self.owner)["tools"]
        state = {
            k: doc.GetVariable(k)
            for k in (
                "CMDACTIVE",
                "DYNMODE",
                "DYNPROMPT",
                "OSMODE",
                "SNAPMODE",
                "GRIDMODE",
                "VIEWSIZE",
                "SCREENSIZE",
                "APERTURE",
                "AUTOSNAP",
                "ORTHOMODE",
                "LUNITS",
                "OSNAPCOORD",
                "INSUNITS",
            )
        }
        return dict(tools=buttons(result), settings=state, available=sorted(result))

    command = ""

    def pin(self):
        self.guard()
        if self.command:
            # AutoCAD rejects ActiveX calls during interactive point acquisition.
            return
        if self.app.ActiveDocument.Name != self.drawing or self.doc.GetVariable("DWGTITLED"):
            raise RuntimeError("教学图纸发生变化。")
        if self.viewport() != self.view:
            raise RuntimeError("绘图视口已变化。")
        equal(self.doc.GetVariable("VIEWCTR"), self.center, "视图中心")

    def setting(self, key, value):
        self.guard()
        if isinstance(value, int):
            value = com.VARIANT(pythoncom.VT_I2, value)
        elif isinstance(value, tuple):
            value = array(value)
        self.doc.SetVariable(key, value)

    @contextmanager
    def setup(self):
        self.guard()
        if self.app.ActiveDocument.GetVariable("AUTOSNAP") & 3 != 3:
            raise RuntimeError("需要在自动捕捉中启用标记和提示。")
        if not self.resuming:
            self.new_drawing(90)
            d = self.doc
            if d.GetVariable("INSUNITS") != 4 or d.GetVariable("WORLDUCS") != 1:
                raise RuntimeError("需要毫米单位和世界坐标系。")
            self.guard()
            self.app.ZoomCenter(array((*CENTER, 0)), 360.0)
            self.hold(0.25)
            self.view = self.viewport()
            self.center = d.GetVariable("VIEWCTR")[:2]
            equal(self.center, CENTER, "视图中心")
            if self.view[2] < 2 or not self.inside((0, 0)) or not self.inside((420, 297)):
                raise RuntimeError("请放大 AutoCAD 窗口以完整显示 A3。")
            self.tools = buttons(self.request("cad_tools", owner=self.owner)["tools"])
            self.pin()
            self.saved_osmode = d.GetVariable("OSMODE")
            self.journal = progress.Journal(progress.identity(self), PLAN)
            self.journal.begin(self.saved_osmode)
        else:
            self.pin()
            d = self.doc
            current = d.GetVariable("OSMODE")
            self.saved_osmode = self.journal.osmode if current == self.journal.last_mode else current
            self.journal.osmode = self.saved_osmode
        self.measures = list(progress.LENGTHS[: max(0, self.start_count - 26)])
        self.changed_osmode = None
        self.restore_warning = ""
        self.clicks = self.snaps = 0
        self.step_name = "准备教学图层"
        try:
            for name, color, weight in [] if self.resuming else LAYERS:
                self.guard()
                layer = d.Layers.Add(name)
                layer.color = color
                layer.Lineweight = weight
                if name == AXIS:
                    try:
                        d.Linetypes.Item("CENTER2")
                    except pythoncom.com_error:
                        d.Linetypes.Load("CENTER2", "acadiso.lin")
                    layer.Linetype = "CENTER2"
            for key, val in dict(
                SNAPUNIT=(1.0, 1.0),
                GRIDUNIT=(10.0, 10.0),
                SNAPMODE=int(self.start_count < 23),
                GRIDMODE=int(self.start_count < 23),
                ORTHOMODE=0,
                DIMDEC=0,
                DIMTXT=3.5,
                DIMASZ=3.0,
                DIMEXO=1.0,
                DIMEXE=2.0,
                DIMGAP=1.0,
                DIMTAD=1,
                DIMTIH=0,
                DIMTOH=0,
            ).items():
                self.setting(key, val)
            self.snap(0)
            self.hold(0.15)
            yield
        finally:
            # OSMODE is a profile preference. Restore only our own last value, not a user's change.
            try:
                if (
                    self.changed_osmode is not None
                    and self.app.ActiveDocument.Name == self.drawing
                    and d.GetVariable("OSMODE") == self.changed_osmode
                ):
                    d.SetVariable("OSMODE", com.VARIANT(pythoncom.VT_I2, self.saved_osmode))
                elif self.changed_osmode is not None:
                    self.restore_warning = "图纸或捕捉设置已变化，请核对对象捕捉。"
            except (AttributeError, pythoncom.com_error):
                self.restore_warning = f"退出命令后核对捕捉设置，原值 {self.saved_osmode}。"

    def snap(self, value):
        self.setting("OSMODE", value)
        self.changed_osmode = value

    def layer(self, name):
        self.pin()
        self.doc.ActiveLayer = self.doc.Layers.Item(name)
        if self.doc.ActiveLayer.Name != name:
            raise RuntimeError("当前图层没有切换。")

    def inside(self, point):
        x, y = self.xy(point)
        a, b, u, v = self.bounds
        return a + 15 < x < u - 15 and b + 15 < y < v - 15

    def xy(self, point):
        return project(self.view, self.center, point)

    def action(self, point, title, text, cue="", *, op="center", marker=None, keep=None, keys=""):
        self.step_name = title
        self.focused(False)
        self.pin()
        x, y = point if cue == "tool" else self.xy(point)
        if cue != "tool" and not self.inside(point):
            raise RuntimeError("点不在绘图区内。")
        extra = {}
        if op == "caption":
            extra["x2"] = self.canvas
        if marker:
            extra["x2"], extra["y2"] = self.xy(marker)
            cue = "snap"
        if keep:
            a, b = self.xy(keep[0])
            u, v = self.xy(keep[1])
            extra["protect"] = dict(x=min(a, u), y=min(b, v), x2=max(a, u), y2=max(b, v))
        if not self.rejoining:
            self.idx += 1
        state = self.request(
            "cad_" + op,
            owner=self.owner,
            step=self.idx,
            total=self.total_steps,
            x=x,
            y=y,
            title=title,
            text=text,
            cue=cue,
            keys=keys,
            floor=self.bounds[3],
            **extra,
        )
        self.position = (x, y)
        self.resume_token = state["resume_token"]
        self.guard()
        if op == "center":
            self.clicks += 1
        if marker:
            self.snaps += 1

    def wait_command(self, name):
        end = time.monotonic() + 1.4
        while True:
            # Do not charge a learner's pause against the prompt detection budget.
            before = time.monotonic()
            self.guard()
            end += time.monotonic() - before
            if name:
                left, _, right, b = self.bounds
                start = max(0, left + (right - left) // 10)
                info = self.request(
                    "find_text",
                    text=name,
                    value="zh",
                    x=start,
                    y=b - 47,
                    x2=min(right, start + 770),
                    y2=b,
                )
                if name == "MTEXT" and not info["matches"]:
                    # Chinese OCR sometimes joins MTEXT to the first prompt. Isolate it
                    # using the measured left edge of the prompt, not fixed screen pixels.
                    prompt = self.request(
                        "find_text",
                        text="指定第一角点",
                        value="zh",
                        x=start,
                        y=b - 47,
                        x2=min(right, start + 770),
                        y2=b,
                    )["matches"]
                    if len(prompt) == 1:
                        label = prompt[0]
                        height = label["bottom"] - label["top"]
                        info = self.request(
                            "find_text",
                            text=name,
                            value="zh",
                            x=max(0, label["left"] - round(3.7 * height)),
                            y=label["top"] - 6,
                            x2=label["left"] - 1,
                            y2=min(b, label["bottom"] + 9),
                        )
                if info["matches"]:
                    self.command = name
                    return
                active = "未读到命令栏文字"
            else:
                try:
                    active = self.doc.GetVariable("CMDNAMES").upper().strip("_. ")
                except (AttributeError, pythoncom.com_error):
                    active = "命令尚未完成"
                if not active:
                    self.command = ""
                    return
            if time.monotonic() > end:
                raise RuntimeError(f"预期 {name or '空闲'}，实际 {active or '空闲'}。")
            time.sleep(0.035)

    def tool(self, name, text):
        self.wait_command("")
        self.action(self.tools[name], "默认 · " + name, text, "tool")
        self.wait_command(REQUIRED[name])

    def end(self, name="LINE"):
        self.wait_command(name)
        self.focused(False)
        # Esc exits the current prompt without repeating the last command.
        self.key(27, self.canvas)
        self.wait_command("")

    def note(self, point, title, text, keep=None):
        self.action(point, title, text, "read", op="finish", keep=keep)

    def length(self, point, value, text, title, command="LINE"):
        self.wait_command(command)
        self.action(point, title, text, "trace", op="preview", keys=f"{value}   ↵")
        target = self.canvas
        for i, ch in enumerate(str(value)):
            self.key(ord(ch), target, str(value)[:i] or None)
            target = self.focused(True)
        self.hold(0.55)
        self.key(13, target, str(value))
        self.fields.append(value)
        self.focused(False)

    def entity(self, index, kind):
        obj = self.doc.ModelSpace.Item(index)
        if obj.ObjectName != "AcDb" + kind or obj.Layer != self.doc.ActiveLayer.Name:
            raise RuntimeError(f"对象类型或图层异常，实测 {obj.ObjectName} / {obj.Layer}。")
        return obj

    def count(self, expected):
        self.wait_command("")
        got = self.doc.ModelSpace.Count
        if got != expected:
            raise RuntimeError(f"预期 {expected} 个图元，实际 {got}。")

    def rect(self, a, b, first, second):
        i = self.doc.ModelSpace.Count
        self.arm(i + 1)
        self.tool("矩形", "在「绘图」里点矩形图标的左半边。")
        self.action(a, "指定第一个角", first)
        self.action(b, "指定对角", second)
        self.count(i + 1)
        obj = self.entity(i, "Polyline")
        if not obj.Closed:
            raise RuntimeError("矩形没有闭合。")
        lo, hi = obj.GetBoundingBox()
        equal(lo, a, "矩形起点")
        equal(hi, b, "矩形对角")
        self.commit()

    def verify_lines(self, i, points):
        self.count(i + len(points) - 1)
        for j, (p, q) in enumerate(zip(points[:-1], points[1:], strict=True)):
            obj = self.entity(i + j, "Line")
            equal(obj.StartPoint, p, "直线起点")
            equal(obj.EndPoint, q, "直线终点")

    def line(self, points, texts, caption, ends=False):
        i = self.doc.ModelSpace.Count
        self.arm(i + len(points) - 1)
        self.tool("直线", caption)
        for j, (p, text) in enumerate(zip(points, texts, strict=True)):
            self.action(
                p,
                "捕捉端点" if ends else "指定起点" if not j else "下一点",
                text,
                "trace" if j else "",
                marker=p if ends else None,
            )
        self.end()
        self.verify_lines(i, points)
        self.commit()

    def sheet(self):
        n = self.start_count
        if n < 1:
            self.layer(FINE)
            self.note(
                (100, 245), "A3 横向 · 毫米", "新图已设好图层。大格 10，捕捉步长 1，先看左下角的原点。"
            )
            self.rect(
                *progress.PAPER,
                "沿两根坐标轴找到原点，单击定纸边。",
                "向右上拉到 420 × 297，看动态尺寸后再点。",
            )
        if n < 2:
            self.layer(FRAME)
            self.rect(
                *progress.BORDER,
                "左侧留 25 装订，下边留 5，落在 (25, 5)。",
                "右、上各留 5。看宽 390、高 287，用粗实线。",
            )
        if n < 4:
            self.layer(FRAME)
            if n == 3:
                self.idx = 8
                self.line(
                    progress.TITLE_LINES[1:],
                    ["从已画好的竖线顶端继续。", "向右到内框，按 Esc 结束。"],
                    "续画标题栏上边。",
                )
            else:
                self.line(
                    progress.TITLE_LINES,
                    ["从右下角向左数 12 个大格。", "上移 30。", "向右到内框，按 Esc 结束。"],
                    "右下留出 120 × 30 的简化教学标题栏。",
                )
        if n <= 4:
            self.note(
                (268, 45),
                "看图层下拉框",
                "上方是当前图层。粗实线宽 0.50，轴线和尺寸线宽 0.25。",
                ((290, 2), (419, 39)),
            )
        if n < 8:
            self.layer(AXIS)
        if n < 6:
            if n == 5:
                self.idx = 13
                self.line(
                    progress.HORIZONTAL[1:],
                    ["从轴线上的左端基准继续。", "向右 165，轴线两端各伸出 5。"],
                    "续画轴线。",
                )
            else:
                self.line(
                    progress.HORIZONTAL,
                    [
                        "从原点向右 65、向上 155，选轴线的起点。",
                        "向右 5，留下一个能捕捉的轴端基准。",
                        "再向右 165，轴线两端各伸出 5。",
                    ],
                    "已切到轴线层。用细点画线画回转轴线。",
                )
        if n < 7:
            self.line(
                progress.END_H,
                ["端视图在右边。与主视图同高，取 y = 155。", "向右 90，跨过直径 80 的外圆。"],
                "从左往右看，按第一角画法把左视图放右侧。",
            )
        if n < 8:
            self.line(
                progress.END_V,
                ["水平线中点在 x = 325。从它下方 45 开始。", "竖直上移 90，交叉点就是轴心。"],
                "补竖直中心线，给第一个圆定位。",
            )

    def outline(self):
        self.layer(EDGE)
        self.snap(1)
        if self.start_count >= 21:
            self.shoulders()
            return
        self.setting("ORTHOMODE", 1)
        first = max(0, self.start_count - 8)
        last = 6 if self.stop_at == 14 else 13
        self.arm(8 + last)
        self.rejoining = first > 0
        self.tool(
            "直线", "点直线，回到上一段已核对的端点。" if first else "已切到粗实线层，开启正交和端点捕捉。"
        )
        self.action(
            PROFILE[first],
            "接回轮廓" if first else "找左端基准",
            "等绿色方框亮起，在已画线段的端点重新起笔。"
            if first
            else "离轴线左端 5 的接头亮起绿色方框，点这里。",
            marker=PROFILE[first],
        )
        self.rejoining = False
        instructions = [
            "直径 30 的一半是 15。向上移，输入 15，回车。",
            "向右输入 60，画第一段轴颈。",
            "直径从 30 到 40，半径只增加 5，向上走 5。",
            "向右 80。总长 160 减去两端 60 和 20。",
            "再向上 20，半径从 20 增至 40。",
            "向右 20，定出大端厚度。",
            "沿右端面向下走完整直径 80。",
            "向左 20，画大端底边。",
            "向上 20，回到中段。",
            "向左 80，与上边等长。",
            "向上 5，回到小端。",
            "向左 60。",
            "向上 15 回到起点。按 Esc 结束直线。",
        ]
        for k in range(first, last):
            n = int(math.dist(PROFILE[k], PROFILE[k + 1]))
            self.length(PROFILE[k + 1], n, instructions[k], "正交 · 输入距离")
        self.end()
        self.verify_lines(8, PROFILE[: last + 1])
        self.commit()
        self.shoulders()

    def shoulders(self):
        self.setting("ORTHOMODE", 0)
        if self.start_count < 22:
            self.line(
                progress.SHOULDERS[0],
                ["看到上方绿色端点方框再点。", "捕捉下方端点，按 Esc 结束。"],
                "轴肩有一圈端面，还需补上投影线。",
                True,
            )
        if self.start_count < 23:
            self.line(
                progress.SHOULDERS[1],
                ["捕捉中段上边的右端点。", "点下方端点，补齐第二个轴肩。"],
                "用同样方法补第二条线。",
                True,
            )

    def circles(self):
        self.layer(EDGE)
        origin = (325, 155)
        self.setting("SNAPMODE", 0)
        self.setting("GRIDMODE", 0)
        for j, (r, at) in enumerate([(40, origin), (20, (349, 187)), (15, (313, 139))]):
            if self.start_count > 23 + j:
                continue
            self.snap(32 if j == 0 else 4)
            self.arm(24 + j)
            i = self.doc.ModelSpace.Count
            self.tool(
                "圆",
                [
                    "在「绘图」里点圆的上半部，用圆心和半径。",
                    "再点圆。这次从已有圆的圆周找圆心。",
                    "再示范一次，从左下方靠近中圆。",
                ][j],
            )
            self.action(
                at,
                "交点捕捉" if not j else "圆心捕捉",
                "两条点画线相交，看到绿色叉号后单击。"
                if not j
                else "鼠标停在圆周上。圆心亮起绿色小圆环，原地单击。",
                marker=origin,
                keep=((279, 109), (371, 201)),
            )
            self.length((325 + r, 155), r, f"直径 {2 * r}，半径填 {r}，回车。", "圆 · 指定半径", "CIRCLE")
            self.count(i + 1)
            obj = self.entity(i, "Circle")
            equal(obj.Center, origin, "圆心")
            equal([obj.Radius], [r], "半径")
            self.commit()
        self.note(
            (262, 139),
            "核对左视图",
            "三个圆心已核对重合。由外到内分别对应大端、中段和小端。",
            ((279, 109), (371, 201)),
        )

    def dimension(self, a, b, place, n, diameter=False):
        if self.start_count > 26 + progress.LENGTHS.index(n):
            return
        total = n == 160
        self.snap(3 if total else 1)
        self.setting("DIMPOST", "%%c<>" if diameter else "<>")
        self.arm(27 + progress.LENGTHS.index(n))
        i = self.doc.ModelSpace.Count
        self.tool(
            "标注",
            "直径用竖向尺寸，已在样式里加上直径符号。"
            if diameter
            else "点「注释」里的标注。用端点量长度。",
        )
        # AutoCAD's smart dimension tool only switches to endpoint acquisition
        # near the tip. Require an actual marker at the measured endpoint.
        for j, p in enumerate((a, b)):
            self.action(
                p,
                ("右端面中点" if j else "左端面基准") if total else ("第二个端点" if j else "第一个端点"),
                (
                    "右端面找绿色中点三角。两点同高，量到的才是轴向长度。"
                    if j
                    else "总长从左端轴心量起，先找轴线上的端点。"
                )
                if total
                else ("绿色方框落在端点上，单击。" if not j else "同样捕捉另一端。"),
                marker=p,
            )
        self.action(
            place,
            "放置尺寸线",
            "向侧面拉开，单击放置。" if diameter else "向外拉开，留出读数空间。",
            "trace",
        )
        self.end("DIM")
        self.count(i + 1)
        obj = self.doc.ModelSpace.Item(i)
        if obj.ObjectName not in ("AcDbRotatedDimension", "AcDbAlignedDimension"):
            raise RuntimeError("未得到线性标注。")
        equal([obj.Measurement], [n], "尺寸")
        self.measures.append(n)
        self.commit()

    def lettering(self):
        """Apply a single upright engineering style to dimensions and the title."""
        self.pin()
        directory = Path(self.app.Path) / "Fonts"
        fonts = ("gbenor.shx", "gbcbig.shx")
        if not all((directory / font).is_file() for font in fonts):
            raise RuntimeError("缺少 gbenor.shx 或 gbcbig.shx，停止使用替代字体。")
        if self.start_count > 26:
            style = self.doc.TextStyles.Item("GM-Title")
        else:
            style = self.doc.TextStyles.Add("GM-Title")
            for prop, font in zip(("FontFile", "BigFontFile"), fonts, strict=True):
                self.guard()
                put_property(style, prop, str(directory / font))
        self.verify_style(style)
        self.doc.ActiveTextStyle = style
        self.setting("DIMTXSTY", style.Name)
        self.setting("DIMTXT", 3.5)
        self.setting("TEXTSIZE", 5.0)
        if self.doc.GetVariable("DIMTXSTY") != style.Name:
            raise RuntimeError("标注文字样式没有切换。")
        return style

    @staticmethod
    def verify_style(style):
        if (Path(style.FontFile).name.lower(), Path(style.BigFontFile).name.lower()) != (
            "gbenor.shx",
            "gbcbig.shx",
        ):
            raise RuntimeError(f"字体与预设不符，实测 {style.FontFile} 和 {style.BigFontFile}。")
        equal([style.Width, style.ObliqueAngle, style.Height], [1, 0, 0], "字宽、倾角或固定高度")

    def verify_letters(self):
        style = self.doc.TextStyles.Item("GM-Title")
        self.verify_style(style)
        dims = []
        for index in range(26, 32):
            obj = self.doc.ModelSpace.Item(index)
            if obj.TextStyle != style.Name:
                raise RuntimeError("尺寸字形不一致。")
            equal([obj.TextHeight], [3.5], "标注字高")
            dims.append(round(obj.Measurement, 3))
        title = self.doc.ModelSpace.Item(32)
        if title.StyleName != style.Name:
            raise RuntimeError("标题栏样式不一致。")
        equal([title.Height], [5], "标题字高")
        return dict(
            style=style.Name,
            main=Path(style.FontFile).name,
            big=Path(style.BigFontFile).name,
            title_mm=title.Height,
            dimension_mm=3.5,
            measured=dims,
        )

    def dimensions(self):
        self.layer(FINE)
        self.dimension((70, 170), (130, 170), (100, 210), 60)
        if self.start_count <= 27:
            self.note(
                (57, 222),
                "读数前移开鼠标",
                "第一段长 60。尺寸数字来自两个端点的实际距离。",
                ((65, 200), (136, 222)),
            )
        self.dimension((210, 195), (230, 195), (220, 210), 20)
        self.finish_dims()

    def finish_dims(self):
        self.dimension((70, 155), (230, 155), (150, 231), 160)
        self.dimension((70, 170), (70, 140), (52, 155), 30, True)
        self.dimension((130, 175), (130, 135), (38, 155), 40, True)
        self.dimension((230, 195), (230, 115), (255, 155), 80, True)
        self.setting("DIMPOST", "<>")
        self.note(
            (164, 86),
            "核对长度和直径",
            "总长 160，两端 60 和 20，余下 80。三个直径分别是 30、40、80。",
            ((35, 105), (378, 244)),
        )

    def caption(self):
        self.snap(0)
        self.verify_style(self.doc.TextStyles.Item("GM-Title"))
        self.arm(33)
        self.tool("文字", "点文字工具上半部，写入图名、图幅、比例与单位。")
        self.action((303, 23), "多行文字", "在标题栏内点左上角，留一点边距。", keep=((290, 2), (420, 36)))
        self.action(
            (410, 10), "文字范围", "向右下拉出文字框，单击进入编辑。", "editor", keep=((290, 2), (420, 36))
        )
        self.write_caption()

    def write_caption(self):
        left, top, right, _ = self.bounds
        end = time.monotonic() + 4.0
        while True:
            before = time.monotonic()
            self.focused(False)
            end += time.monotonic() - before
            for name in ("文字编辑器", "GM-Title"):
                hits = self.request(
                    "find_text",
                    text=name,
                    value="zh",
                    x=max(0, left),
                    y=round(top * 0.157),
                    x2=min(right, max(0, left) + 1535),
                    y2=round(top * 0.824),
                )["matches"]
                if not hits:
                    break
            else:
                break
            if time.monotonic() >= end:
                raise RuntimeError("未识别到" + name + "，未输入标题。")
            time.sleep(0.11)
        self.action(
            (277, 56),
            "填写标题栏",
            "写下图名、图幅、比例和单位。",
            op="caption",
            keep=((289, 1), (420, 40)),
        )
        self.action(
            (275, 55), "完成文字", "点文字框外的空白处，结束编辑。", "editor", keep=((289, 1), (420, 40))
        )
        self.count(33)
        item = self.entity(32, "MText")
        if not all(part in item.TextString for part in ("阶梯轴", "A3", "1:1", "mm")):
            raise RuntimeError("标题栏文字未完整写入。")
        self.commit()

    def draw_shaft(self):
        try:
            with self.setup():
                try:
                    if self.resuming:
                        self.rejoining = True
                        self.note(
                            (250, 78),
                            "接着上次画",
                            "已核对前 "
                            + str(self.start_count)
                            + " 个图元。接下来画"
                            + progress.section(self.start_count)
                            + "。",
                        )
                        self.rejoining = False
                    if self.start_count < 8:
                        self.sheet()
                    if self.start_count < 23:
                        self.outline()
                    if self.start_count <= 26:
                        self.circles()
                    self.lettering()
                    if self.start_count <= 26:
                        self.note(
                            (264, 73),
                            "GB/T 14691 · 字体",
                            "图名用长仿宋，字高 5。尺寸数字用直体，字高 3.5。",
                            ((287, 0), (420, 40)),
                        )
                    self.dimensions()
                    self.caption()
                    self.note(
                        (251, 54),
                        "阶梯轴 · 教学图",
                        "右下是简化教学标题栏。加工前还需确定材料、公差与表面要求。",
                        ((287, 0), (420, 40)),
                    )
                    report = dict(
                        document=self.drawing,
                        entities=self.doc.ModelSpace.Count,
                        clicks=self.clicks,
                        markers=self.snaps,
                        dimensions=self.measures,
                        dynamic_values=self.fields,
                        steps=self.idx,
                        lettering=self.verify_letters(),
                        complete=True,
                        resumed_from=self.start_count,
                    )
                    if self.journal:
                        rows = self.journal.inspect(self.doc.ModelSpace)
                        report["handles"] = [row[0] for row in rows]
                except Milestone:
                    report = self.progress_report()
            if self.restore_warning:
                report["warning"] = self.restore_warning
            return report
        except Exception as exc:
            # Python-side checks (e.g. a changed dimension or unexpected dialog)
            # should leave the same visible, paused dock as a host-side refusal.
            if self.drawing and self.session is not None:
                try:
                    self.request("interrupt", owner=self.session)
                except RuntimeError:
                    pass  # Stop, lost worker or a different session takes priority.
            raise RuntimeError(
                f"{self.drawing} 第 {self.idx} 步 {getattr(self, 'step_name', '准备')}，{exc} {getattr(self, 'restore_warning', '')} 先核对画面，勿重复操作。"
            ) from exc


def run(request, stage, checkpoint_id=None, until=None):
    if (stage == "resume") != (checkpoint_id is not None) or (until and stage not in ("draw", "resume")):
        raise ValueError("仅 resume 需要 checkpoint_id，只有 draw 和 resume 接受 until。")
    if request("status").get("paused"):
        raise RuntimeError("教学已暂停，先核对画面。")
    pythoncom.CoInitialize()
    user = c.windll.user32
    user.SetThreadDpiAwarenessContext.restype = c.c_void_p
    prev = user.SetThreadDpiAwarenessContext(c.c_void_p(-4))
    try:
        lesson = ShaftLesson(request)
        if stage == "inspect":
            return lesson.inspect()
        if stage == "checkpoint":
            try:
                return progress.review(*lesson.attach())
            except (AttributeError, pythoncom.com_error) as exc:
                raise RuntimeError("无法读取图纸，请核对 CAD 是否还有未结束的命令。") from exc
        lesson.stop_at = progress.BREAKS.get(until)
        if stage == "resume":
            lesson.resume_from(checkpoint_id)
        elif stage != "draw":
            raise ValueError("未知教学阶段。")
        return lesson.draw_shaft()
    finally:
        if prev:
            user.SetThreadDpiAwarenessContext(c.c_void_p(prev))
        pythoncom.CoUninitialize()
