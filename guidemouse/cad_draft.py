"""Reopenable model-authored DWG lessons. Draw only via native tools and clicks."""

from __future__ import annotations

import ctypes
import math
import os
import secrets
import time
from pathlib import Path

import pythoncom
import win32com.client as com
import win32gui as gui

from . import course
from .draft_plan import COST, TOOLS, bounds, fingerprint, one_edge, signature, verify_file, verify_prefix
from .shaft import EDGE, FINE, ShaftLesson, array, buttons, equal

TICKETS = {}


def describe(c):
    return dict(
        **course._index_entry(c),
        file=c["path"],
        verified=len(c["rows"]),
        handles=[row["handle"] for row in c["rows"]],
        next=c["steps"][c["done"]] if c["done"] < len(c["steps"]) else None,
    )


def select(name, cid):
    if not name and not cid:
        raise ValueError("Supply an exact lesson name or id.")
    if not cid:
        matches = course._catalog(name)["courses"]
        if len(matches) != 1:
            raise ValueError("Missing or ambiguous lesson. Use course(list,name) and check the exact ID.")
        cid = matches[0]["course_id"]
    c = course._load(cid)
    if c.get("kind") != "cad_draft" or (name and name != c["name"]):
        raise ValueError("Not the requested saved DWG lesson.")
    return c


def issue(c, session, window, action):
    ticket = secrets.token_urlsafe(22)
    TICKETS[c["course_id"]] = (
        ticket,
        time.monotonic() + course.TTL,
        c["revision"],
        session,
        window,
        action,
    )
    return ticket


def consume(c, session, window, action, ticket):
    row = TICKETS.pop(c["course_id"], None)
    if (
        not row
        or ticket != row[0]
        or time.monotonic() > row[1]
        or row[2:] != (c["revision"], session, window, action)
    ):
        raise ValueError("Expired, wrong or already consumed ticket. Check the same lesson again.")


