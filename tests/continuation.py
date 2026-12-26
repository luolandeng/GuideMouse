"""FastMCP at the model interface, using fake input and a one-pixel result instead of a desktop."""

from __future__ import annotations

import asyncio
import base64
import json
import sys
import threading
from pathlib import Path
from unittest.mock import patch

from mcp.server.fastmcp import Image

base = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(base))
import server
from guidemouse import bridge

PIXEL = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
)


def first(result):
    if isinstance(result, tuple):
        result = result[0]
    return result[0]


class Fixture:
    def __init__(self):
        self.go = threading.Event()
        self.count = 0
        self.stopped = False
        self.state = dict(
            active=True,
            note_id=1,
            paused=True,
            feedback="为什么要共用一个圆心？",
            pause_reason="question",
            step=2,
            total=3,
        )

    def request(self, op, **args):
        if op == "sequence":
            self.count += 1
            if not self.go.wait(6):
                raise TimeoutError("Worker blocked")
            if self.stopped:
                raise bridge.Stopped("已停止。")
            if args.get("capture"):
                return Image(data=PIXEL, format="png")
            return {"completed": 3}
        if op == "reply":
            self.state.update(pause_reason="reply")
        elif op == "resume":
            self.state.update(paused=False, pause_reason="")
            self.go.set()
        elif op == "stop":
            self.stopped = True
            self.state.update(active=False, paused=False)
            self.go.set()
        elif op != "status":
            raise AssertionError(op)
        return dict(self.state)


async def test(image, interrupt):
    fixture = Fixture()
    method = "sequence" if image else "demonstrate"

    async def call(name, **kw):
        return first(await server.mcp.call_tool(name, kw))

    async def text(name, **kw):
        return json.loads((await call(name, **kw)).text)

    steps = [dict(op="click", x=305, y=210, text="选择圆心。") for _ in range(3)]
    with patch.object(server, "request", fixture.request), patch.object(bridge, "request", fixture.request):
        try:
            notice = await text(method, steps=steps)
            assert notice["pending"] and notice["learner_question"] == fixture.state["feedback"]
            assert (await text("status"))["pending_result"]
            try:
                await call(method, steps=steps)
            except Exception as exc:
                assert "lesson_result" in str(exc), str(exc)
            else:
                raise AssertionError("Duplicate action accepted")
            await call("answer", text="这样两个圆才能同心。")
            assert not fixture.go.is_set()
            no_repeat = await text("lesson_result", timeout=0.03)
            assert no_repeat["pending"] and not no_repeat["learner_question"]
            fixture.state.update(note_id=2, pause_reason="question", feedback="能再看一遍吗？")
            next_notice = await text("lesson_result", timeout=2)
            assert next_notice["learner_question"] == fixture.state["feedback"]
            assert next_notice["lesson"] == notice["lesson"]
            if interrupt:
                await call("stop")
            else:
                await call("resume")
                report = await call("lesson_result", timeout=2)
                if image:
                    assert report.type == "image" and base64.b64decode(report.data) == PIXEL
                else:
                    assert json.loads(report.text) == {"completed": 3}
            assert not (await text("status"))["pending_result"]
            assert not (await text("lesson_result", timeout=0))["pending"]
            assert fixture.count == 1
            print("PASS", method, "stop" if interrupt else "resume", "after two questions, exactly once")
        finally:
            fixture.go.set()


async def detached_course():
    fixture = Fixture()
    cid = "a" * 32

    async def text(name, **kw):
        return json.loads(first(await server.mcp.call_tool(name, kw)).text)

    def run_course(fn, opts):
        assert opts["course_id"] == cid
        return fixture.request("sequence")

    with (
        patch.object(server, "request", fixture.request),
        patch.object(bridge, "request", fixture.request),
        patch.object(server.renderer, "exclusive", run_course),
    ):
        try:
            result = await text("course", action="resume", course_id=cid, ticket="temporary")
            assert result["pending"] and result["course_id"] == cid
            assert (await text("status"))["course_id"] == cid
            await text("resume")
            await asyncio.wait_for(asyncio.shield(bridge.pending.task), 2)
            try:
                await text("start")
            except Exception as exc:
                assert "lesson_result" in str(exc), str(exc)
            else:
                raise AssertionError("Restart discarded an uncollected course result")
            assert (await text("lesson_result"))["completed"] == 3
            assert "course_id" not in await text("status")
            assert fixture.count == 1
            print("PASS detached course identifies plan and survives premature start")
        finally:
            fixture.go.set()


async def main():
    await detached_course()
    for image in [True, False]:
        for stop in [True, False]:
            await test(image, stop)


if __name__ == "__main__":
    asyncio.run(main())
