"""Exercise the portable MCP through stdio and verify preview mapping, without a desktop."""

import asyncio
import json
import os
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

base = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(base))
from adapters.coordinates import hint, preview_point


async def main():
    box = (0, 75, 2560, 1515)
    assert hint((400, 225), (800, 450), box, "center") == dict(op="move", x=1280, y=795, text="center")
    for pt, region in [((-1, 0), box), ((800, 450), box), ((10, 10), (0, 0, 2560, 1600))]:
        try:
            preview_point(pt, (800, 450), region)
        except ValueError:
            continue
        raise AssertionError("Invalid projection accepted")
    args = StdioServerParameters(
        command=sys.executable,
        args=[str(base / "web" / "server.py")],
        env={"GUIDEMOUSE_HEADLESS": "1", "GUIDEMOUSE_BROWSER": os.getenv("GUIDEMOUSE_BROWSER", "")},
    )
    async with stdio_client(args) as (r, w), ClientSession(r, w) as c:
        await c.initialize()

        async def call(name="transport", **kw):
            response = await c.call_tool(name, kw)
            assert not response.isError, response.content
            return json.loads(response.content[0].text)

        point = dict(x=0.5, y=0.5, text="圆心")
        assert (await c.call_tool("guide", {"steps": [dict(point, x=2)]})).isError
        job = asyncio.create_task(call("guide", steps=[point, point]))
        await asyncio.sleep(0.25)
        assert (await call(action="pause"))["paused"]
        assert not (await call(action="resume"))["paused"]
        assert not (await call(action="stop"))["active"]
        assert (await job)["state"] == "stopped"
        assert await call("guide", steps=[point]) == {"state": "completed", "completed": 1}
        print("PASS coordinate bounds, invalid plan, pause, resume, stop, completed")


if __name__ == "__main__":
    asyncio.run(asyncio.wait_for(main(), 35))