class Drawing(ShaftLesson):
    def bind(self):
        self.guard()
        d = self.doc
        if d.GetVariable("CMDACTIVE") or d.GetVariable("TILEMODE") != 1:
            raise RuntimeError("Please leave the drawing idle in model space.")
        if any(
            d.GetVariable(k) != v
            for k, v in dict(INSUNITS=4, WORLDUCS=1, DYNMODE=3, DYNPROMPT=1, SNAPTYPE=0).items()
        ):
            raise RuntimeError("Require metric model space, WCS, rectangular snap and dynamic input.")
        if abs(d.GetVariable("VIEWTWIST")) > 1e-8 or d.GetVariable("AUTOSNAP") & 3 != 3:
            raise RuntimeError("Need an unrotated top view and visible AutoSnap markers.")
        equal(d.GetVariable("VIEWDIR"), (0, 0, 1), "视线方向")
        self.drawing = d.Name
        self.view = self.viewport()
        self.center = d.GetVariable("VIEWCTR")[:2]
        self.canvas = gui.WindowFromPoint(self.view[:2])
        self.bounds = gui.GetWindowRect(self.canvas)
        if gui.GetAncestor(self.canvas, 2) != self.owner or not gui.GetClassName(self.canvas).startswith(
            "Afx:"
        ):
            raise RuntimeError("Uncover the AutoCAD model viewport.")
        self.pin()

    def pin(self):
        self.guard()
        if self.command:
            return
        if self.app.ActiveDocument.Name != self.drawing or self.viewport() != self.view:
            raise RuntimeError("Active DWG or viewport changed.")
        equal(self.doc.GetVariable("VIEWCTR"), self.center, "视图中心")

    def prepare(self, plan, cid):
        root = Path(os.getenv("GUIDEMOUSE_DRAWING_DIR", str(course.ROOT.parent / "Drawings"))).resolve()
        root.mkdir(parents=True, exist_ok=True)
        path = root / ("GM-" + cid[:12] + ".dwg")
        if path.exists():
            raise RuntimeError("Refusing to overwrite an existing drawing.")
        self.new_drawing(55)
        d = self.doc
        self.guard()
        (x, u), (y, v) = bounds(plan)
        w, h = d.GetVariable("SCREENSIZE")
        zoom = max(65, (v - y + 12) * 1.5, (u - x + 25) * h / w * 1.5)
        if h / zoom < 2.5:
            raise ValueError("Plan too large for 1 mm snap. Enlarge the viewport or reduce drawing extent.")
        self.app.ZoomCenter(array(((x + u) / 2, (y + v) / 2, 0)), zoom)
        self.hold(0.25)
        self.bind()
        for name, col, weight in ((EDGE, 7, 50), (FINE, 2, 25)):
            self.pin()
            layer = d.Layers.Add(name)
            layer.color = col
            layer.Lineweight = weight
        self.lettering()
        for k, val in dict(
            SNAPUNIT=(1.0, 1.0),
            GRIDUNIT=(10.0, 10.0),
            SNAPBASE=(0.0, 0.0),
            SNAPMODE=0,
            UCSICON=1,
            GRIDMODE=0,
            ORTHOMODE=0,
            DIMDEC=0,
            DIMASZ=2.5,
            DIMEXO=1.0,
            DIMEXE=2.0,
            DIMGAP=0.8,
            DIMTAD=1,
            DIMTIH=0,
            DIMTOH=0,
            DIMPOST="<>",
            DIMSCALE=1.0,
            DIMLFAC=1.0,
        ).items():
            self.setting(k, val)
        self.pin()
        if path.exists() or d.ModelSpace.Count or d.GetVariable("DWGTITLED"):
            raise RuntimeError("Expected a fresh empty drawing.")
        d.SaveAs(str(path))
        self.drawing = d.Name
        self.bind()
        if Path(d.FullName).resolve() != path or not d.Saved:
            raise RuntimeError("SaveAs failed.")
        return str(path)

    def attach_plan(self, c):
        self.guard()
        if not self.app.Documents.Count or not self.app.GetAcadState().IsQuiescent:
            raise RuntimeError("Open the saved drawing in AutoCAD and finish the current command.")
        self.doc = d = self.app.ActiveDocument
        if not d.GetVariable("DWGTITLED"):
            raise RuntimeError("wrong_document: select the saved drawing.")
        verify_file(c, d.FullName)
        self.bind()
        if not d.Saved and not c["uncertain"]:
            raise RuntimeError("Unsaved edits in this DWG. Do not overwrite them.")
        self.verify_style(d.TextStyles.Item("GM-Title"))
        if d.GetVariable("DIMTXSTY") != "GM-Title" or abs(d.GetVariable("DIMLFAC") - 1) > 1e-8:
            raise RuntimeError("Dimension setup changed.")
        equal(d.GetVariable("SNAPUNIT"), (1.0, 1.0), "捕捉间距")
        equal(d.GetVariable("SNAPBASE"), (0.0, 0.0), "捕捉基点")
        (x, u), (y, v) = bounds(c["steps"])
        if self.view[2] < 2.5 or not self.inside((x, y)) or not self.inside((u, v)):
            raise RuntimeError(
                "Reframe the whole part on screen, including dimensions, with sufficient zoom."
            )
        verify_prefix(d.ModelSpace, c)

    def choose_tools(self, items):
        labels = sorted({TOOLS[it["op"]] for it in items})
        self.pin()
        self.request("screenshot", x=0, y=80, x2=340, y2=225)
        self.tools = buttons(course.controls(self.request, labels), labels)
        self.pin()

    def draw_one(self, it, edge):
        op = it["op"]
        a, b, r, at = (it.get(k) for k in ("a", "b", "r", "at"))
        self.layer(FINE if op in ("dim", "diameter") else EDGE)
        pitch = it.get("pitch", False)
        self.setting("SNAPMODE", int(op in ("rect", "circle", "line") or pitch))
        self.snap(1 if op == "dim" and not edge and not pitch else 0)
        if op in ("dim", "diameter"):
            qty = it.get("quantity", 1)
            marker = (str(qty) + "x" if qty > 1 else "") + "%%c"
            self.setting("DIMPOST", marker + "<>" if op == "diameter" else "<>")
        self.tool(
            TOOLS[op],
            it.get("text")
            or {
                "rect": "点矩形主按钮。用两个对角点确定轮廓。",
                "line": "点直线，依次选两个端点。",
                "circle": "点圆的上半部，指定圆心和半径。",
                "dim": "用两个已核对的圆心坐标标孔距。"
                if pitch
                else ("选智能标注，直接量整条边。" if edge else "用标注工具捕捉两个端点。"),
                "diameter": "用标注工具点圆周，量直径。",
            }[op],
        )
        if op in ("rect", "line"):
            self.action(a, "定起点", f"按 1 mm 栅格捕捉 ({a[0]}, {a[1]})。")
            self.action(
                b, "定对角点" if op == "rect" else "定终点", f"移到 ({b[0]}, {b[1]})，点一下。", "trace"
            )
            if op == "line":
                self.end()
        elif op == "circle":
            self.action(a, "找圆心", f"对准 ({a[0]}, {a[1]})，单击定圆心。")
            self.length(
                (a[0] + r, a[1]), r, f"直径 {2 * r} mm，输入半径 {r} 再回车。", "指定半径", "CIRCLE"
            )
        else:
            if edge:
                point = tuple((x + y) / 2 for x, y in zip(a, b, strict=True))
                self.action(point, "选轮廓边", "点线段中部，CAD 会读取这条边的两个端点。")
            elif pitch:
                self.action(a, "第一个圆心", f"用 1 mm 栅格定位 ({a[0]}, {a[1]})。")
                self.action(b, "第二个圆心", f"对准 ({b[0]}, {b[1]})，量两孔中心距。")
            elif op == "dim":
                self.action(a, "第一个端点", "把鼠标靠近端点，等绿色方框出现。", marker=a)
                self.action(b, "第二个端点", "对准另一端的捕捉标记。", marker=b)
            else:
                dist = math.dist(a, at)
                p = tuple(x + (y - x) * r / dist for x, y in zip(a, at, strict=True))
                self.action(p, "选圆周", "点圆周上的线，避免点在圆心。")
            self.action(at, "放置尺寸", "把标注拉到轮廓外，单击确认。", "trace")
            self.end("DIM")
        self.wait_command("")

    def execute(self, c, limit):
        start = c["done"]
        items = c["steps"][start : start + limit]
        if not items or c["uncertain"]:
            raise ValueError("No confirmed next action.")
        edges = [one_edge(it, c["steps"][:i]) for i, it in enumerate(c["steps"])]
        costs = [COST[it["op"]] - int(edge) for it, edge in zip(c["steps"], edges, strict=True)]
        self.total_steps = sum(costs)
        self.idx = sum(costs[:start])
        self.clicks = self.snaps = 0
        self.choose_tools(items)
        for it in items:
            d = self.doc
            self.pin()
            verify_file(c, d.FullName)
            verify_prefix(d.ModelSpace, c)
            if not d.Saved or d.GetVariable("CMDACTIVE"):
                raise RuntimeError("Unexpected change. No action sent.")
            self.saved_osmode = d.GetVariable("OSMODE")
            self.changed_osmode = None
            c["uncertain"] = True
            c["original_osmode"] = self.saved_osmode
            course._save(c)
            try:
                self.draw_one(it, edges[c["done"]])
                self.count(c["done"] + 1)
                row = signature(d.ModelSpace.Item(c["done"]), it)
            finally:
                try:
                    if (
                        self.changed_osmode is not None
                        and self.app.ActiveDocument.Name == self.drawing
                        and d.GetVariable("OSMODE") == self.changed_osmode
                    ):
                        d.SetVariable("OSMODE", com.VARIANT(pythoncom.VT_I2, self.saved_osmode))
                except (AttributeError, pythoncom.com_error):
                    # During a native command AutoCAD may reject all COM reads.
                    # Preserve the original snap/focus exception and the armed checkpoint.
                    if not self.command:
                        raise
            self.setting("SNAPMODE", 0)
            if it["op"] == "diameter":
                self.setting("DIMPOST", "<>")
            self.pin()
            verify_file(c, d.FullName)
            d.Save()
            if not d.Saved:
                raise RuntimeError("Save not confirmed.")
            c["rows"].append(row)
            c.update(done=c["done"] + 1, uncertain=False, file_sha256=fingerprint(c["path"]))
            course._save(c)
        (x, u), (y, v) = bounds(c["steps"])
        self.rejoining = True
        self.pin()
        verify_prefix(self.doc.ModelSpace, c)
        # The dock and command prompt occupy the lower edge after a reopen.
        # A non-clicking caption cannot invalidate an acknowledged DWG save.
        warning = None
        try:
            left, top, right, bottom = self.bounds
            k = self.view[2]
            self.note(
                (self.center[0] - 0.38 * (right - left) / k, self.center[1] + 0.12 * (bottom - top) / k),
                "已保存 DWG",
                f"已核对 {c['done']} / {len(c['steps'])} 个图元。",
                ((x, y), (u, v)),
            )
        except (RuntimeError, AttributeError, pythoncom.com_error) as exc:
            warning = f"Drawing saved. Final caption interrupted. Inspect before continuing: {exc}"
        return dict(
            describe(c),
            **({"notice": warning} if warning else {}),
            saved=True,
            batch=dict(
                done_before=start,
                confirmed_count=len(items),
                confirmed_steps=list(range(start + 1, c["done"] + 1)),
            ),
            measurements=c["rows"],
            dynamic_radii=self.fields,
            clicks=self.clicks,
            snaps=self.snaps,
        )


