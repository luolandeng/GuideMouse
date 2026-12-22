"""Replay timed PNGs from a local Edge form through stdio and the QA host. No desktop access."""

import asyncio
import base64
import io
import json
import os
import statistics
import sys
import tempfile
import time
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from PIL import Image
from playwright.sync_api import sync_playwright

root = Path(__file__).resolve().parent
box = dict(x=120, y=110, x2=720, y2=310)
step = dict(op="click", x=410, y=239, text="查看检索结果", seconds=0.05)


def make_frames(folder):
    shots = {}
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge", headless=True)
        page = browser.new_page(viewport={"width": 600, "height": 200}, offline=True)
        page.set_content("""<!doctype html><meta charset=utf-8><style>
        body{background:white;margin:0;color:#193654;font:24px Microsoft YaHei}
        input{margin:10px;width:490px;padding:6px;font:inherit}
        section{padding:12px 20px;background:#eaf3ff;color:#112240}
        small{display:block;margin:12px 20px}i{display:block;width:1px;height:20px;background:white}</style>
        <input placeholder="请输入主题词" aria-label="主题"><section>高级检索</section><small></small><i></i>""")

        def shoot(key):
            shots[key] = page.screenshot()

        shoot("empty")
        page.locator("input").fill("充电桩")
        page.locator("section").click()
        shoot("typed")
        page.locator("section").evaluate("e=>e.textContent='正在检索'")
        shoot("loading")
        page.locator("section").evaluate("e=>e.textContent='共找到  28 条结果'")
        page.locator("small").evaluate("e=>e.textContent='充电站选址与服务范围优化'")
        shoot("done")
        page.locator("i").evaluate("e=>e.style.background='black'")
        shoot("caret")
        browser.close()
    scenes = {
        "loaded": {0: "empty", 60: "done"},
        "staged": {0: "empty", 20: "typed", 350: "loading", 780: "done"},
        "flicker": {0: "empty", 30: "done", 110: "empty", 450: "done"},
        "same": {0: "done", 100: "caret"},
        "miss": {0: "empty", 60: "typed"},
        "slow": {0: "empty", 1400: "done"},
    }
    for name, items in scenes.items():
        path = folder / name
        path.mkdir()
        for ms, key in items.items():
            (path / f"{ms:05}.png").write_bytes(shots[key])
    # A 300 x 72 target crop. Its center falls inside 共找到.
    for key, left in [("center", -100), ("offpoint", 0)]:
        path = folder / key
        path.mkdir()
        with Image.open(io.BytesIO(shots["done"])) as im:
            im.crop((left, 60, left + 300, 132)).save(path / "00000.png")
    return shots


