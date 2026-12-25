"""Live Win32 assertions, restricted to a blank fixture and its real GuideMouse panel."""

from __future__ import annotations

import ctypes
import os
import sys
import time
import tkinter as tk
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import win32api as api
import win32gui as gui
import win32process
from PIL import ImageGrab

home = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(home))
from guidemouse.bridge import Renderer, Stopped

qa = home.parent / "artifacts" / "qa"
u = ctypes.windll.user32
u.SetProcessDPIAware()
if (api.GetTickCount() - api.GetLastInputInfo()) & 0xFFFFFFFF < 15000:
    raise SystemExit("Desktop recently active. No input sent.")
original = gui.GetCursorPos()
test = Renderer()
root = tk.Tk()
root.overrideredirect(True)
root.title("GuideMouse · 面板验证")
sw, sh = u.GetSystemMetrics(0), u.GetSystemMetrics(1)
root.geometry("%dx%d+0+0" % (sw, sh))
pad = tk.Canvas(root, bg="#182330", highlightthickness=0)
pad.pack(fill="both", expand=True)
x, y = sw // 2, sh // 2
for i in range(12, sw, 42):
    pad.create_line(i, 0, i, sh, fill="#202D3E", width=1)
for j in range(12, sh, 42):
    pad.create_line(0, j, sw, j, fill="#202D3E", width=1)
pad.create_line(x - 20, y, x + 20, y, fill="#8C9CB8", width=2)
pad.create_line(x, y - 20, x, y + 20, fill="#8C9CB8", width=2)
root.update()
root.focus_force()
root.update()
fixture = gui.GetForegroundWindow()
assert win32process.GetWindowThreadProcessId(fixture)[1] == os.getpid()
panel = 0
events = []
root.bind("<Button-1>", lambda e: events.append(("click", e.x, e.y)))
root.bind("<ButtonRelease-1>", lambda e: events.append(("release", e.x, e.y)))
root.bind("<Key>", lambda e: events.append(("key", e.keycode)))


def tick(t=0.1):
    end = time.monotonic() + t
    while time.monotonic() < end:
        root.update()
        time.sleep(0.006)
    root.update()


def check():
    if not gui.GetForegroundWindow():
        tick(0.13)
    assert gui.GetForegroundWindow() in (panel, fixture), (
        "unexpected foreground",
        gui.GetForegroundWindow(),
        fixture,
        panel,
    )
    assert gui.IsWindow(panel) and gui.IsWindowVisible(panel), status()
    assert win32process.GetWindowThreadProcessId(panel)[1] == test.process_id


def assert_focused():
    check()
    assert gui.GetForegroundWindow() == panel, "panel input lost focus"


def click(name):
    check()
    pos = {
        "input": (138, 99),
        "send": (480, 99),
        "review": (578, 99),
        "step": (683, 98),
        "teach": (247, 47),
        "fast": (334, 47),
        "speed": (417, 47),
        "pause": (528, 47),
        "stop": (638, 47),
        "fold": (724, 47),
    }[name]
    a, b, r, z = gui.GetWindowRect(panel)
    folded = name == "fold" and status()["compact"]
    if folded:
        pos = (pos[0] - 258, pos[1])
    k = (r - a) / (518 if folded else 776)
    target = (round(a + pos[0] * k), round(b + pos[1] * k))
    assert gui.GetAncestor(gui.WindowFromPoint(target), 2) == panel, (name, target, panel)
    api.SetCursorPos(target)
    tick(0.08)
    check()
    assert gui.GetCursorPos() == target
    api.mouse_event(2, 0, 0, 0, 0)
    try:
        tick(0.028)
        tick(0.015)
    finally:
        api.mouse_event(4, 0, 0, 0, 0)
    tick(0.22)
    if os.getenv("TRACE"):
        info = status()
        print(name, gui.GetForegroundWindow(), info["paused"], info["active"], info["reason"])


class K(ctypes.Structure):
    _fields_ = [
        ("kind", ctypes.c_uint32),
        ("pad", ctypes.c_uint32),
        ("vk", ctypes.c_uint16),
        ("scan", ctypes.c_uint16),
        ("flags", ctypes.c_uint32),
        ("tail", ctypes.c_char * 24),
    ]


assert ctypes.sizeof(K) == 40


def type_to_panel(value, enter=True):
    assert_focused()
    for ch in value:
        assert_focused()
        keys = (K * 2)(K(1, 0, 0, ord(ch), 4), K(1, 0, 0, ord(ch), 6))
        assert u.SendInput(2, keys, 40) == 2
        tick(0.012)
    if enter:
        assert_focused()
        api.keybd_event(13, 0, 0, 0)
        api.keybd_event(13, 0, 2, 0)
        tick(0.16)


