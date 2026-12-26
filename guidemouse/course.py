"""Durable, application-independent progress for ordinary GuideMouse steps."""

from __future__ import annotations

import ctypes
import hashlib
import json
import os
import re
import secrets
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path

import win32api
import win32crypt
import win32event
import win32gui
import win32process

ROOT = Path(os.environ["LOCALAPPDATA"]) / "GuideMouse" / "courses"
TICKETS = {}
TTL = 120


def foreground(*, embedded=False):
    user = ctypes.windll.user32
    user.SetThreadDpiAwarenessContext.restype = ctypes.c_void_p
    previous = user.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))
    try:
        hwnd = win32gui.GetForegroundWindow()
        if not hwnd or win32gui.IsIconic(hwnd) or not win32gui.IsWindowVisible(hwnd):
            raise ValueError("Bring the teaching window to the foreground.")
        # An embedded ribbon can temporarily be the foreground HWND. Only
        # read-only guidance opts in. GA_ROOT excludes owned dialogs/popups.
        if embedded and win32gui.GetWindowLong(hwnd, -16) & 0x40000000:
            parent = win32gui.GetAncestor(hwnd, 2)
            if not parent or not win32gui.IsChild(parent, hwnd) or not win32gui.IsWindowVisible(parent):
                raise ValueError("The active control no longer belongs to a visible window.")
            hwnd = parent
        _, pid = win32process.GetWindowThreadProcessId(hwnd)
        proc = win32api.OpenProcess(0x410, False, pid)
        try:
            exe = win32process.GetModuleFileNameEx(proc, 0)
            birth = str(win32process.GetProcessTimes(proc)["CreationTime"])
        finally:
            proc.Close()
        title = win32gui.GetWindowText(hwnd)
        if not title or len(title) > 1023:
            raise ValueError("A stable window title is required.")
        return dict(
            hwnd=hwnd,
            pid=pid,
            birth=birth,
            app=exe,
            title=title,
            rect=list(win32gui.GetWindowRect(hwnd)),
            dpi=user.GetDpiForWindow(ctypes.c_void_p(hwnd)),
            screen=[user.GetSystemMetrics(i) for i in (0, 1)],
        )
    finally:
        if previous:
            user.SetThreadDpiAwarenessContext(ctypes.c_void_p(previous))


@contextmanager
def _lock():
    # Serialise read/consume/write across clients, including an old job winding down after F9.
    handle = win32event.CreateMutex(None, False, r"Local\GuideMouse.CourseStore")
    try:
        if win32event.WaitForSingleObject(handle, 0) not in (0, 0x80):
            raise RuntimeError("Course busy. Do not resend input.")
        try:
            yield
        finally:
            win32event.ReleaseMutex(handle)
    finally:
        handle.Close()


def _path(cid):
    if not re.fullmatch("[0-9a-f]{32}", cid or ""):
        raise ValueError("Choose an exact course_id from list.")
    return ROOT / (cid + ".bin")


def _save(c):
    c.update(revision=secrets.token_hex(12), updated=time.time_ns())
    raw = json.dumps(c, ensure_ascii=False, separators=(",", ":")).encode()
    blob = win32crypt.CryptProtectData(raw, "GuideMouse", None, None, None, 1)
    ROOT.mkdir(parents=True, exist_ok=True)
    path = _path(c["course_id"])
    f = tempfile.NamedTemporaryFile(dir=ROOT, delete=False)
    tmp = Path(f.name)
    try:
        with f:
            f.write(blob)
            f.flush()
            os.fsync(f.fileno())
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


def _load(cid):
    path = _path(cid)
    try:
        c = json.loads(win32crypt.CryptUnprotectData(path.read_bytes(), None, None, None, 1)[1])
        if c["course_id"] != cid or c["format"] != 1:
            raise ValueError()
        return c
    except Exception:
        raise ValueError("Course missing or unreadable. No input sent.") from None


