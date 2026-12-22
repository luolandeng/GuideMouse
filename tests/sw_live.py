"""Manual integration test. Requires pre-authorized foreground SOLIDWORKS, creates ONE new unsaved sketch."""

import asyncio
import json
import sys
from pathlib import Path

import win32gui as gui
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

home = Path(__file__).resolve().parents[1]


async def main():
    if "--draw" not in sys.argv or "SOLIDWORKS" not in gui.GetWindowText(gui.GetForegroundWindow()):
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
            result = await call("solidworks_native_circles", prepare="--prepare" in sys.argv)
            print(json.dumps(result, ensure_ascii=False, indent=2), flush=True)
            assert len(result["entities"]) == 2
            assert result["entities"][0]["center_mm"] == result["entities"][1]["center_mm"]
        finally:
            await call("stop")


if __name__ == "__main__":
    asyncio.run(main())
