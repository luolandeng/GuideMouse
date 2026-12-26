"""End-to-end MCP test matrix. Default is the non-rendering test build.
Pass --live to target the installed renderer (virtual pointer only).
"""

import asyncio
import base64
import json
import sys
import time
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

base = Path(__file__).resolve().parents[1]
live = "--live" in sys.argv
script = (
    Path(sys.argv[-1]).resolve()
    if len(sys.argv) > 2
    else (base / "server.py" if live else Path(__file__).with_name("offline_server.py"))
)
params = StdioServerParameters(command=sys.executable, args=["-X", "utf8", str(script)])
checks = []


def passed(name):
    checks.append(name)
    print("PASS", name, flush=True)


async def run():
    async with stdio_client(params) as (r, w), ClientSession(r, w) as c:
        await c.initialize()
        names = [t.name for t in (await c.list_tools()).tools]
        assert len(set(names)) == len(names) == 38, names
        passed("stdio init + 38 tools")

        async def call(tool_name, expect_error=False, **kw):
            result = await asyncio.wait_for(c.call_tool(tool_name, kw), timeout=12)
            if expect_error:
                assert result.isError, (tool_name, "expected error")
                return result.content[0].text
            assert not result.isError, (tool_name, str(result.content)[:300])
            if result.content[0].type == "image":
                return base64.b64decode(result.content[0].data)
            return json.loads(result.content[0].text)

        async def until(test):
            limit = time.monotonic() + 4
            while True:
                state = await call("status")
                if test(state):
                    return state
                assert time.monotonic() < limit, state
                await asyncio.sleep(0.03)

        point = dict(x=310, y=278, text="先看讲解，鼠标不会移动。", seconds=0.08)
        drag = dict(**point, x2=501, y2=278, shape="circle")
        try:
            if not live:
                await call("start", True, pointer="shared")
            s = await call("start", speed=1, mode="teach", font="large")
            assert s["active"] and s["pointer"] == "virtual" and s["font"] == "large"
            assert s["pause_key"] and s["stop_key"]
            passed("start + explicit input modes")
            for bad in [dict(speed=5), dict(pointer="auto"), dict(mode="robot")]:
                await call("start", True, **bad)
            await call("start", True)
            assert (await call("status"))["active"]
            await call("move", True, x=1, y=1, text="  ")
            await call("move", True, x=-10, y=10, text="测试")
            leaked = '新建。</text>\\n<｜｜DSML｜｜ parameter name="seconds" string="false">1.2'
            for op, args in [
                ("click", dict(x=68, y=18, text=leaked)),
                ("type", dict(value="<||DSML|| parameter>", text="输入")),
                (
                    "course",
                    dict(action="new", name="invalid", steps=[dict(op="click", x=1, y=2, text=leaked)]),
                ),
                ("sequence", dict(steps=[dict(op="fill", x=10, y=20, value=leaked, text="测试")])),
            ]:
                assert "Malformed tool markup" in await call(op, True, **args)
            passed("corrupt tool call markup rejected before dispatch")
            await call("type", True, value="x\n", text="测试")
            await call("sequence", True, steps=[])
            await call("sequence", True, steps=[dict(op="click", **point)] * 13)
            await call("sequence", True, steps=[dict(op="drag", **point)])
            await call("sequence", True, steps=[dict(op="explain", text="test", extra=13)])
            await call("sequence", True, steps=[dict(op="highlight", x2=1, y2=1, **point)])
            await call("sequence", True, steps=[dict(op="click", shape="circle", **point)])
            await call("scroll", True, ticks=0, **point)
            await call("demonstrate", True, steps=[dict(op="scroll", ticks=0, **point)])
            await call("demonstrate", True, steps=[dict(op="click", ticks=2, **point)])
            await call("set_mode", True)
            await call("set_mode", True, appearance="invalid")
            s = await call("set_mode", appearance="dark", motion="reduced")
            assert s["appearance"] == "dark" and s["reduced_motion"]
            s = await call("set_mode", appearance="light")
            assert s["appearance"] == "light" and s["reduced_motion"]
            await call("set_mode", appearance="system", motion="system")
            await call("find_text", True, text="窗口", x=50, y=50, x2=40, y2=100)
            passed("invalid mode, duplicate start, bounds, shape and schema rejection")

            job = asyncio.create_task(call("drag", **dict(drag, seconds=1.2)))
            await until(lambda s: s["phase"] == "explaining" and s["busy"])
            paused = await call("pause")
            assert paused["paused"]
            await call("review", offset=0)
            await call("answer", text="请看圆心。")
            st = await call("status")
            assert st["pause_reason"] == "reply" and st["busy"]
            t = await call("set_mode", mode="fast", speed=2, compact=True, font="small")
            assert t["compact"] and t["mode"] == "fast" and t["speed"] == 2 and t["font"] == "small"
            await asyncio.sleep(0.72)
            assert not job.done()
            error = await call("click", True, **point)
            assert "排队" in error
            await call("resume")
            assert (await job)["completed"] == 1
            passed("pause/review/answer while running, live mode change, no stale queued action")
            await call("set_mode", manual=True, compact=False)
            sequence = [
                dict(op="click", **point),
                dict(op="drag", **drag),
                dict(op="explain", text="完成", seconds=0.12),
            ]
            job = asyncio.create_task(call("demonstrate", steps=sequence))
            for i in [1, 2, 3]:
                s = await until(lambda s, i=i: s["paused"] and s["step"] == i)
                assert s["pause_reason"] == "step" and s["completed"] == i - 1 and s["total"] == 3, s
                await call("resume")
            st = await job
            assert st["completed"] == 3
            passed("manual checkpoints exactly once per step")
            await call("set_mode", manual=False)
            await call("review", offset=2)
            assert (await call("status"))["paused"]
            await call("review", True, offset=39)
            await call("resume")
            await call("hotkey", keys="Ctrl + Shift + S", text="快捷键演示", seconds=0.1)
            await call("type", value="中文🎯教程", text="中文输入", seconds=0.1)
            await call("highlight", x=0, y=0, x2=120, y2=180, text="左上角", seconds=0.1)
            await call("hover", **point)
            await call("scroll", ticks=-2, **point)
            await call("demonstrate", steps=[dict(op="scroll", ticks=3, **point)])
            await call(
                "demonstrate",
                steps=[
                    dict(op="drag", **dict(drag, shape=shape)) for shape in ("rectangle", "circle", "arrow")
                ],
            )
            await call("clear_annotations")
            await call("hide")
            assert (await call("status"))["active"]
            passed("safe virtual keyboard + 3 shapes + hide/clear")
            if live:
                img = await call("sequence", steps=sequence)
                assert img[:8] == b"\x89PNG\r\n\x1a\n"
                passed("clean screenshot reply")
            job = asyncio.create_task(call("wait", True, seconds=15))
            await until(lambda s: s["busy"])
            t0 = time.monotonic()
            await call("stop")
            assert "停止" in await job
            assert time.monotonic() - t0 < 0.8
            assert not (await call("status"))["active"]
            await call("move", True, **point)
            passed("stop interrupts waiter, no input after stop")
            for i in range(3):
                a = await call("start")
                assert a["session"] == i + 2 and not a["paused"] and not a["notes"]
                assert not a["manual"] and a["speed"] == 1 and a["mode"] == "teach"
                await call("stop")
            passed("three restart cycles clear state")
        finally:
            await call("stop")
    print("TOTAL", len(checks))


if __name__ == "__main__":
    asyncio.run(run())