def status():
    return test.request("status")


def shot(file):
    check()
    tick(0.22)
    assert gui.GetForegroundWindow() in (panel, fixture)
    box = gui.GetWindowRect(panel)
    ImageGrab.grab(box, include_layered_windows=True).save(qa / (file + ".png"))


def state(predicate, limit=5):
    start = time.monotonic()
    while time.monotonic() - start < limit:
        tick(0.025)
        s = status()
        if predicate(s):
            return s
    raise AssertionError(s)


def begin(pointer="virtual"):
    global panel
    a, _, panel = test._exchange("start", {"pointer": pointer})
    tick(0.24)
    check()


pool = ThreadPoolExecutor(max_workers=2)
try:
    begin()
    before = gui.GetCursorPos()
    job = pool.submit(
        test.request,
        "sequence",
        capture=False,
        steps=[
            dict(op="move", x=x, y=y, text="先找到十字中心。", seconds=1, title="定位圆心"),
            dict(op="drag", x=x, y=y, x2=x + 305, y2=y, text="向右画外圆。", shape="circle", seconds=0.5),
            dict(
                op="drag",
                x=x,
                y=y,
                x2=x + 154,
                y2=y,
                text="回到同一圆心，向右画内圆。",
                shape="circle",
                seconds=1,
            ),
        ],
    )
    state(lambda s: s["phase"] == "explaining")
    assert before == gui.GetCursorPos()
    shot("panel-before")
    click("pause")
    assert status()["paused"]
    shot("panel-after")
    click("fast")
    assert status()["mode"] == "fast"
    click("teach")
    assert status()["mode"] == "teach"
    click("speed")
    assert status()["speed"] == 1.5
    click("review")
    assert status()["pause_reason"] == "review"
    shot("panel-review")
    click("step")
    assert status()["manual"]
    click("input")
    type_to_panel("慢一点")
    assert status()["speed"] == 1
    click("input")
    type_to_panel("大字")
    assert status()["font"] == "large"
    click("input")
    type_to_panel("为什么要保持同一个圆心？", False)
    shot("panel-input")
    click("send")
    assert status()["feedback"] == "为什么要保持同一个圆心？"
    click("input")
    type_to_panel("怎么检查它们同心？")
    assert status()["notes"] == ["为什么要保持同一个圆心？", "怎么检查它们同心？"]
    test.request("reply", text="看两个圆的中心点是否重合。")
    assert status()["paused"]
    print("PASS Chinese input, two in-session questions, response, caption size, pause, mode and replay")
    click("pause")
    s = state(lambda s: s["paused"] and s["step"] == 2)
    assert s["completed"] == 1
    click("pause")
    state(lambda s: s["paused"] and s["step"] == 3)
    click("step")
    state(lambda s: not s["busy"])
    assert job.result(2)["completed"] == 3
    assert not events, events
    click("fold")
    assert status()["compact"]
    shot("panel-collapsed")
    click("fold")
    assert not status()["compact"]
    click("stop")
    assert not status()["active"]
    print("PASS manual confirmation, unique execution, fold, no leakage into underlying app, panel stop")
    assert gui.GetForegroundWindow() == fixture
    api.SetCursorPos((x - 40, y))
    begin("shared")
    job = pool.submit(test.request, "click", x=x, y=y, text="接管鼠标，暂停后继续。", seconds=1.35)
    state(lambda s: s["phase"] == "explaining")
    api.SetCursorPos((x + 64, y))
    s = state(lambda s: s["paused"])
    assert s["pause_reason"] == "takeover" and not events
    click("pause")
    state(lambda s: not s["busy"])
    assert job.result(2)["completed"] == 1
    assert events == [("click", x, y), ("release", x, y)], events
    print("PASS user takeover triggers pause, resume glides back, exactly one real click")
    job = pool.submit(
        test.request, "drag", x=x, y=y, x2=x + 373, y2=y, text="停止时必须释放。", seconds=0.1
    )
    state(lambda s: s["phase"] == "drag")
    test.request("stop")
    try:
        job.result(1)
    except Stopped:
        pass
    else:
        raise AssertionError("drag did not stop")
    tick()
    assert not api.GetAsyncKeyState(1) & 0x8000 and events[-1][0] == "release", events
    print("PASS emergency stop midway through real drag releases button")
finally:
    test.request("stop")
    test.close()
    if gui.GetForegroundWindow() == fixture:
        api.SetCursorPos(original)
    root.destroy()
    pool.shutdown(False)
