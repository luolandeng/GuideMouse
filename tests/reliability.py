"""Fault and pacing tests for the isolated --offline host. No desktop input or screenshots."""

import asyncio
import json
import statistics
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

base = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(base))
from guidemouse import bridge
from guidemouse.bridge import InFlight, Renderer, Stopped

qa = base / "runtime" / "Preview.Host.exe"


def offline():
    return Renderer(qa, offline=True)


async def until(test, deadline=3):
    start = time.monotonic()
    while not test():
        if time.monotonic() - start > deadline:
            raise AssertionError("timeout")
        await asyncio.sleep(0.03)


async def lifecycle():
    r = offline()
    bridge.request = r.request
    controller = InFlight()
    try:
        assert r.request("start")["active"]
        competitor = offline()
        try:
            try:
                competitor.request("start")
            except Stopped as e:
                assert "另一位" in str(e)
            else:
                raise AssertionError("A second renderer acquired the active session")
        finally:
            competitor.close()
        print("PASS cross-process exclusion", flush=True)
        original = r.process_id
        for _ in range(8):
            r.request("stop")
            assert r.request("start")["active"]
        assert r.process_id == original
        with ThreadPoolExecutor(10) as pool:
            results = list(pool.map(lambda n: r.request("status"), range(160)))
            assert len(results) == 160 and all(t["session"] == 9 for t in results)
        print("PASS 8 start-stop cycles + 160 concurrent status replies", flush=True)

        def demo():
            return r.request("wait", seconds=10)

        consumer = asyncio.create_task(controller.begin(demo))
        await until(lambda: r.request("status")["phase"] == "waiting")
        r.request("pause")
        consumer.cancel()
        try:
            await consumer
        except asyncio.CancelledError:
            pass
        else:
            raise AssertionError("cancellation ignored")
        await controller.finish_stop()
        assert not r.request("status")["active"] and controller.task is None
        assert "客户端取消" in r.request("status")["reason"]
        print("PASS cancellation drains in-flight result", flush=True)
        r.request("start")
        # Simulate a long-running lesson detaching from a client's short tool timeout.
        controller.task = asyncio.create_task(asyncio.to_thread(demo))
        await until(lambda: r.request("status")["busy"])
        r.request("pause")
        first = await controller.collect(0.1)
        assert first["pending"] and first["paused"]
        try:
            await controller.begin(demo)
        except RuntimeError as e:
            assert "lesson_result" in str(e)
        else:
            raise AssertionError("A duplicate action was accepted")
        r.request("stop")
        await controller.finish_stop()
        assert controller.task is None and not controller.detached
        r.request("start")
        response = await controller.begin(lambda: r.request("wait", seconds=0.05))
        assert response["completed"] == 1
        print("PASS detached pending task, duplicate refused, stop, immediate next session", flush=True)
        lost = asyncio.create_task(asyncio.to_thread(demo))
        await until(lambda: r.request("status")["busy"])
        r.request("pause")
        process = r._p
        r.close()
        try:
            await asyncio.wait_for(lost, timeout=2)
        except Stopped:
            pass
        else:
            raise AssertionError("Renderer survived pipe EOF")
        assert process.poll() is not None and r.process_id is None
        print("PASS pipe closed while paused, worker terminated", flush=True)
    finally:
        r.close()


def benchmark():
    r = offline()
    try:
        r.request("start")
        rows = []
        steps = [
            dict(op="move", x=480, y=330, title="选工具", text="选择圆工具。"),
            dict(op="click", x=680, y=390, title="圆心", text="在十字中心单击。"),
            dict(
                op="drag", x=680, y=390, x2=890, y2=390, shape="circle", title="半径", text="向右拖出外圆。"
            ),
        ]
        for mode, speed in [("teach", 1), ("fast", 1), ("fast", 2)]:
            samples = []
            for _ in range(2):
                r.request("mode", mode="fast", speed=2)
                r.request("move", x=380, y=270, text="准备", seconds=0.02)
                r.request("mode", mode=mode, speed=speed)
                start = time.monotonic()
                out = r.request("sequence", steps=steps, capture=False)
                samples.append(round(time.monotonic() - start, 3))
                assert out["completed"] == 3
                r.request("clear")
            rows.append(
                dict(mode=mode, speed=speed, seconds=samples, median=round(statistics.median(samples), 3))
            )
        assert rows[0]["median"] > rows[1]["median"] > rows[2]["median"]
        print("PASS offline pace", json.dumps(rows), flush=True)
    finally:
        r.close()


if __name__ == "__main__":
    asyncio.run(lifecycle())
    if "--pace" in sys.argv:
        benchmark()
