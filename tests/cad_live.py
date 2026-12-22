"""Manual integration test. Requires pre-authorized foreground AutoCAD, creates ONE new unsaved drawing."""

import asyncio
import ctypes
import json
import sys
import time
from pathlib import Path

import win32api
import win32gui as gui
import win32process
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

home = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(home))
from guidemouse.native_cad import GuiInfo

ctypes.windll.user32.SetProcessDPIAware()


def radius_field(frame):
    u = ctypes.windll.user32
    thread, pid = win32process.GetWindowThreadProcessId(frame)
    info = GuiInfo()
    info.size = ctypes.sizeof(info)
    if not u.GetGUIThreadInfo(thread, ctypes.byref(info)):
        return None
    h = info.focus
    if not h or not gui.IsWindow(h):
        return None
    if (
        gui.GetClassName(h) != "Edit"
        or gui.GetAncestor(h, 3) != frame
        or gui.GetWindowText(gui.GetAncestor(h, 2)) != "CAcDynInputWndControl"
    ):
        return None
    if win32process.GetWindowThreadProcessId(h)[1] != pid:
        return None
    text = ctypes.create_unicode_buffer(80)
    result = ctypes.c_size_t()
    if not u.SendMessageTimeoutW(ctypes.wintypes.HWND(h), 13, 80, text, 2, 200, ctypes.byref(result)):
        return None
    return text.value.strip()


async def check_handoff(call, frame, task):
    """Move slightly inside the verified CAD canvas once, while the real edit contains the first digit.
    No extra click or key is sent. Resume only the pause caused by this exact test movement.
    """
    stop = time.monotonic() + 17
    while not task.done() and time.monotonic() < stop:
        state = await call("status")
        if state["paused"] or not state["active"]:
            if task.done():
                await task
            raise AssertionError(
                {k: state[k] for k in ["active", "paused", "pause_reason", "step", "phase", "reason"]}
            )
        if state["step"] != 3 or state["action"] != "cad_preview" or state["phase"] != "idle":
            await asyncio.sleep(0.08)
            continue
        if gui.GetAncestor(gui.GetForegroundWindow(), 3) == frame and radius_field(frame) == "4":
            x, y = gui.GetCursorPos()
            dest = (x + 34, y - 36)
            assert gui.GetAncestor(gui.WindowFromPoint(dest), 2) == frame
            assert gui.GetClassName(gui.WindowFromPoint(dest)).startswith("Afx:")
            assert not any(win32api.GetAsyncKeyState(k) & 0x8000 for k in (1, 2, 4, 16, 17, 18))
            win32api.SetCursorPos(dest)
            tic = time.monotonic()
            for _ in range(50):
                paused = await call("status")
                if paused["paused"]:
                    break
                await asyncio.sleep(0.02)
            assert paused["pause_reason"] == "takeover" and paused["step"] == 3
            took = round((time.monotonic() - tic) * 1000)
            await asyncio.sleep(1.05)
            assert (
                not task.done()
                and gui.GetAncestor(gui.GetForegroundWindow(), 3) == frame
                and gui.GetCursorPos() == dest
            )
            assert radius_field(frame) == "4" and (await call("status"))["pause_reason"] == "takeover"
            await call("resume")
            return {"takeover_ms": took, "paused_field": "4", "held_seconds": 1.05, "initiator": "test"}
        await asyncio.sleep(0.008)
    if task.done():
        await task
    return {"skipped": "No safe point to inject the test movement, leaving the lesson uninterrupted."}


async def main():
    if "--draw" not in sys.argv or "AutoCAD" not in gui.GetWindowText(gui.GetForegroundWindow()):
        raise SystemExit("Pass --draw only for the foreground test session.")
    async with (
        stdio_client(
            StdioServerParameters(command=sys.executable, args=["-X", "utf8", str(home / "server.py")])
        ) as (r, w),
        ClientSession(r, w) as client,
    ):
        await client.initialize()

        async def call(name, **kw):
            result = await client.call_tool(name, kw)
            if result.isError:
                raise RuntimeError(result.content[0].text)
            return json.loads(result.content[0].text)

        st = await call("start", pointer="shared", mode="teach", speed=1)
        assert st["active"] and st["pointer"] == "shared"
        try:
            frame = gui.GetForegroundWindow()
            job = asyncio.create_task(call("autocad_native_circles", outer=40, inner=20))
            if "--handoff" in sys.argv:
                await asyncio.sleep(0.15)
                try:
                    check = await check_handoff(call, frame, job)
                except Exception:
                    if job.done() and job.exception():
                        print(job.exception(), file=sys.stderr, flush=True)
                    raise
            result = await job
            if "--handoff" in sys.argv:
                result["handoff"] = check
            print(json.dumps(result, ensure_ascii=False, indent=2), flush=True)
            assert result["verified_fields"] == [40, 20]
            assert result["entities"][0]["center"] == result["entities"][1]["center"]
        finally:
            await call("stop")
            if "job" in locals():
                await asyncio.gather(job, return_exceptions=True)


if __name__ == "__main__":
    asyncio.run(main())
