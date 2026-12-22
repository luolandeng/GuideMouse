"""Send Chinese text to the test dock, read it through a real MCP client and join the interrupted lesson."""

import asyncio
import ctypes as c
import json
import sys
import time
from pathlib import Path

import win32api as api
import win32gui as gui
import win32process as proc
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from PIL import ImageGrab

base = Path(__file__).resolve().parents[1]
qa = base.parent / "artifacts" / "qa"
script = Path(sys.argv[1]) if len(sys.argv) > 1 else base / "server.py"
u = c.windll.user32
u.SetProcessDPIAware()


class K(c.Structure):
    _fields_ = [
        ("kind", c.c_uint32),
        ("pad", c.c_uint32),
        ("vk", c.c_uint16),
        ("scan", c.c_uint16),
        ("flags", c.c_uint32),
        ("tail", c.c_char * 24),
    ]


def get_panels():
    windows = {}

    def found(h, _):
        if gui.IsWindowVisible(h) and gui.GetWindowText(h).startswith("GuideMouse · "):
            windows[gui.GetWindowText(h)] = h

    gui.EnumWindows(found, None)
    return windows


async def main():
    if (api.GetTickCount() - api.GetLastInputInfo()) & 0xFFFFFFFF < 15000:
        raise SystemExit("Desktop recently active.")
    assert not get_panels()
    params = StdioServerParameters(command=sys.executable, args=[str(script.resolve())])
    original = gui.GetCursorPos()
    async with stdio_client(params) as (r, w), ClientSession(r, w) as client:
        await client.initialize()

        async def call(tool, **kw):
            out = await asyncio.wait_for(client.call_tool(tool, kw), 15)
            assert not out.isError, str(out.content[0])[:260]
            return json.loads(out.content[0].text)

        try:
            await call("start", manual=True)
            task = asyncio.create_task(call("practice"))
            for _ in range(60):
                await asyncio.sleep(0.06)
                if task.done():
                    raise RuntimeError(task.result())
                state = await call("status")
                if state["paused"]:
                    break
            assert state["pause_reason"] == "step"
            windows = get_panels()
            panel = windows["GuideMouse · 教学控制台"]
            window = windows["GuideMouse · 同心圆练习"]
            assert gui.IsWindowVisible(window)
            assert proc.GetWindowThreadProcessId(window)[1] == proc.GetWindowThreadProcessId(panel)[1]
            left, t, r, b = gui.GetWindowRect(panel)
            scale = (r - left) / 776
            pt = (round(left + 135 * scale), round(t + 98 * scale))
            assert gui.GetAncestor(gui.WindowFromPoint(pt), 2) == panel
            api.SetCursorPos(pt)
            api.mouse_event(2, 0, 0, 0, 0)
            await asyncio.sleep(0.06)
            api.mouse_event(4, 0, 0, 0, 0)
            await asyncio.sleep(0.25)
            question = "两个圆为什么要用同一个圆心？"
            for ch in question:
                assert gui.GetForegroundWindow() == panel
                codes = (K * 2)(K(1, 0, 0, ord(ch), 4), K(1, 0, 0, ord(ch), 6))
                assert u.SendInput(2, codes, 40) == 2
                await asyncio.sleep(0.01)
            assert gui.GetForegroundWindow() == panel
            start = time.monotonic()
            api.keybd_event(13, 0, 0, 0)
            api.keybd_event(13, 0, 2, 0)
            pending = await asyncio.wait_for(task, 2)
            print(pending, round(time.monotonic() - start, 3))
            assert pending["learner_question"] == question
            assert pending["pending"] and pending["paused"]
            assert (await call("status"))["pending_result"]
            await call("answer", text="两个圆的圆心重合，圆周之间的距离就处处一样。")
            await asyncio.sleep(0.5)
            if gui.GetForegroundWindow() == window:
                x, y = gui.ClientToScreen(window, (0, 0))
                _, _, width, height = gui.GetClientRect(window)
                ImageGrab.grab((x, y, x + width, y + height), include_layered_windows=True).save(
                    qa / "practice-answered.png"
                )
            state = await call("lesson_result", timeout=0.25)
            assert state["pending"] and state["paused"]
            await call("set_mode", mode="fast", speed=1.5)
            await call("resume")
            for i in [2, 3]:
                for _ in range(150):
                    await asyncio.sleep(0.025)
                    st = await call("status")
                    if st["step"] == i and st["paused"]:
                        break
                assert st["step"] == i and st["completed"] == i - 1, st
                await call("resume")
            result = await call("lesson_result", timeout=5)
            assert result["completed"] == 3, result
            assert result["feedback"] == question
            if gui.GetForegroundWindow() in (window, panel) and gui.GetCursorPos() == pt:
                api.SetCursorPos(original)
            print("PASS original lesson held, answer shown, resumed once and completed all three steps")
        finally:
            await call("stop")


asyncio.run(main())
