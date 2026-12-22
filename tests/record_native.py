"""Capture only the new, empty CAD practice area. No other app or previous drawings are recorded."""

import ctypes
import subprocess
import sys
from pathlib import Path

import win32api
import win32gui as gui
from capture import record

ctypes.windll.user32.SetProcessDPIAware()
assert sys.argv[1] == "--draw"
app = gui.GetForegroundWindow()
previous = gui.GetWindowText(app)
assert "AutoCAD 2026" in previous
assert ((win32api.GetTickCount() - win32api.GetLastInputInfo()) & 0xFFFFFFFF) > 15000, "Desktop active"
assert ctypes.windll.user32.GetSystemMetrics(0) == 2560 and ctypes.windll.user32.GetSystemMetrics(1) == 1600
target = sys.argv[2]
assert target not in previous and target.lower().endswith(".dwg")
home = Path(__file__).resolve().parents[1]
qa = home.parent / "artifacts" / "qa"
take = sys.argv[3] if len(sys.argv) > 3 else "native"
qa.mkdir(parents=True, exist_ok=True)
assert not any((qa / (take + ext)).exists() for ext in (".json", ".mp4", "-log.txt"))


def visible():
    w = gui.GetForegroundWindow()
    return w and gui.GetAncestor(w, 3) == app and target.lower() in gui.GetWindowText(app).lower()


with open(qa / (take + ".json"), "xb") as rep, open(qa / (take + "-log.txt"), "xb") as log:
    proc = subprocess.Popen(
        [sys.executable, "-X", "utf8", str(home / "tests" / "cad_live.py"), "--draw"]
        + (["--handoff"] if "--handoff" in sys.argv else []),
        stdout=rep,
        stderr=log,
    )
    record(visible, proc, (400, 300, 2160, 1524), qa / (take + ".mp4"))
    status = proc.wait(timeout=70)
    print("lesson exit", status)
    raise SystemExit(status)
