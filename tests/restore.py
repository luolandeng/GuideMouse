"""Exercise the real, no-click cursor return policy over the dock and its underlying test pad."""

import ctypes as c
import os
import sys
import time
import tkinter as tk
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import win32api as api
import win32gui as gui
import win32process

base = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(base))
from guidemouse.bridge import Renderer

u = c.windll.user32
u.SetProcessDPIAware()
if (api.GetTickCount() - api.GetLastInputInfo()) & 0xFFFFFFFF < 15000:
    raise SystemExit("Desktop recently active.")
original = gui.GetCursorPos()
root = tk.Tk()
root.overrideredirect(True)
width, height = u.GetSystemMetrics(0), u.GetSystemMetrics(1)
root.geometry(f"{width}x{height}+0+0")
root.config(bg="#E5ECF7")
tk.Label(root, text="GuideMouse · 指针归位检查", font=("Microsoft YaHei UI", 18), bg="#E5ECF7").pack(
    pady=100
)
root.update()
root.focus_force()
for _ in range(18):
    root.update()
    time.sleep(0.018)
hw = u.GetForegroundWindow()
assert win32process.GetWindowThreadProcessId(hw)[1] == os.getpid()
host = Renderer()
pool = ThreadPoolExecutor(max_workers=1)
x, y = width // 2, height // 2


def invoke(**kw):
    job = pool.submit(host.request, "cad_restore", owner=hw, **kw)
    while not job.done():
        root.update()
        time.sleep(0.01)
    return job.result()


try:
    a, _, panel = host._exchange("start", {"pointer": "shared"})
    left, t, r, b = gui.GetWindowRect(panel)
    target = ((left + r) // 2, (t + b) // 2)
    assert gui.GetAncestor(gui.WindowFromPoint(target), 2) == panel
    assert u.GetForegroundWindow() == hw
    api.SetCursorPos((x, y))
    result = invoke(x=target[0], y=target[1], x2=x, y2=y)
    print("covered", result["restore_result"])
    assert gui.GetCursorPos() == target and result["restore_result"] == "returned"
    result = invoke(x=x, y=y, x2=x - 80, y2=y)
    assert gui.GetCursorPos() == target and result["restore_result"] == "operator"
    print("PASS no restore when operator moved")
    result = invoke(x=x, y=y, x2=target[0], y2=target[1])
    assert gui.GetCursorPos() == (x, y)
    print("PASS unobscured restore")
finally:
    host.request("stop")
    host.close()
    pool.shutdown(False)
    if u.GetForegroundWindow() == hw:
        api.SetCursorPos(original)
    root.destroy()
