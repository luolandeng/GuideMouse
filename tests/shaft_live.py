"""Opt-in test of the real GuideMouse MCP; run only on an authorized idle AutoCAD desktop."""

import argparse
import asyncio
import base64
import json
import os
import sys
import time
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parents[1]


async def main(args):
    server = args.server.resolve()
    params = StdioServerParameters(command=sys.executable, args=["-X", "utf8", str(server)])
    dest = ROOT / "runtime"
    with open(os.devnull, "w") as err:
        async with stdio_client(params, errlog=err) as streams, ClientSession(*streams) as c:
            await c.initialize()

            async def call(name, **kw):
                resp = await c.call_tool(name, kw)
                if resp.isError:
                    raise RuntimeError(resp.content[0].text[:650])
                item = resp.content[0]
                return base64.b64decode(item.data) if item.type == "image" else json.loads(item.text)

            async def collect(name, **kw):
                result = await call(name, **kw)
                while isinstance(result, dict) and result.get("pending"):
                    print(
                        "step",
                        result["step"],
                        "elapsed",
                        result.get("elapsed_ms"),
                        "reason",
                        result["reason"],
                        flush=True,
                    )
                    if result.get("learner_question"):
                        print("Question pending on the local panel", flush=True)
                    result = await call("lesson_result", timeout=5)
                return result

            st = await call("status")
            print(st["version"], st["connection"], flush=True)
            assert st["version"] == "4.12.0" and not st["active"]
            await call("start", pointer="shared", compact=True, mode="teach", speed=args.speed)
            disconnect = False
            start = time.monotonic()
            try:
                await collect("focus_app", application="autocad", wait_seconds=15)
                await asyncio.sleep(0.22)

                async def shot(tag, rect):
                    data = await collect(
                        "screenshot", region=dict(zip(("x", "y", "x2", "y2"), rect, strict=True))
                    )
                    (dest / (tag + ".png")).write_bytes(data)

                await shot("ribbon47", (0, 0, min(st["width"], 1550), 215))
                if args.stage in ("draw", "inspect"):
                    check = await collect("autocad_shaft", stage="inspect")
                    print("inspect", check, flush=True)
                    if args.stage == "inspect":
                        return
                    assert check["settings"]["CMDACTIVE"] == 0
                    options = {}
                else:
                    info = await collect("autocad_shaft", stage="checkpoint")
                    print("verified", {k: v for k, v in info.items() if k != "checkpoint_id"}, flush=True)
                    if args.stage == "checkpoint" or info["complete"]:
                        return
                    if args.expected is None or args.expected != info["entities"]:
                        raise RuntimeError("Expected entity count must match reviewed sheet.")
                    options = dict(checkpoint_id=info["checkpoint_id"])
                if args.until:
                    options["until"] = args.until
                if args.disconnect_midline:
                    if args.stage != "resume" or args.expected != 14 or args.until:
                        raise ValueError("Use the verified 14-entity bend checkpoint for this test.")
                    job = await call("autocad_shaft", stage="resume", **options)
                    if not job.get("pending"):
                        raise RuntimeError("Expected an in-flight lesson")
                    while True:
                        state = await call("status")
                        if (
                            not state["active"]
                            or not state["busy"]
                            or state["paused"]
                            or state["step"] > 35
                        ):
                            raise RuntimeError("Lesson stopped or left test range.")
                        if state["step"] == 35 and state["phase"] == "explaining":
                            paused = await call("pause")
                            assert paused["paused"] and paused["step"] == 35
                            disconnect = True
                            print("Test disconnect at", paused["step"], paused["phase"], flush=True)
                            return
                        await asyncio.sleep(0.065)
                result = await collect("autocad_shaft", stage=args.stage, **options)
                result["elapsed"] = round(time.monotonic() - start, 2)
                result["server_pid"] = st["connection"]["server_pid"]
                result["host_pid"] = st["connection"]["host_pid"]
                key = "shaft47-" + str(result["entities"])
                print("verified result", result, flush=True)
                (dest / (key + ".json")).write_text(
                    json.dumps(result, ensure_ascii=False, indent=2), encoding="utf8"
                )
                await shot(key, (0, 0, st["width"], st["height"]))
            finally:
                state = await call("status")
                print(
                    "end",
                    {k: state[k] for k in ("active", "paused", "interruption", "step", "reason")},
                    flush=True,
                )
                if state["active"] and not disconnect:
                    await call("stop")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--server", type=Path, default=ROOT / "server.py")
    parser.add_argument("--stage", choices=["inspect", "draw", "checkpoint", "resume"], required=True)
    parser.add_argument("--until", choices=["bend", "outline", "first_circle", "views", "lengths"])
    parser.add_argument("--expected", type=int)
    parser.add_argument("--disconnect-midline", action="store_true")
    parser.add_argument("--speed", type=float, choices=[0.5, 1, 1.5, 2], default=1)
    try:
        asyncio.run(main(parser.parse_args()))
    except BaseExceptionGroup as group:
        import traceback

        traceback.print_exception(group)
        sys.exit(1)