async def run(folder, shots, lite):
    args = ["-X", "utf8", str(root / "offline_server.py"), "--frames", str(folder)] + (
        ["--lite"] if lite else []
    )
    params = StdioServerParameters(command=sys.executable, args=args)
    with open(os.devnull, "w") as logs:
        async with stdio_client(params, errlog=logs) as (a, b), ClientSession(a, b) as c:
            await c.initialize()
            cmd = "run" if lite else "sequence"

            async def call(n, bad=False, **kw):
                if lite and n in ("status", "pause", "resume"):
                    kw = dict(action=n, **kw)
                    n = "control"
                r = await asyncio.wait_for(c.call_tool(n, kw), timeout=9)
                assert bool(r.isError) == bad, (n, str(r.content[0])[:300])
                return r.content

            def scene(name):
                (folder / "scene.txt").write_text(name, encoding="utf-8")

            async def check(name, needle, state, minimum=0, observe_only=False):
                scene(name)
                t = time.monotonic()
                r = await call(
                    "screenshot" if observe_only else cmd,
                    region=box,
                    wait_for=needle,
                    **({} if observe_only else {"steps": [step]}),
                )
                elapsed = time.monotonic() - t
                assert [x.type for x in r] == ["text", "image"]
                report = json.loads(r[0].text)
                print(
                    cmd,
                    name,
                    needle,
                    report["state"],
                    report["frames"],
                    report["wait_ms"],
                    "ms",
                    round(elapsed, 3),
                    "s total",
                    flush=True,
                )
                assert (
                    report["state"] == state
                    and report["origin"] == [120, 110]
                    and report["wait_ms"] >= minimum
                ), report
                assert report["completed"] == (0 if observe_only else 1)
                image = Image.open(io.BytesIO(base64.b64decode(r[1].data))).convert("RGB")
                assert image.size == (600, 200)
                if state != "timeout":
                    assert (
                        image.tobytes()
                        == Image.open(io.BytesIO(shots["caret" if name == "same" else "done"]))
                        .convert("RGB")
                        .tobytes()
                    )
                return report["wait_ms"]

            await call("start", mode="fast", speed=2)
            await call(cmd, True, steps=[step], wait_for="change")
            await call(cmd, True, steps=[step], region=dict(x=0, y=0, x2=2100, y2=1000), wait_for="change")
            await call(cmd, True, steps=[step], region=box, wait_for="  ")
            if lite:
                await call(cmd, True, steps=[step], wait_for="change", region=box, capture=False)
            scene("loaded")
            assert [x.type for x in await call("screenshot", region=box)] == ["image"]
            checked = dict(step, check=dict(box, label="共找到"))
            await call(cmd, True, steps=[checked], region=box)
            await call(cmd, True, steps=[dict(step, check=dict(box, label="change")), step], region=box)
            await call(cmd, True, steps=[checked, step])
            await call(cmd, True, steps=[dict(step, op="fill", value="选址"), step], region=box)
            await call(cmd, True, steps=[step, dict(step, target="change")], region=box)
            r = await call(cmd, steps=[checked, step], region=box)
            info = json.loads(r[0].text)
            assert info["state"] == "completed" and info["completed"] == 2, info
            assert info["checks"][0]["state"] == "matched" and r[1].type == "image"
            scene("miss")
            r = await call(cmd, steps=[checked, step], region=dict(x=1, y=1, x2=2, y2=2))
            info = json.loads(r[0].text)
            assert info["state"] == "timeout" and info["completed"] == 1, info
            assert info["origin"] == [120, 110] and info["checks"][0]["state"] == "timeout"
            print("PASS", cmd, "checked continuation, early stop, failure crop", flush=True)
            target = dict(step, target="共找到")
            mini = dict(x=260, y=203, x2=560, y2=275)
            scene("center")
            info = json.loads((await call(cmd, steps=[target], region=mini))[0].text)
            assert info["completed"] == 1 and info["checks"][0]["kind"] == "target", info
            scene("offpoint")
            info = json.loads((await call(cmd, steps=[target, step], region=box))[0].text)
            assert info["completed"] == 0 and info["state"] == "timeout", info
            print("PASS", cmd, "target hit and nearby decoy", flush=True)
            samples = []
            samples.append(await check("loaded", "change", "changed", 170))
            samples.append(await check("staged", "共找到", "matched", 780))
            await check("flicker", "change", "changed", 470)
            if lite:
                samples.append(await check("slow", "共找到", "matched", 1400))
                await check("same", "change", "timeout", 3000)
                await check("same", "共找到", "timeout", 3000)
                await check("miss", "共找到", "timeout", 3000)
                await check("same", "共找到", "matched", 120, True)
                print(
                    "observed median",
                    statistics.median(samples),
                    "ms against illustrative 2000 ms fixed wait",
                    flush=True,
                )
            scene("slow")
            job = asyncio.create_task(call(cmd, steps=[checked, step], region=box))
            for _ in range(50):
                await asyncio.sleep(0.045)
                s = json.loads((await call("status"))[0].text)
                if s["phase"] == "observing":
                    break
            assert s["phase"] == "observing"
            await call("pause")
            await asyncio.sleep(0.42)
            assert not job.done()
            await call("resume")
            report = json.loads((await job)[0].text)
            assert report["completed"] == 2 and report["state"] == "completed"
            scene("same")
            job = asyncio.create_task(call(cmd, True, steps=[checked, step], region=box))
            await asyncio.sleep(0.32)
            await call("stop")
            await job
            assert not json.loads((await call("status"))[0].text)["active"]
            print("PASS", cmd, "invalid parameters, single frame, pause, return, stop", flush=True)


with tempfile.TemporaryDirectory() as t:
    folder = Path(t)
    samples = make_frames(folder)
    for lite in (True, False):
        asyncio.run(run(folder, samples, lite))