def _summary(c, *, preview=False):
    n = c["done"]
    steps = c["steps"]

    def label(s):
        return {
            k: s[k]
            for k in (
                "op",
                "title",
                "text",
                "x",
                "y",
                "x2",
                "y2",
                "keys",
                "target",
                "control",
                "check",
                "button",
                "ticks",
            )
            if k in s
        }

    return dict(
        **_index_entry(c),
        watch=c["watch"],
        **({"upcoming": [label(step) for step in steps[n : n + 12]]} if preview else {}),
        last=label(steps[n - 1]) if n else None,
        next=label(steps[n]) if n < len(steps) else None,
    )


def _index_entry(c):
    # Do not put lesson captions, coordinates, key chords or tickets into discovery results.
    n, total = c["done"], len(c["steps"])
    return dict(
        course_id=c["course_id"],
        **({"tool": "cad_draft"} if c.get("kind") == "cad_draft" else {}),
        name=c["name"],
        application=Path(c["view"]["app"]).name,
        pointer=c["pointer"],
        done=n,
        total=total,
        next_step=n + 1 if n < total else None,
        uncertain=c["uncertain"],
        state="uncertain" if c["uncertain"] else "complete" if n == total else "ready",
    )


def _catalog(name=None, *, document=None, pointer=None):
    items = []
    unavailable = 0
    for path in ROOT.glob("*.bin"):
        try:
            c = _load(path.stem)
            if name is not None and c["name"] != name:
                continue
            if document is not None and not _same_document(c["view"], document):
                continue
            if pointer is not None and c["pointer"] != pointer:
                continue
            items.append((c["updated"], _index_entry(c)))
        except (KeyError, TypeError, ValueError):
            unavailable += 1
    return {
        "courses": [s for _, s in sorted(items, key=lambda row: row[0], reverse=True)],
        "unreadable": unavailable,
    }


def _session(request):
    s = request("status")
    if not s["active"] or s.get("paused") or s.get("interruption"):
        raise RuntimeError("Start or inspect the paused session first.")
    return (s["pointer"], s["connection"]["generation"], s["session"])


def _matches(a, b):
    # Some MDI editors append a dirty marker without changing the active document.
    def clean(v):
        return {**v, "title": re.sub(r"\*(?=\]?$)", "", v["title"])}

    return clean(a) == clean(b)


def _same_document(old, view):
    return old["app"] == view["app"] and _matches(old, {**old, "title": view["title"]})


def _observe(request, c, view):
    box = c["watch"]
    if not box:
        return None
    x, y, r, b = view["rect"]
    if not (x <= box["x"] < box["x2"] <= r and y <= box["y"] < box["y2"] <= b):
        raise ValueError("Watch area outside target. Restore original window position.")
    image = request("screenshot", **box)
    if foreground() != view:
        raise RuntimeError("Window changed during inspection. Check again.")
    return hashlib.sha256(image.data.encode("ascii")).hexdigest()


def _review(request, c, session):
    cid = c["course_id"]
    TICKETS.pop(cid, None)
    if c["pointer"] != session[0]:
        return dict(_index_entry(c), state="wrong_pointer")
    view = foreground()
    old = c["view"]
    if not _same_document(old, view):
        return dict(_index_entry(c), state="wrong_document")
    info = _summary(c, preview=True)
    changed = not _matches(old, view)
    digest = None if changed else _observe(request, c, view)
    drift = changed or digest != c["digest"]
    action = "resolve" if c["uncertain"] else "revise" if drift or info["next"] is None else "resume"
    token = secrets.token_urlsafe(20)
    TICKETS[cid] = (token, time.monotonic() + TTL, session, c["revision"], view, digest, action)
    return dict(
        info,
        ticket=token,
        allowed=action,
        verification="layout_changed"
        if changed
        else "region_changed"
        if drift
        else "window_and_region"
        if c["watch"]
        else "window_only",
        review_required=drift or c["uncertain"] or not c["watch"],
        guidance=(
            "Inspect the actual effect, then resolve. Never guess or resend."
            if c["uncertain"]
            else "Inspect the new layout, then revise with fresh remaining steps."
            if changed
            else "Inspect live content. If only a preview changed, revise with a different stable watch and reviewed=true to keep all steps. Otherwise replace remaining steps."
            if drift
            else "Inspect the steps before acting."
        ),
        state="changed" if drift and not c["uncertain"] else info["state"],
    )


