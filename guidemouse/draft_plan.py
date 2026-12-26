"""Model-authored CAD primitives, in whole millimetres. No CAD connection needed here."""

from __future__ import annotations

import hashlib
import math
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Mm = Annotated[int, Field(ge=-1000, le=1000, strict=True)]
Point = tuple[Mm, Mm]
TOOLS = {"rect": "矩形", "line": "直线", "circle": "圆", "dim": "标注", "diameter": "标注"}
COST = {"rect": 3, "line": 3, "circle": 3, "dim": 4, "diameter": 3}


class Item(BaseModel):
    model_config = ConfigDict(extra="forbid")
    op: Literal["rect", "line", "circle", "dim", "diameter"]
    a: Point
    b: Point | None = None
    r: Annotated[int, Field(ge=1, le=500, strict=True)] | None = None
    at: Point | None = None
    text: Annotated[str, Field(max_length=55)] | None = None

    @model_validator(mode="after")
    def shape(self):
        provided = {k for k in ("b", "r", "at") if getattr(self, k) is not None}
        expected = {
            "rect": {"b"},
            "circle": {"r"},
            "line": {"b"},
            "dim": {"b", "at"},
            "diameter": {"at", "r"},
        }
        if provided != expected[self.op] or self.b == self.a:
            raise ValueError("Expected rect/line(a,b), circle(a,r), dim(a,b,at), diameter(a,r,at).")
        if self.text and not self.text.isprintable():
            raise ValueError("Use printable text.")
        if self.op == "rect" and not all(x < y for x, y in zip(self.a, self.b, strict=True)):
            raise ValueError("Rectangle a is the lower left, b the upper right.")
        if self.op == "dim":
            axes = [k for k in (0, 1) if self.a[k] == self.b[k]]
            if len(axes) != 1 or abs(self.at[axes[0]] - self.a[axes[0]]) < 6:
                raise ValueError(
                    "Use horizontal or vertical endpoints. Offset the dimension at least 6 mm."
                )
        if self.op == "diameter" and math.dist(self.a, self.at) < self.r + 5:
            raise ValueError("Place the diameter label outside the circle.")
        return self


def validate(items):
    """Reject invalid references and duplicate objects before opening a drawing."""
    ends, seen, circles = set(), set(), set()
    for item in items:
        op, a, b = item.op, item.a, item.b
        coords = tuple(sorted((a, b))) if b else (a, item.r)
        key = (op, coords)
        if key in seen:
            raise ValueError(f"Duplicate {op}.")
        seen.add(key)
        if op == "dim" and not ({a, b} <= ends or {a, b} <= {center for center, _ in circles}):
            raise ValueError("Dimension must reference two existing endpoints or two hole centres.")
        if op == "diameter" and coords not in circles:
            raise ValueError("Diameter must reference a preceding circle with matching centre and radius.")
        if op == "circle":
            circles.add(coords)
        elif op in ("line", "rect"):
            ends.update([a, b])
            if op == "rect":
                ends.update([(a[0], b[1]), (b[0], a[1])])
    plan = [item.model_dump(mode="json", exclude_none=True) for item in items]
    for j, it in enumerate(plan):
        if it["op"] == "dim" and all(
            any(p["op"] == "circle" and p["a"] == point for p in plan[:j]) for point in (it["a"], it["b"])
        ):
            it["pitch"] = True
        if it["op"] == "diameter":
            r = it["r"]
            count = sum(p["op"] == "circle" and p["r"] == r for p in plan[:j])
            one_callout = sum(p["op"] == "diameter" and p["r"] == r for p in plan) == 1
            it["quantity"] = count if one_callout else 1
    return plan


