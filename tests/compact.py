"""Measure the real stdio descriptions and validate the compact offline client."""

import asyncio
import json
import os
import statistics
import sys
import time
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

root = Path(__file__).resolve().parents[1]


async def measure(script, lite=False, exercise=False):
    args = ["-X", "utf8", str(script)] + (["--lite"] if lite else [])
    begin = time.perf_counter()
    with open(os.devnull, "w") as err:
        async with (
            stdio_client(StdioServerParameters(command=sys.executable, args=args), errlog=err) as (a, b),
            ClientSession(a, b) as c,
        ):
            setup = await c.initialize()
            tools = await c.list_tools()
            rows = tools.model_dump(exclude_none=True, by_alias=True)
            size = len(json.dumps(rows, ensure_ascii=False, separators=(",", ":")).encode())
            print(
                script.parent.name,
                "lite" if lite else "full",
                len(tools.tools),
                "tools",
                size,
                "schema bytes",
                len((setup.instructions or "").encode()),
                "instructions bytes",
                round(time.perf_counter() - begin, 3),
                "s init+list",
                flush=True,
            )
            if not exercise:
                return
            names = {t.name for t in tools.tools}
            assert names == set(
                "start screenshot run control lesson hotkey lesson_result stop course locate_controls cad_draft inspect_ui explain_ui teach_ui click_and_verify".split()
            )

            async def call(n, err=False, **kw):
                r = await asyncio.wait_for(c.call_tool(n, kw), 10)
                assert bool(r.isError) == err, (n, r.content[0].text[:150])
                if err:
                    return r.content[0].text
                return json.loads(r.content[0].text)

            await call("start", True, pointer="shared")
            s = await call("start", mode="fast", speed=2, appearance="dark", motion="reduced")
            assert s["appearance"] == "dark" and s["reduced_motion"]
            s = await call("control", action="mode", appearance="light", motion="standard")
            assert s["appearance"] == "light" and not s["reduced_motion"]
            assert s["pointer"] == "virtual" and s["active"]
            fill = dict(op="fill", x=510, y=305, text="输入主题检索词", value="充电桩 + 充电站")
            move = dict(op="move", x=300, y=300, text="主题栏", seconds=2)
            for steps in [
                [dict(fill, value="")],
                [dict(fill, value="a\nb")],
                [fill, move],
                [dict(move, value="文本")],
                [dict(fill, button="double")],
            ]:
                await call("run", True, steps=steps, capture=False)
            await call("run", True, steps=[move], capture=False, region=dict(x=0, y=0, x2=20, y2=20))
            await call("screenshot", True, region=dict(x=0, y=0, x2=0, y2=20))
            await call("control", action="mode", manual=True)
            job = asyncio.create_task(call("run", steps=[move, fill], capture=False))
            for i in [1, 2]:
                for _ in range(50):
                    await asyncio.sleep(0.03)
                    state = await call("control")
                    if state["paused"] and state["step"] == i:
                        break
                assert state["paused"] and state["step"] == i, state
                await call("control", action="resume")
            assert (await job)["completed"] == 2
            print("PASS compact manual guard, last-step fill, invalid input and region rejection")
            await call("control", action="mode", manual=False, speed=1)
            samples = []
            for _ in range(4):
                t = time.perf_counter()
                done = await call("run", steps=[move, fill], capture=False)
                samples.append(round(time.perf_counter() - t, 3))
                assert done["completed"] == 2
            print(
                "PASS simulated form (two steps, explicit 2 s first caption) median",
                statistics.median(samples),
            )
            job = asyncio.create_task(call("run", True, steps=[move] * 8, capture=False))
            await asyncio.sleep(0.13)
            await call("control", action="pause")
            assert (await call("control"))["paused"]
            await call("stop")
            await job
            assert not (await call("control"))["active"]
            print("PASS compact pause and stop")


async def main():
    if len(sys.argv) > 1:
        await measure(Path(sys.argv[1]))
    await measure(root / "server.py")
    await measure(root / "server.py", True)
    await measure(root / "tests/offline_server.py", True, True)


asyncio.run(main())