def _consume(request, c, action, ticket, session, moving_watch=False):
    row = TICKETS.pop(c["course_id"], None)
    if (
        not row
        or row[0] != ticket
        or row[1] < time.monotonic()
        or row[2] != session
        or row[3] != c["revision"]
    ):
        raise ValueError("Expired or used ticket. Check the course again.")
    _, _, _, _, view, digest, allowed = row
    if action != allowed and not (action == "revise" and allowed == "resume"):
        raise ValueError(f"No input sent. Check again and use allowed={allowed}.")
    if view != foreground() or (
        not moving_watch and _matches(c["view"], view) and _observe(request, c, view) != digest
    ):
        raise ValueError("Window or watched content changed. Check again.")
    return view


def controls(request, labels):
    found = request("locate_controls", labels=[label.strip() for label in labels])["tools"]
    # A split control may have a parent, a default action and a dropdown.
    # Keep distinct subregions but collapse identical accessibility wrappers.
    result = {}
    for label, boxes in found.items():
        result[label] = []
        for box in boxes:
            if box not in result[label]:
                result[label].append(box)
    return result


def _on_control(request, step):
    name = step["control"].strip()
    hits = controls(request, [name])
    return any(
        box["left"] <= step["x"] < box["right"] and box["top"] <= step["y"] < box["bottom"]
        for label, boxes in hits.items()
        if label.casefold() == name.casefold()
        for box in boxes
    )


def _perform(request, step, index, total, view):
    s = dict(step)
    s.pop("control", None)
    check = s.pop("check", None)
    common = dict(step=index, total=total, expectedWindow=view["hwnd"], expectedTitle=view["title"])
    if check or s.get("target") or s["op"] == "fill":
        if check:
            box = dict(check)
            box["wait_for"] = box.pop("label").strip()
        elif s.get("target"):
            w, h = view["screen"]
            box = dict(
                x=max(0, s["x"] - 150),
                y=max(0, s["y"] - 36),
                x2=min(w, s["x"] + 150),
                y2=min(h, s["y"] + 36),
            )
        if check or s.get("target"):
            result, _ = request("guarded", steps=[s], capture=True, **common, **box)
            if result.get("state") != ("matched" if check else "completed"):
                return "target_missed" if result.get("completed") == 0 else "unconfirmed"
        else:
            request("sequence", steps=[s], capture=False, **common)
    else:
        op = s.pop("op")
        request(op, **s, **common)
    return "ok"


def _play(request, c, view, session, limit):
    for offset in range(limit):
        i = c["done"]
        if i == len(c["steps"]):
            break
        step = c["steps"][i]
        if _session(request) != session or foreground() != view:
            return dict(_summary(c), state="changed")
        physical = c["pointer"] == "shared" and step["op"] in {
            "hover",
            "click",
            "fill",
            "scroll",
            "drag",
            "hotkey",
        }
        if step.get("control"):
            if not _on_control(request, step):
                return dict(_summary(c), state="control_missed")
            if _session(request) != session or foreground() != view:
                return dict(_summary(c), state="changed")
        # The ticket only checked the first frame. A delayed dialog can appear
        # after a successful step or while UI Automation is locating a control.
        if physical and c["watch"] and (offset or step.get("control")):
            if _observe(request, c, view) != c["digest"]:
                return dict(_summary(c), state="changed", verification="region_changed")
            if _session(request) != session or foreground() != view:
                return dict(_summary(c), state="changed")
        # Persist BEFORE any possible input. Process death leaves an explicit, non-replayable step.
        if physical:
            c["uncertain"] = True
            _save(c)
        result = _perform(request, step, i + 1, len(c["steps"]), view)
        if result == "target_missed":
            c["uncertain"] = False
            _save(c)
            return dict(_summary(c), state=result)
        after = foreground()
        if result != "ok" or not _matches(view, after):
            return dict(_summary(c), state="uncertain" if physical else "changed")
        view = after
        c.update(
            done=i + 1,
            uncertain=False,
            view=view,
            digest=_observe(request, c, view) if c["watch"] else None,
        )
        _save(c)
        if step["op"] == "fill" and not step.get("check"):
            break
    return _summary(c)


