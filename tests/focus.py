"""Optional real-window test of the user-initiated focus button. Never click other windows."""

import ctypes
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import win32api as api
import win32gui as gui
import win32process
from PIL import ImageGrab

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
from guidemouse.bridge import Renderer

ctypes.windll.user32.SetProcessDPIAware()
assert sys.argv[1] in {"autocad", "solidworks"}
if (api.GetTickCount() - api.GetLastInputInfo()) & 0xFFFFFFFF < 15000:
    raise SystemExit("Desktop recently active.")
host = Renderer()
original = gui.GetCursorPos()
pool = ThreadPoolExecutor(max_workers=1)
try:
    state, _, panel = host._exchange("start", dict(pointer="virtual"))
    future = pool.submit(host.request, "focus", value=sys.argv[1], seconds=8)
    time.sleep(0.9)
    if not future.done():
        assert host.request("status")["phase"] == "switching"
        left, t, r, b = gui.GetWindowRect(panel)
        pos = ((left + r) // 2, t + round((r - left) / 776 * 98))
        assert gui.GetAncestor(gui.WindowFromPoint(pos), 2) == panel
        assert win32process.GetWindowThreadProcessId(panel)[1] == host.process_id
        ImageGrab.grab((left + 27, t + 23, r - 28, b - 33), include_layered_windows=True).save(
            root.parent / "artifacts" / "qa" / "target.png"
        )
        api.SetCursorPos(pos)
        time.sleep(0.11)
        assert gui.GetCursorPos() == pos and gui.GetAncestor(gui.WindowFromPoint(pos), 2) == panel
        assert not future.done() and host.request("status")["phase"] == "switching"
        api.mouse_event(2, 0, 0, 0, 0)
        time.sleep(0.06)
        api.mouse_event(4, 0, 0, 0, 0)
        time.sleep(0.4)
        if gui.GetCursorPos() == pos:
            api.SetCursorPos(original)
        print("Panel button used")
    result = future.result(9)
    assert result["last_focus"] == sys.argv[1]
    print("PASS", result["last_focus"])
finally:
    host.request("stop")
    host.close()
    pool.shutdown(False)
