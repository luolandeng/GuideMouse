"""Test the real panel-overlap case. No clicks, keyboard input or geometry changes."""

import ctypes as c
import sys
from pathlib import Path

import win32api as api
import win32com.client as com
import win32gui as gui

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from guidemouse.bridge import Renderer

u = c.windll.user32
u.SetProcessDPIAware()
app = com.GetActiveObject("AutoCAD.Application")
hw = app.HWND


def guard():
    assert (
        u.GetForegroundWindow() == hw
        and app.GetAcadState().IsQuiescent
        and app.ActiveDocument.GetVariable("CMDACTIVE") == 0
    )


assert (api.GetTickCount() - api.GetLastInputInfo()) & 0xFFFFFFFF > 15000
guard()
host = Renderer()
original = gui.GetCursorPos()
try:
    s, _, panel = host._exchange("start", {"pointer": "shared"})
    left, t, r, b = gui.GetWindowRect(panel)
    target = ((left + r) // 2, (t + b) // 2)
    assert gui.GetAncestor(gui.WindowFromPoint(target), 2) == panel
    guard()

    def place(point, last):
        guard()
        status = host.request("cad_restore", owner=hw, x=point[0], y=point[1], x2=last[0], y2=last[1])
        return status["restore_result"]

    res = place(target, original)
    print("covered:", res)
    assert res == "returned" and gui.GetCursorPos() == target
    assert place(original, original) == "operator" and gui.GetCursorPos() == target
    print("PASS manual override prevention")
    assert place(original, target) == "returned" and gui.GetCursorPos() == original
    print("PASS pointer returned with and without dock over destination")
finally:
    host.request("stop")
    host.close()
    if u.GetForegroundWindow() == hw and gui.GetCursorPos() == target:
        api.SetCursorPos(original)
