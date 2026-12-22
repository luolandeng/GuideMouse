"""QA-only, bounded desktop recorder. Capture actual composited windows and Windows' cursor."""

import ctypes as c
import subprocess
import time
from ctypes import wintypes as w

import win32gui as gui


class Header(c.Structure):
    _fields_ = [
        ("size", w.DWORD),
        ("w", w.LONG),
        ("h", w.LONG),
        ("planes", w.WORD),
        ("bits", w.WORD),
        ("compression", w.DWORD),
        ("bytes", w.DWORD),
        ("xr", w.LONG),
        ("yr", w.LONG),
        ("used", w.DWORD),
        ("important", w.DWORD),
    ]


gdi = c.windll.gdi32
gdi.CreateDIBSection.argtypes = [w.HDC, c.POINTER(Header), w.UINT, c.POINTER(c.c_void_p), w.HANDLE, w.DWORD]
gdi.CreateDIBSection.restype = w.HBITMAP
gdi.BitBlt.argtypes = [w.HDC, c.c_int, c.c_int, c.c_int, c.c_int, w.HDC, c.c_int, c.c_int, w.DWORD]
gdi.BitBlt.restype = w.BOOL
user = c.windll.user32
user.DrawIconEx.argtypes = [w.HDC, c.c_int, c.c_int, w.HANDLE, c.c_int, c.c_int, w.UINT, w.HBRUSH, w.UINT]
user.DrawIconEx.restype = w.BOOL


class Capture:
    def __init__(self, box):
        left, top, right, bottom = box
        self.left, self.top = left, top
        self.w, self.h = right - left, bottom - top
        self.nbytes = self.w * self.h * 4
        self.screen = gui.GetDC(0)
        self.memory = gui.CreateCompatibleDC(self.screen)
        header = Header(c.sizeof(Header), self.w, -self.h, 1, 32, 0, self.nbytes, 0, 0, 0, 0)
        self.address = c.c_void_p()
        self.bmp = gdi.CreateDIBSection(self.screen, c.byref(header), 0, c.byref(self.address), None, 0)
        if not self.bmp:
            raise OSError("Could not allocate capture buffer")
        self.before = gui.SelectObject(self.memory, self.bmp)
        self.cursor_info = {}

    def grab(self, cursor=True):
        if not gdi.BitBlt(self.memory, 0, 0, self.w, self.h, self.screen, self.left, self.top, 0x40CC0020):
            raise OSError("Could not capture target region")
        flags, handle, (sx, sy) = gui.GetCursorInfo()
        if cursor and flags == 1 and handle:
            if handle not in self.cursor_info:
                _, hot_x, hot_y, mask, color = gui.GetIconInfo(handle)
                if mask:
                    gui.DeleteObject(mask)
                if color:
                    gui.DeleteObject(color)
                self.cursor_info[handle] = (hot_x, hot_y)
            ox, oy = self.cursor_info[handle]
            user.DrawIconEx(self.memory, sx - self.left - ox, sy - self.top - oy, handle, 0, 0, 0, None, 3)
        gdi.GdiFlush()
        return c.string_at(self.address, self.nbytes)

    def close(self):
        gui.SelectObject(self.memory, self.before)
        gui.DeleteObject(self.bmp)
        gui.DeleteDC(self.memory)
        gui.ReleaseDC(0, self.screen)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()


def record(visible, process, clip, path, fps=30, cursor=True):
    """Only capture the named foreground window, and recheck every frame."""
    count = grabs = 0
    out = None
    with Capture(clip) as cap:
        try:
            while process.poll() is None:
                if not visible():
                    if out is not None:
                        break
                    time.sleep(0.05)
                    continue
                now = time.perf_counter()
                frame = cap.grab(cursor)
                if not visible():
                    continue
                grabs += 1
                if out is None:
                    out = subprocess.Popen(
                        [
                            "ffmpeg",
                            "-n",
                            "-v",
                            "error",
                            "-f",
                            "rawvideo",
                            "-pix_fmt",
                            "bgr0",
                            "-s",
                            f"{cap.w}x{cap.h}",
                            "-framerate",
                            str(fps),
                            "-i",
                            "-",
                            "-c:v",
                            "libx264",
                            "-preset",
                            "ultrafast",
                            "-crf",
                            "15",
                            "-pix_fmt",
                            "yuv420p",
                            "-movflags",
                            "+faststart",
                            str(path),
                        ],
                        creationflags=subprocess.CREATE_NO_WINDOW,
                        stdin=subprocess.PIPE,
                    )
                    start = now
                while count < round((now - start) * fps) + 1:
                    out.stdin.write(frame)
                    count += 1
                time.sleep(max(0, (count - 0.12) / fps - (time.perf_counter() - start)))
        finally:
            if out:
                out.stdin.close()
                if out.wait(timeout=15) != 0:
                    raise RuntimeError("ffmpeg failed")
    print("frames", count, "captures", grabs, flush=True)
