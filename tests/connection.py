"""Real stdio lifetime test, isolated Preview.Host. Never starts a desktop lesson."""

import asyncio
import json
import os
import sys
import time
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parents[1]


async def exercise(seconds: int):
    params = StdioServerParameters(
        command=sys.executable, args=["-X", "utf8", str(ROOT / "tests/offline_server.py")]
    )
    with open(os.devnull, "w") as err:
        async with stdio_client(params, errlog=err) as pipes, ClientSession(*pipes) as c:
            await c.initialize()

            async def call(name, *, error=False, **kw):
                result = await asyncio.wait_for(c.call_tool(name, kw), timeout=9)
                assert bool(result.isError) == error, result.content[0].text[:240]
                if error:
                    return result.content[0].text
                return json.loads(result.content[0].text)

            await call("start")
            state = await call("status")
            assert state["active"] and state["pointer"] == "virtual"
            key = (state["session"], state["connection"]["host_pid"], state["connection"]["generation"])
            begin = time.monotonic()
            plan = [
                dict(op="move", text="核对步骤", x=300 + j * 7, y=300, seconds=seconds / 12)
                for j in range(12)
            ]
            try:
                out = await call("demonstrate", steps=plan)
                latency = time.monotonic() - begin
                assert out.get("pending") and latency < 8.5, out
                print("First reply", round(latency, 2), "s | session / PID / generation", key, flush=True)
                lesson = out["lesson"]
                err = await call("demonstrate", error=True, steps=plan)
                assert "lesson_result" in err
                await call("pause")
                interrupted = await call("lesson_result", timeout=0.4)
                assert interrupted["paused"] and interrupted["lesson"] == lesson
                await call("resume")
                replies = reads = 0
                last = 0
                while out.get("pending"):
                    assert out["lesson"] == lesson and out["step"] >= last
                    last = out["step"]
                    replies += 1
                    query = asyncio.create_task(call("lesson_result"))
                    while not query.done():
                        s = await call("status")
                        assert (
                            s["session"],
                            s["connection"]["host_pid"],
                            s["connection"]["generation"],
                        ) == key
                        assert s["active"] and not s["connection"]["last_incident"]
                        reads += 1
                        await asyncio.wait({query}, timeout=0.35)
                    out = await query
                    if replies % 4 == 0:
                        print("progress", last, "status", reads, flush=True)
                    assert time.monotonic() - begin < seconds + 24
                assert out["completed"] == 12 and out["step"] == 12 and out["total"] == 12
                assert (await call("lesson_result", timeout=0))["pending"] is False
                s = await call("status")
                assert not s["pending_result"] and not s["busy"]
                print(
                    "PASS stdio",
                    round(time.monotonic() - begin, 2),
                    "s",
                    replies,
                    "pending replies",
                    reads,
                    "status reads, all steps exactly once; same renderer",
                    flush=True,
                )
            finally:
                await call("stop")
            assert not (await call("status"))["active"]


if __name__ == "__main__":
    asyncio.run(exercise(120 if "--long" in sys.argv else 12))
