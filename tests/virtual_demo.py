"""Opt-in recording of a virtual MCP lesson on a dedicated 2560 x 1600 stage."""

import asyncio
import ctypes as c
import json
import subprocess
import sys
import threading
from pathlib import Path

import win32api as api
import win32gui as gui
import win32process as proc
from capture import record
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

base = Path(__file__).resolve().parents[1]
qa = base.parent / "artifacts" / "qa"
u = c.windll.user32
u.SetProcessDPIAware()


def pid(h):
    return proc.GetWindowThreadProcessId(h)[1] if h else 0


def top(pt):
    return gui.GetAncestor(gui.WindowFromPoint(pt), 2)


def age():
    return ((api.GetTickCount() - api.GetLastInputInfo()) & 0xFFFFFFFF) / 1000


async def main(take):
    assert sys.argv[1] == "--own-stage" and take.replace("-", "").isalnum()
    assert age() > 15, "Desktop active"
    assert not gui.FindWindow(None, "GuideMouse · 教学控制台")
    assert not gui.FindWindow(None, "GuideMouse · 同心圆练习")
    assert (api.GetSystemMetrics(0), api.GetSystemMetrics(1)) == (2560, 1600)
    qa.mkdir(exist_ok=True, parents=True)
    output = qa / (take + ".mp4")
    assert not output.exists()

    stage = subprocess.Popen(
        [sys.executable, "-X", "utf8", str(Path(__file__).with_name("practice_stage.py"))],
        stdin=-1,
        stdout=-1,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    thread = None
    finished = threading.Event()
    allowed = {stage.pid}
    params = StdioServerParameters(command=sys.executable, args=["-X", "utf8", str(base / "server.py")])
    try:
        assert stage.stdout.readline().strip() == b"READY"

        # No input is sent to the primary pointer.

        async with stdio_client(params) as (r, w), ClientSession(r, w) as client:
            await client.initialize()

            async def call(name, **kw):
                response = await asyncio.wait_for(client.call_tool(name, kw), timeout=25)
                if response.isError:
                    raise RuntimeError(response.content[0].text)
                return json.loads(response.content[0].text)

            async def checkpoint(n):
                for _ in range(160):
                    state = await call("status")
                    if state["paused"] and state["step"] == n and state["pause_reason"] == "step":
                        return state
                    if not state["active"]:
                        raise RuntimeError(state["reason"])
                    await asyncio.sleep(0.04)
                raise AssertionError("Missing step " + str(n))

            await call("start", pointer="virtual", manual=True)
            try:
                job = asyncio.create_task(call("practice"))
                await checkpoint(1)
                panel = gui.FindWindow(None, "GuideMouse · 教学控制台")
                app = gui.FindWindow(None, "GuideMouse · 同心圆练习")
                assert panel and app and pid(panel) == pid(app)
                allowed.add(pid(app))
                pl, pt, pr, pb = gui.GetWindowRect(panel)
                xl, yt = gui.ClientToScreen(app, (0, 0))
                _, _, cw, ch = gui.GetClientRect(app)

                def panel_point(x, y):
                    return (round(pl + x * (pr - pl) / 776), round(pt + y * (pr - pl) / 776))

                center = (xl + cw // 2, yt + ch // 2)
                clip = (360, 120, 2200, 1528)

                def visible():
                    return all(
                        pid(top(q)) in allowed
                        for q in [
                            (375, 136),
                            (2184, 136),
                            (375, 1510),
                            (2184, 1510),
                            center,
                            panel_point(560, 47),
                        ]
                    )

                assert visible() and top(center) == app and top(panel_point(125, 99)) == panel

                class Recording:
                    def poll(self):
                        return 0 if finished.is_set() else None

                thread = threading.Thread(
                    target=record, args=(visible, Recording(), clip, output, 30, False), daemon=True
                )
                thread.start()

                try:
                    await asyncio.sleep(0.75)
                    for n in (2, 3):
                        await call("resume")
                        await checkpoint(n)
                        await asyncio.sleep(0.75)
                    await call("resume")
                    final = await job
                    assert final["completed"] == 3 and final["practice"]["goal_met"], final
                    assert final["practice"]["center_offset"] == 0
                    await asyncio.sleep(1.2)
                    assert thread.is_alive() and visible()
                    print("PASS", final["practice"], flush=True)
                finally:
                    finished.set()
                    thread.join(12)
            finally:
                finished.set()
                if thread:
                    thread.join(7)
                await call("stop")

    finally:
        finished.set()
        if stage.poll() is None:
            stage.stdin.close()
            stage.wait(4)


if __name__ == "__main__":
    asyncio.run(main(sys.argv[2]))
