"""Verify a live MCP answer, real dock controls and learner drawing in the test canvas.
Explicit opt-in only. Uses the primary pointer in verified test-owned windows.
An answer fixture simulates the assistant reply. No remote model service is contacted.
"""

import asyncio
import ctypes as c
import json
import math
import subprocess
import sys
import threading
import time
from pathlib import Path

import win32api as api
import win32gui as gui
import win32process as proc
from capture import record
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from PIL import ImageGrab

base = Path(__file__).resolve().parents[1]
qa = base.parent / "artifacts" / "qa"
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
    initial = gui.GetCursorPos()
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
        park = (1960, 1146)
        assert pid(top(park)) == stage.pid
        api.SetCursorPos(park)
        last = park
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

                def pad(x, y):
                    k = min(cw / 960, ch / 550)
                    return (round(xl + (cw - 960 * k) / 2 + x * k), round(yt + (ch - 550 * k) / 2 + y * k))

                center = pad(330.5, 285.0)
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
                    target=record, args=(visible, Recording(), clip, output), daemon=True
                )
                thread.start()

                def own(pt, window=None):
                    assert pid(top(pt)) in allowed and (window is None or top(pt) == window), (
                        pt,
                        window,
                        top(pt),
                    )
                    assert stage.poll() is None and thread.is_alive()

                async def glide(dest, duration=0.48):
                    nonlocal last
                    start = last
                    now = time.perf_counter()
                    while True:
                        if math.dist(gui.GetCursorPos(), last) > 5:
                            raise RuntimeError("Test cursor was taken over")
                        f = min(1, (time.perf_counter() - now) / duration)
                        t = f * f * (3 - 2 * f)
                        last = tuple(round(a + (b - a) * t) for a, b in zip(start, dest, strict=True))
                        own(last)
                        api.SetCursorPos(last)
                        if f >= 1:
                            break
                        await asyncio.sleep(0.012)

                async def tap(window, point):
                    await glide(point)
                    await asyncio.sleep(0.115)
                    own(point, window)
                    assert gui.GetCursorPos() == point
                    api.mouse_event(2, 0, 0, 0, 0)
                    try:
                        await asyncio.sleep(0.066)
                    finally:
                        api.mouse_event(4, 0, 0, 0, 0)
                    await asyncio.sleep(0.22)

                async def stroke(start, end, keep=False):
                    await glide(start, 0.58)
                    await asyncio.sleep(0.38)
                    own(start, app)
                    assert gui.GetCursorPos() == start
                    api.mouse_event(2, 0, 0, 0, 0)
                    try:
                        await asyncio.sleep(0.15)
                        await glide(end, 0.75)
                        own(end, app)
                        await asyncio.sleep(0.42 if not keep else 0.95)
                        if keep and visible():
                            ImageGrab.grab((xl, yt, xl + cw, yt + ch), include_layered_windows=True).save(
                                qa / (take + "-snap.png")
                            )
                    finally:
                        api.mouse_event(4, 0, 0, 0, 0)
                    await asyncio.sleep(0.63)

                await asyncio.sleep(0.94)
                await tap(panel, panel_point(525, 47))
                await checkpoint(2)
                await asyncio.sleep(0.55)
                await tap(panel, panel_point(120, 99))
                question = "两个圆为什么要从同一点开始画？"
                for letter in question:
                    assert gui.GetForegroundWindow() == panel
                    keys = (K * 2)(K(1, 0, 0, ord(letter), 4), K(1, 0, 0, ord(letter), 6))
                    assert u.SendInput(2, keys, 40) == 2
                    await asyncio.sleep(0.079)
                await asyncio.sleep(0.55)
                assert gui.GetForegroundWindow() == panel
                click = time.perf_counter()
                api.keybd_event(13, 0, 0, 0)
                api.keybd_event(13, 0, 2, 0)
                pending = await asyncio.wait_for(job, 3)
                print("question handoff ms", round(1000 * (time.perf_counter() - click)), flush=True)
                assert pending["learner_question"] == question and pending["pending"]
                await asyncio.sleep(0.46)
                await call(
                    "answer", text="起点就是圆心。两个圆共用同一个圆心，半径不同，画出来就是同心圆。"
                )
                await asyncio.sleep(0.65)
                if visible():
                    ImageGrab.grab(clip, include_layered_windows=True).save(qa / (take + "-answer.png"))
                await asyncio.sleep(1.36)
                assert (await call("lesson_result", timeout=0.05))["pending"]
                await tap(panel, panel_point(528, 47))
                await checkpoint(3)
                await asyncio.sleep(0.54)
                await tap(panel, panel_point(342, 47))
                assert (await call("status"))["mode"] == "fast"
                await tap(panel, panel_point(524, 47))
                result = await call("lesson_result", timeout=6)
                assert result["completed"] == 3 and result["practice"]["goal_met"], result
                print("PASS MCP panel / question / answer / continuation", flush=True)
                await asyncio.sleep(0.65)
                await tap(app, pad(802, 504))
                a = (await call("status"))["practice"]
                assert a["circle_tool"] and a["count"] == 0, a
                await stroke(center, pad(466, 285))
                await stroke(pad(371, 305), pad(424, 305))
                wrong = (await call("status"))["practice"]
                assert wrong["count"] == 2 and not wrong["goal_met"] and wrong["center_offset"] > 10, wrong
                if visible():
                    ImageGrab.grab((xl, yt, xl + cw, yt + ch), include_layered_windows=True).save(
                        qa / (take + "-offset.png")
                    )
                await asyncio.sleep(0.54)
                await tap(app, pad(148, 53))
                assert (await call("status"))["practice"]["count"] == 1
                await stroke(center, pad(398, 285), True)
                await glide(pad(551, 396))
                right = (await call("status"))["practice"]
                assert right["count"] == 2 and right["goal_met"] and right["center_offset"] == 0, right
                print("PASS mistake -> undo -> snap -> completed", wrong, right, flush=True)
                if visible():
                    ImageGrab.grab(clip, include_layered_windows=True).save(qa / (take + "-end.png"))
                await asyncio.sleep(1.1)
                finished.set()
                thread.join(7)
                assert output.exists() and output.stat().st_size > 100000
                assert gui.GetForegroundWindow() == app
                api.keybd_event(17, 0, 0, 0)
                try:
                    api.keybd_event(90, 0, 0, 0)
                    api.keybd_event(90, 0, 2, 0)
                finally:
                    api.keybd_event(17, 0, 2, 0)
                await asyncio.sleep(0.2)
                assert (await call("status"))["practice"]["count"] == 1
                print("PASS Ctrl+Z", flush=True)
            finally:
                finished.set()
                if thread:
                    thread.join(7)
                await call("stop")
                if gui.GetCursorPos() == last and pid(top(last)) in allowed:
                    api.SetCursorPos(initial)
    finally:
        finished.set()
        if stage.poll() is None:
            stage.stdin.close()
            stage.wait(4)


if __name__ == "__main__":
    asyncio.run(main(sys.argv[2]))
