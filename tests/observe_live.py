"""Opt-in, read-only desktop test using one small owned test window.
Do not send real input or save screenshots. Uses the production lite MCP path.
"""

import asyncio
import base64
import ctypes
import io
import json
import os
import sys
import time
import tkinter as tk
from pathlib import Path

import win32api
import win32gui
import win32process
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from PIL import Image

ctypes.windll.user32.SetProcessDPIAware()
if "--own-window" not in sys.argv:
    raise SystemExit("Requires --own-window and an idle test desktop")


def idle():
    return ((win32api.GetTickCount() - win32api.GetLastInputInfo()) & 0xFFFFFFFF) > 15000


if not idle():
    raise SystemExit("Desktop in use, skipping visible check")
initial = win32gui.GetCursorPos()
pad = tk.Tk()
pad.withdraw()
pad.overrideredirect(True)
pad.geometry("680x240+132+168")
pad.attributes("-topmost", True)
canvas = tk.Canvas(pad, width=680, height=240, bg="#f1f5fa", highlightthickness=0)
canvas.pack()
canvas.create_text(
    36,
    39,
    anchor="w",
    fill="#315dc3",
    font=("Microsoft YaHei", -20, "bold"),
    text="GuideMouse    /    本地检索测试",
)
canvas.create_rectangle(26, 70, 652, 205, fill="white", outline="#e3ebfe")
label = canvas.create_text(
    55, 111, anchor="w", fill="#172a45", font=("Microsoft YaHei", -24), text="检索关键词"
)
hint = canvas.create_text(
    55,
    166,
    anchor="w",
    fill="#355476",
    font=("Microsoft YaHei", -20),
    text="只观察这个窗口，测试后自动关闭。",
)


def owned():
    x = canvas.winfo_rootx()
    y = canvas.winfo_rooty()
    assert all(
        win32process.GetWindowThreadProcessId(win32gui.WindowFromPoint((x + dx, y + dy)))[1] == os.getpid()
        for dx in [40, 315, 628]
        for dy in [85, 135, 193]
    ), "target covered"
    return dict(x=x + 32, y=y + 75, x2=x + 642, y2=y + 200)


async def show():
    while True:
        pad.update()
        await asyncio.sleep(0.012)


async def main():
    params = StdioServerParameters(
        command=sys.executable,
        args=["-X", "utf8", str(Path(__file__).resolve().parents[1] / "server.py"), "--lite"],
    )
    with open(os.devnull, "w") as log:
        async with stdio_client(params, errlog=log) as (a, b), ClientSession(a, b) as c:
            await c.initialize()
            assert idle()
            pad.deiconify()
            pump = asyncio.create_task(show())
            await asyncio.sleep(0.32)

            async def call(name, **kw):
                result = await asyncio.wait_for(c.call_tool(name, kw), timeout=9)
                assert not result.isError, str(result.content[0])[:200]
                return result.content

            try:
                box = owned()
                start = json.loads(
                    (await call("start", pointer="virtual", mode="fast", speed=2, compact=True))[0].text
                )
                assert start["pointer"] == "virtual"
                assert owned() == box
                still = await call("screenshot", region=box)
                assert still[0].type == "image"

                async def refresh():
                    for _ in range(65):
                        await asyncio.sleep(0.045)
                        info = json.loads((await call("control"))[0].text)
                        if info["phase"] == "observing":
                            break
                    assert info["phase"] == "observing"
                    canvas.itemconfigure(label, text="正在检索")
                    await asyncio.sleep(0.56)
                    canvas.itemconfigure(label, text="共找到  28 条结果")
                    canvas.itemconfigure(hint, text="测试数据    /    充电站选址与服务范围优化")

                update = asyncio.create_task(refresh())
                t = time.monotonic()
                seen = await call(
                    "run",
                    steps=[
                        dict(
                            op="move", x=box["x"] + 45, y=box["y"] + 35, text="等待结果出现，避免重复点击。"
                        )
                    ],
                    wait_for="共找到",
                    region=box,
                )
                await update
                assert owned() == box
                assert [v.type for v in seen] == ["text", "image"]
                meta = json.loads(seen[0].text)
                print("MCP", start["version"], meta, "total seconds", round(time.monotonic() - t, 3))
                assert meta["state"] == "matched" and meta["completed"] == 1 and meta["wait_ms"] >= 500
                raw = base64.b64decode(seen[1].data)
                assert Image.open(io.BytesIO(raw)).size == (610, 125)
                print(
                    "PASS live observation",
                    len(raw),
                    "PNG bytes, cursor unchanged",
                    initial == win32gui.GetCursorPos(),
                )
            finally:
                await call("stop")
                pump.cancel()


try:
    asyncio.run(main())
finally:
    pad.destroy()
