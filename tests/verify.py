"""Interactive local acceptance checks. Keep hands off for ~18s. Uses only a temporary test pad."""

import asyncio
import base64
import ctypes
import io
import json
import sys
import tkinter as tk
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from PIL import Image

u = ctypes.windll.user32
u.SetProcessDPIAware()
import win32api
import win32process

if ((win32api.GetTickCount() - win32api.GetLastInputInfo()) & 0xFFFFFFFF) < 15000:
    raise SystemExit("User activity; skipped real input")
pt = (ctypes.c_long * 2)()
u.GetCursorPos(ctypes.byref(pt))
root = tk.Tk()
root.title("GuideMouse · 输入验证")
root.geometry("720x500+200+180")
root.attributes("-topmost", True)
field = tk.Entry(root, font=("Arial", 24))
field.pack(fill="x", pady=10)
board = tk.Canvas(root, bg="#FFFFFF")
board.pack(fill="both", expand=True)
events = []
wheel = []
board.bind("<MouseWheel>", lambda e: wheel.append(e.delta))
for e in ["<Button-1>", "<B1-Motion>", "<ButtonRelease-1>", "<Double-Button-1>", "<Button-3>"]:
    board.bind(e, lambda event, name=e: events.append((name, event.x, event.y)))
root.update()
root.focus_force()
root.update()
win = u.GetForegroundWindow()
assert win32process.GetWindowThreadProcessId(win)[1] == __import__("os").getpid(), "Test window lacks focus"
x, y = board.winfo_rootx() + 70, board.winfo_rooty() + 110
u.SetCursorPos(x, y)


async def pump():
    while True:
        root.update()
        await asyncio.sleep(0.01)


async def main():
    task = asyncio.create_task(pump())
    params = StdioServerParameters(
        command=sys.executable, args=[str(Path(__file__).resolve().parents[1] / "server.py")]
    )
    async with stdio_client(params) as (r, w), ClientSession(r, w) as client:
        await client.initialize()
        print("tools", [t.name for t in (await client.list_tools()).tools])

        async def call(name, **args):
            if name in ["type", "click", "drag", "hotkey", "scroll"]:
                assert u.GetForegroundWindow() == win and win
            response = await client.call_tool(name, args)
            assert not response.isError, str(response.content)[:300]
            if not response.structuredContent and name != "screenshot":
                response.structuredContent = json.loads(response.content[0].text)
            return response

        async def show(name, **args):
            return await call(name, text="这是教学测试", seconds=0.25, **args)

        async def snap():
            png = (await call("screenshot")).content[0].data
            im = Image.open(io.BytesIO(base64.b64decode(png)))
            assert im.size == (u.GetSystemMetrics(0), u.GetSystemMetrics(1))
            return im.crop((x - 10, y - 10, x + 35, y + 50)).tobytes()

        assert (await call("start", speed=2, pointer="shared")).structuredContent["active"]
        before = await snap()
        await show("move", x=x, y=y)
        await show("explain")
        await show("highlight", x=x, y=y, x2=x + 85, y2=y + 80)
        assert before == await snap()
        print("PASS clean screenshot")
        await call("hide")
        await show("click", x=x, y=y, button="right")
        await show("click", x=x, y=y, button="double")
        await show("drag", x=x, y=y, x2=x + 200, y2=y + 95)
        assert (
            events[0][0] == "<Button-3>"
            and any(e[0] == "<Double-Button-1>" for e in events)
            and events[-1] == ("<ButtonRelease-1>", 270, 205)
        ), events
        print("PASS right/double/drag", len(events))
        await show("scroll", x=x, y=y, ticks=2)
        await show("scroll", x=x, y=y, ticks=-1)
        assert wheel == [120, 120, -120], wheel
        print("PASS real wheel detents", wheel)
        await show("click", x=x, y=field.winfo_rooty() + 20)
        assert root.focus_get() == field
        await show("type", value="圆12")
        assert field.get() == "圆12", field.get()
        await show("hotkey", keys="Backspace")
        assert field.get() == "圆1", field.get()
        print("PASS click/Unicode/Backspace")

        def key(k):
            assert u.GetForegroundWindow() == win
            u.keybd_event(k, 0, 0, 0)
            u.keybd_event(k, 0, 2, 0)

        key(119)
        await asyncio.sleep(0.15)
        assert (await call("status")).structuredContent["paused"]
        key(119)
        await asyncio.sleep(0.15)
        assert not (await call("status")).structuredContent["paused"]
        n = len(events)
        job = asyncio.create_task(
            client.call_tool("click", dict(x=x, y=y, text="这次点击应被停止", seconds=5))
        )
        await asyncio.sleep(1)
        key(120)
        assert (await job).isError and len(events) == n
        assert not (await call("status")).structuredContent["active"]
        print("PASS F8 pause/resume, F9 canceled pending click")
        await call("start", speed=2, pointer="shared")
        await snap()
        job = asyncio.create_task(
            client.call_tool("click", dict(x=x, y=y, text="等回到原窗口再单击", seconds=2.0))
        )
        for _ in range(80):
            if (await call("status")).structuredContent["phase"] == "explaining":
                break
            await asyncio.sleep(0.03)
        await call("pause")
        notes = tk.Toplevel(root)
        notes.title("GuideMouse · 暂停时记笔记")
        notes.geometry("440x280+985+365")
        notes.attributes("-topmost", True)
        notes.update()
        notes.focus_force()
        await asyncio.sleep(0.45)
        assert u.GetForegroundWindow() != win
        assert (await call("status")).structuredContent["away"]
        assert (await call("resume")).structuredContent["paused"]
        assert not job.done() and len(events) == n
        notes.destroy()
        root.focus_force()
        await asyncio.sleep(0.25)
        assert u.GetForegroundWindow() == win
        assert not (await call("resume")).structuredContent["paused"]
        result = await job
        assert not result.isError and len(events) == n + 2, (str(result.content)[:100], len(events) - n)
        n = len(events)
        await call("stop")
        print("PASS pause while taking notes, resume blocked until exact window returns, one click")
        await call("start", pointer="shared")
        await call("wait", seconds=0.1)
        await snap()
        click = dict(op="click", x=x, y=y, text="测试", seconds=0.2)
        hold = dict(op="explain", text="测试流程中断", seconds=6)
        invalid = await client.call_tool(
            "sequence", dict(steps=[click, dict(op="drag", x=x, y=y, text="缺少终点")])
        )
        assert invalid.isError and len(events) == n
        for mode in ["F9", "popup"]:
            if mode == "popup":
                await call("start", speed=2, pointer="shared")
                await snap()
            n = len(events)
            job = asyncio.create_task(client.call_tool("sequence", dict(steps=[click, hold, click])))
            for _ in range(150):
                if len(events) >= n + 2:
                    break
                await asyncio.sleep(0.02)
            assert len(events) == n + 2
            await asyncio.sleep(0.25)
            if mode == "F9":
                key(120)
            else:
                dialog = tk.Toplevel(root)
                dialog.title("GuideMouse · 窗口切换检查")
                dialog.attributes("-topmost", True)
                dialog.update()
                dialog.focus_force()
            result = await job
            assert result.isError and len(events) == n + 2 and "已完成 1 步" in result.content[0].text, (
                result.content[0].text[:140]
            )
            assert not (await call("status")).structuredContent["active"]
            print("PASS sequence stopped before second click", mode)
            if mode == "popup":
                dialog.destroy()
        await call("stop")
    task.cancel()


try:
    asyncio.run(main())
finally:
    if u.GetForegroundWindow() == win:
        u.SetCursorPos(*pt)
    root.destroy()
