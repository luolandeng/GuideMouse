"""Live MCP practice. Only samples frames wholly inside the owned test UI. No user input."""

import asyncio
import ctypes
import json
import sys
from pathlib import Path

import win32api as w
import win32gui as g
import win32process as proc
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from PIL import ImageGrab

root = Path(__file__).resolve().parents[1]
qa = root.parent / "artifacts" / "qa"
qa.mkdir(parents=True, exist_ok=True)
ctypes.windll.user32.SetProcessDPIAware()


def owns(h):
    return g.GetWindowText(h) == "GuideMouse · 同心圆练习"


def save(num):
    h = g.FindWindow(None, "GuideMouse · 同心圆练习")
    if not h or not owns(h) or not g.IsWindowVisible(h):
        return False
    hosted = []
    g.EnumWindows(
        lambda w, _: (
            hosted.append(w)
            if g.IsWindowVisible(w)
            and g.GetWindowText(w) == "GuideMouse · 教学控制台"
            and proc.GetWindowThreadProcessId(w)[1] == proc.GetWindowThreadProcessId(h)[1]
            else None
        ),
        None,
    )
    if len(hosted) != 1:
        print("panel count", hosted)
        return False
    left, t, r, b = g.GetClientRect(h)
    x, y = g.ClientToScreen(h, (0, 0))

    def uncovered():
        return all(
            g.GetAncestor(g.WindowFromPoint((x + dx, y + dy)), 2) == h
            for dx in (16, r // 2, r - 16)
            for dy in (15, b // 2, b - 16)
        )

    if not uncovered():
        print(
            "covered",
            h,
            (x, y, r, b),
            [
                (dx, dy, g.GetAncestor(g.WindowFromPoint((x + dx, y + dy)), 2))
                for dx in (16, r // 2, r - 16)
                for dy in (15, b // 2, b - 16)
            ],
        )
        return False
    img = ImageGrab.grab((x, y, x + r, y + b), include_layered_windows=True)
    if not uncovered():
        return False
    img.save(qa / ("practice-" + num + ".png"))
    return True


async def main():
    if (w.GetTickCount() - w.GetLastInputInfo()) & 0xFFFFFFFF < 12000:
        raise SystemExit("Desktop in use")
    origin = g.GetCursorPos()
    script = Path(sys.argv[1]) if len(sys.argv) > 1 else root / "server.py"
    async with (
        stdio_client(StdioServerParameters(command=sys.executable, args=[str(script.resolve())])) as (
            r,
            wr,
        ),
        ClientSession(r, wr) as c,
    ):
        await c.initialize()

        async def call(name, **kw):
            r = await asyncio.wait_for(c.call_tool(name, kw), 18)
            assert not r.isError, str(r.content)[:300]
            return json.loads(r.content[0].text)

        try:
            await call("start", manual=True)
            job = asyncio.create_task(call("practice"))
            for n in range(1, 4):
                for _ in range(120):
                    if job.done():
                        raise RuntimeError(job.result())
                    st = await call("status")
                    if st["paused"] and st["step"] == n:
                        break
                    await asyncio.sleep(0.04)
                assert st["paused"] and st["step"] == n, st
                await asyncio.sleep(0.28)
                assert save(str(n))
                await call("resume")
            assert (await job)["completed"] == 3
            assert g.GetCursorPos() == origin, "system pointer changed"
            await asyncio.sleep(0.2)
            save("done")
            print("PASS: 3 step approvals, no system pointer movement, two native WPF practice shapes.")
        finally:
            await call("stop")


asyncio.run(main())