def run(request, action, name=None, course_id=None, steps=None, limit=12, ticket=None, verdict=None):
    with course._lock():
        session = course._session(request)
        if session[0] != "shared":
            raise RuntimeError("Requires a shared GuideMouse session and permission for real CAD input.")
        user = ctypes.windll.user32
        user.SetThreadDpiAwarenessContext.restype = ctypes.c_void_p
        prev = user.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))
        pythoncom.CoInitialize()
        try:
            lesson = Drawing(request)
            lesson.guard()
            if action == "new":
                if not name or not steps or course_id:
                    raise ValueError("Supply name and items for a new lesson.")
                exists = course._catalog(name)
                if exists["courses"]:
                    return dict(exists, state="already_exists")
                cid = secrets.token_hex(16)
                path = lesson.prepare(steps, cid)
                c = dict(
                    format=1,
                    course_id=cid,
                    name=name,
                    view=course.foreground(),
                    pointer="shared",
                    steps=steps,
                    done=0,
                    uncertain=False,
                    kind="cad_draft",
                    rows=[],
                    watch=None,
                    path=path,
                    file_sha256=fingerprint(path),
                )
                course._save(c)
            else:
                c = select(name, course_id)
                if action == "check":
                    TICKETS.pop(c["course_id"], None)
                else:
                    consume(c, session, course.foreground(), action, ticket)
                lesson.attach_plan(c)
            if action == "resume":
                return lesson.execute(c, limit)
            if action == "resolve":
                if not c["uncertain"] or verdict != "not_applied":
                    raise ValueError("Only a verified, absent object can be cleared.")
                if not lesson.doc.Saved:
                    raise RuntimeError("Unsaved changes. Verify the original saved file before resolving.")
                c["uncertain"] = False
                course._save(c)
                return describe(c)
            if action not in ("new", "check"):
                raise ValueError("Invalid operation.")
            if c["done"] == len(c["steps"]):
                return dict(describe(c), allowed="none", saved=True)
            allowed = "resolve" if c["uncertain"] else "resume"
            return dict(
                describe(c),
                allowed=allowed,
                ticket=issue(c, session, course.foreground(), allowed),
                upcoming=c["steps"][c["done"] : c["done"] + 12],
                verification="dwg_and_geometry",
                reopened=c["view"]["pid"] != lesson.pid,
            )
        finally:
            pythoncom.CoUninitialize()
            if prev:
                user.SetThreadDpiAwarenessContext(ctypes.c_void_p(prev))