def one_edge(item, previous):
    """Smart DIM can select a complete edge directly, even at the UCS icon."""
    if item["op"] != "dim":
        return False
    a, b = map(tuple, (item["a"], item["b"]))
    for it in previous:
        if it["op"] == "line" and {a, b} == {tuple(it["a"]), tuple(it["b"])}:
            return True
        if it["op"] == "rect":
            (x, y), (u, v) = it["a"], it["b"]
            if a in ((x, y), (x, v), (u, y), (u, v)) and b in ((x, y), (x, v), (u, y), (u, v)):
                return a[0] == b[0] or a[1] == b[1]
    return False


def bounds(plan):
    pts = []
    for it in plan:
        x, y = it["a"]
        r = it.get("r", 0)
        pts.extend([(x - r, y - r), (x + r, y + r)])
        pts.extend(it[key] for key in ("b", "at") if key in it)
    return tuple((min(d), max(d)) for d in zip(*pts, strict=True))


def fingerprint(path):
    with Path(path).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def verify_file(record, path):
    if Path(record["path"]).resolve() != Path(path).resolve():
        raise RuntimeError("wrong_document: please open the exact saved drawing.")
    if fingerprint(path) != record["file_sha256"]:
        raise RuntimeError("file_changed: DWG changed on disk. Inspect it before editing.")


def near(actual, expected):
    return math.dist(actual, expected) <= 0.0001


def signature(obj, it):
    """Verify the database, not the cursor. Handles survive a save / close / reopen."""
    op = it["op"]
    a, b = it["a"], it.get("b")
    kind = obj.ObjectName
    expected = {
        "rect": ("AcDbPolyline",),
        "line": ("AcDbLine",),
        "circle": ("AcDbCircle",),
        "dim": ("AcDbRotatedDimension", "AcDbAlignedDimension"),
        "diameter": ("AcDbDiametricDimension",),
    }
    if kind not in expected[op]:
        raise RuntimeError(f"Wrong object: got {kind} for {op}.")
    valid = obj.Layer == ("04 尺寸" if op in ("dim", "diameter") else "03 轮廓")
    row = {"handle": obj.Handle, "type": kind, "layer": obj.Layer}
    if op == "rect":
        x, y = a
        u, v = b
        coords = list(obj.Coordinates)
        valid = (
            valid
            and obj.Closed
            and abs(obj.Elevation) < 1e-5
            and len(coords) == 8
            and (near(coords, [x, y, u, y, u, v, x, v]) or near(coords, [x, y, x, v, u, v, u, y]))
            and all(abs(obj.GetBulge(i)) < 1e-8 for i in range(4))
        )
        row.update(vertices=[round(c, 6) for c in coords])
    elif op == "line":
        valid = valid and near(obj.StartPoint, (*a, 0)) and near(obj.EndPoint, (*b, 0))
        row.update(start=list(obj.StartPoint), end=list(obj.EndPoint))
    elif op == "circle":
        valid = (
            valid
            and near(obj.Center, (*a, 0))
            and abs(obj.Radius - it["r"]) < 1e-5
            and near(obj.Normal, (0, 0, 1))
        )
        row.update(center=[round(v, 6) for v in obj.Center], radius=round(obj.Radius, 6))
    else:
        n = 2 * it["r"] if op == "diameter" else math.dist(a, b)
        valid = (
            valid
            and abs(obj.Measurement - n) < 1e-5
            and obj.TextStyle == "GM-Title"
            and obj.TextOverride in ("", "<>")
            and abs(obj.TextHeight - 3.5) < 1e-5
        )
        row.update(
            mm=round(obj.Measurement, 6),
            text_position=[round(v, 4) for v in obj.TextPosition],
            style=obj.TextStyle,
        )
    if not valid:
        raise RuntimeError(
            f"Geometry or dimension mismatch at {obj.Handle} ({op}). Inspect before continuing."
        )
    return row


def verify_prefix(model, record):
    done = record["done"]
    if model.Count != done or len(record["rows"]) != done:
        raise RuntimeError("Object count changed. No replay permitted.")
    for i, row in enumerate(record["rows"]):
        if signature(model.Item(i), record["steps"][i]) != row:
            raise RuntimeError("A previously verified object was replaced or modified.")
