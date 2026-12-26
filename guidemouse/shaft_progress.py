"""Bounded checkpoints for the fixed shaft exercise, never a log of desktop input."""

from __future__ import annotations

import json
import math
import os
import time
import uuid
from pathlib import Path

import win32api
import win32process

# Completed action index after each of the 33 expected entities. An interrupted
# LINE can have a shorter committed prefix than the planned chain.
STEPS = (0, 4, 7, 10, 11, 15, 16, 19, 22, *range(25, 38), 40, 43, 46, 49, 52, 58, 63, 67, 71, 75, 79, 85)
BREAKS = {"bend": 14, "outline": 23, "first_circle": 24, "views": 26, "lengths": 29}
PAPER = ((0, 0), (420, 297))
BORDER = ((25, 5), (415, 292))
TITLE_LINES = ((295, 5), (295, 35), (415, 35))
HORIZONTAL = ((65, 155), (70, 155), (235, 155))
END_H = ((280, 155), (370, 155))
END_V = ((325, 110), (325, 200))
SHOULDERS = (((130, 170), (130, 140)), ((210, 175), (210, 135)))
LENGTHS = (60, 20, 160, 30, 40, 80)


def section(count):
    for end, label in (
        (2, "图框"),
        (4, "标题栏边线"),
        (8, "轴线"),
        (21, "阶梯轮廓"),
        (23, "轴肩"),
        (26, "同心圆"),
        (29, "轴向尺寸"),
        (32, "直径标注"),
        (33, "标题栏文字"),
    ):
        if count < end:
            return label
    return "已完成"


def identity(lesson):
    handle = win32api.OpenProcess(0x1000, False, lesson.pid)
    try:
        started = win32process.GetProcessTimes(handle)["CreationTime"].isoformat()
    finally:
        handle.Close()
    return dict(
        schema=1,
        pid=lesson.pid,
        started=started,
        owner=lesson.owner,
        canvas=lesson.canvas,
        drawing=lesson.drawing,
    )


def expect(point, target):
    if (
        len(point) < len(target)
        or not all(math.isfinite(v) for v in point)
        or math.dist(point[: len(target)], target) > 0.001
    ):
        raise RuntimeError("已有图元位置或尺寸不匹配。")


def line_pairs(points):
    return list(zip(points[:-1], points[1:], strict=True))


def blueprint(profile, layers):
    frame, axis, edge, fine = layers
    plan = [("Polyline", fine, PAPER), ("Polyline", frame, BORDER)]
    for layer, points in (
        (frame, TITLE_LINES),
        (axis, HORIZONTAL),
        (axis, END_H),
        (axis, END_V),
        (edge, profile),
        (edge, SHOULDERS[0]),
        (edge, SHOULDERS[1]),
    ):
        plan.extend(("Line", layer, pair) for pair in line_pairs(points))
    plan.extend(("Circle", edge, radius) for radius in (40, 20, 15))
    plan.extend(("Dimension", fine, n) for n in LENGTHS)
    plan.append(("MText", fine, None))
    return plan


def signature(obj, spec):
    kind, layer, geometry = spec
    if obj.Layer != layer:
        raise RuntimeError("图层不匹配。")
    if kind == "Dimension":
        if obj.ObjectName not in ("AcDbRotatedDimension", "AcDbAlignedDimension"):
            raise RuntimeError("需要线性尺寸。")
    elif obj.ObjectName != "AcDb" + kind:
        raise RuntimeError("对象类型不匹配。")
    record = [obj.Handle]
    if kind == "Polyline":
        (x, y), (u, v) = geometry
        if (
            not obj.Closed
            or abs(obj.Elevation) > 0.001
            or any(abs(obj.GetBulge(i)) > 0.001 for i in range(4))
        ):
            raise RuntimeError("矩形已修改。")
        coords = list(obj.Coordinates)
        valid = ([x, y, u, y, u, v, x, v], [x, y, x, v, u, v, u, y])
        if len(coords) != 8 or not any(math.dist(coords, vtx) <= 0.001 for vtx in valid):
            raise RuntimeError("图框顶点有变化。")
    elif kind == "Line":
        expect(obj.StartPoint, (*geometry[0], 0))
        expect(obj.EndPoint, (*geometry[1], 0))
    elif kind == "Circle":
        expect(obj.Center, (325, 155, 0))
        expect((obj.Radius,), (geometry,))
        expect(obj.Normal, (0, 0, 1))
    elif kind == "Dimension":
        expect((obj.Measurement, obj.TextHeight), (geometry, 3.5))
        if obj.TextStyle != "GM-Title" or obj.TextOverride not in ("", "<>"):
            raise RuntimeError("尺寸文字或样式已改动。")
        record.extend(round(v, 4) for v in obj.TextPosition)
        prefix = obj.TextPrefix
        if prefix != ("%%c" if geometry in (30, 40, 80) else ""):
            raise RuntimeError("标注直径符号不符。")
        record.append(prefix)
    else:
        if obj.StyleName != "GM-Title" or "".join(obj.TextString.split()) != "阶梯轴A31:1mm":
            raise RuntimeError("标题文字不符。")
        expect((obj.Height,), (5,))
        record.extend(round(v, 4) for v in obj.InsertionPoint)
    return record


