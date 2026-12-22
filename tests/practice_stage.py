"""A quiet, local backdrop for the practice test. No other application appears in this capture."""

import ctypes
import sys
import threading
import tkinter as tk

import win32api

ctypes.windll.user32.SetProcessDPIAware()
root = tk.Tk()
root.title("GuideMouse QA · practice stage")
root.overrideredirect(True)
root.attributes("-topmost", True)
sw, sh = win32api.GetSystemMetrics(0), win32api.GetSystemMetrics(1)
root.geometry(f"{sw}x{sh}+0+0")
board = tk.Canvas(root, bg="#E0EAF7", highlightthickness=0)
board.pack(fill="both", expand=True)
for i in range(160):
    p = i / 159.0
    rgb = [round(a + p * (b - a)) for a, b in ((222, 187), (234, 205), (251, 234))]
    board.create_rectangle(
        0, sh * i / 160, sw, sh * (i + 1) / 160 + 1, fill="#%02x%02x%02x" % tuple(rgb), outline=""
    )
for x in range(0, sw, 48):
    for y in range(0, sh, 48):
        board.create_oval(x, y, x + 2, y + 2, outline="", fill="#A7BEDF")
root.update_idletasks()
root.update()
print("READY", flush=True)
root.bind("<Escape>", lambda e: root.destroy())
root.after(65000, root.destroy)


def finish():
    sys.stdin.readline()
    try:
        root.after(0, root.destroy)
    except RuntimeError:
        pass


threading.Thread(target=finish, daemon=True).start()
root.mainloop()