def run(request, opts):
    action = opts["action"]
    cid = opts["course_id"]
    steps = opts["steps"]
    watch = opts["watch"]
    with _lock():
        if action == "list":
            return _catalog(opts.get("name"))
        if action == "forget":
            _path(cid).unlink()
            TICKETS.pop(cid, None)
            return {"forgotten": cid}
        session = _session(request)
        if action == "new":
            if not opts["name"] or not steps or cid:
                raise ValueError("Provide name and steps for a new course.")
            view = foreground()
            # A lost reply to new() must not fork or reset a lesson. Distinct
            # documents can still have the same name. Never choose by recency.
            existing = _catalog(opts["name"], document=view, pointer=session[0])
            if existing["courses"]:
                for item in existing["courses"]:
                    TICKETS.pop(item["course_id"], None)
                return dict(
                    existing,
                    state="already_exists",
                    guidance="No course created. Check the original by ID. Use a distinct name for a new lesson.",
                )
            c = dict(
                format=1,
                course_id=secrets.token_hex(16),
                name=opts["name"],
                view=view,
                pointer=session[0],
                steps=steps,
                done=0,
                uncertain=False,
                watch=watch,
            )
            c["digest"] = _observe(request, c, view)
            _save(c)
            return _review(request, c, session)
        if action == "check" and not cid and opts.get("name"):
            matches = _catalog(opts["name"])
            if len(matches["courses"]) != 1:
                return dict(matches, state="ambiguous" if matches["courses"] else "not_found")
            cid = matches["courses"][0]["course_id"]
        c = _load(cid)
        if c.get("kind") == "cad_draft":
            raise ValueError("Saved metric DWG. Use cad_draft(check) to verify the drawing and geometry.")
        if action == "check":
            if opts.get("name") and c["name"] != opts["name"]:
                raise ValueError("Course name and ID do not match. No input sent.")
            return _review(request, c, session)
        moving_watch = (
            action == "revise" and bool(opts.get("reviewed")) and watch is not None and watch != c["watch"]
        )
        view = _consume(request, c, action, opts["ticket"], session, moving_watch)
        if action == "resume":
            before = c["done"]
            result = _play(request, c, view, session, opts["limit"])
            # Pending.step is the live cursor, not a count of acknowledged effects.
            # Count only committed checkpoints, including when a batch stops early.
            after = result["done"]
            result["batch"] = {
                "done_before": before,
                "confirmed_count": after - before,
                "confirmed_steps": list(range(before + 1, after + 1)),
            }
            return result
        if action == "resolve":
            if opts["verdict"] not in ("applied", "not_applied"):
                raise ValueError("Inspect the live result before resolving this step.")
            c["done"] += int(opts["verdict"] == "applied")
            c["uncertain"] = False
            # Preserve old layout on drift. Resolution cannot re-authorise outdated coordinates.
            if _matches(view, c["view"]):
                c["digest"] = _observe(request, c, view)
        elif action == "revise":
            if not steps and moving_watch and _matches(c["view"], view):
                steps = c["steps"][c["done"] :]
            if not steps or c["done"] + len(steps) > 500:
                raise ValueError("Supply new remaining steps. Up to 500 steps in total.")
            c.update(steps=c["steps"][: c["done"]] + steps, view=view, watch=watch or c["watch"])
            c["digest"] = _observe(request, c, view)
        else:
            raise ValueError("Unsupported course action.")
        _save(c)
        return _summary(c)