class Journal:
    """Persist only a validated prefix plus the maximum span of the current command."""

    def __init__(self, scene, plan, folder=None):
        self.scene = scene
        self.plan = plan
        if folder is None:
            folder = Path(os.environ["LOCALAPPDATA"]) / "GuideMouse" / "checkpoints"
        self.path = folder / f"shaft-{scene['pid']}-{scene['canvas']}.json"
        self.rows = []
        self.limit = 0

    def write(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temp = self.path.with_suffix(".tmp")
        temp.write_text(
            json.dumps(
                dict(
                    scene=self.scene,
                    rows=self.rows,
                    limit=self.limit,
                    osmode=self.osmode,
                    last_mode=self.last_mode,
                ),
                allow_nan=False,
            ),
            encoding="utf-8",
        )
        temp.replace(self.path)

    def begin(self, osmode):
        self.osmode = osmode
        self.last_mode = None
        self.write()

    def load(self):
        if not self.path.is_file():
            raise RuntimeError("当前图纸没有阶梯轴断点，请切回原教学图纸。")
        data = json.loads(self.path.read_text(encoding="utf-8"))
        if data["scene"] != self.scene:
            raise RuntimeError("CAD 实例或图纸已变化。")
        self.rows = data["rows"]
        self.limit = data["limit"]
        self.osmode = data["osmode"]
        self.last_mode = data["last_mode"]
        if not 0 <= len(self.rows) <= self.limit <= len(self.plan) or not 0 <= self.osmode <= 32767:
            raise RuntimeError("断点数据不完整。")

    def arm(self, current, limit, mode):
        if current != len(self.rows) or not current < limit <= len(self.plan):
            raise RuntimeError("当前进度与下一步不匹配。")
        self.limit = limit
        self.last_mode = mode
        self.write()

    def inspect(self, model, *, incremental=False):
        n = model.Count
        if not len(self.rows) <= n <= self.limit:
            raise RuntimeError(f"图元数量超出断点范围，实测 {n}，允许 {len(self.rows)} 至 {self.limit}。")
        rows = self.rows.copy() if incremental else []
        for i in range(len(rows), n):
            try:
                row = signature(model.Item(i), self.plan[i])
            except RuntimeError as exc:
                raise RuntimeError(f"第 {i + 1} 个图元无法核实，{exc}") from exc
            if i < len(self.rows) and self.rows[i] != row:
                raise RuntimeError(f"第 {i + 1} 个图元被替换或修改。")
            rows.append(row)
        if model.Count != n:
            raise RuntimeError("检查时图元数量变化。")
        return rows

    def commit(self, model):
        rows = self.inspect(model, incremental=True)
        if len(rows) != self.limit:
            raise RuntimeError("本段尚未完成。")
        self.rows = rows
        self.write()


# A receipt is valid for one explicit resume on this MCP process. Reconnects
# always inspect the open document again. No UI actions are stored on disk.
_review = None


def review(journal, rows):
    global _review
    n = len(rows)
    result = dict(
        document=journal.scene["drawing"],
        entities=n,
        verified_step=STEPS[n],
        next_section=section(n),
        complete=n == 33,
    )
    _review = None
    if n < 33:
        token = uuid.uuid4().hex
        _review = (token, journal.scene, rows, time.monotonic())
        result["checkpoint_id"] = token
    return result


def consume(token, journal, rows):
    global _review
    saved, _review = _review, None
    if not token or not saved or token != saved[0] or time.monotonic() - saved[3] > 300:
        raise RuntimeError("请先用 checkpoint 核对当前教学图纸，再使用刚返回的 checkpoint_id。")
    if saved[1] != journal.scene or saved[2] != rows:
        raise RuntimeError("核对后图纸或进度发生变化，已取消续教。")
    journal.rows = rows
    journal.limit = len(rows)
    journal.write()
