"""No desktop reads or input. Test public schemas, pinning, privacy projection and state transitions."""

import asyncio
import io
import json
import os
import sys
import time
import unittest
from pathlib import Path
from unittest.mock import Mock

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
import ask_here as ask


def observation():
    target = dict(
        name="动作",
        role="button",
        enabled=False,
        state="",
        source="uia",
        shortcut="",
        reference="abc123def123-0",
        value="hidden",
    )
    return dict(
        state="identified",
        application="fixture",
        target=target,
        controls=[target] * 10,
        question="这是做什么的？",
        caption="hidden",
    )


class QuestionTests(unittest.TestCase):
    def setUp(self):
        self.state = {"active": True, "paused": False, "ask_id": 7}
        self.request = Mock(
            side_effect=lambda op, **kw: (
                self.state if op == "status" else {"interface": {"state": "shown", "shown": True}}
            )
        )
        self.q = ask.Question(7, observation(), self.request)
        self.read = {"op": "inspect"}
        self.write = {"op": "explain", "text": "这个按钮还不能使用。"}

    def test_observation_has_no_raw_document_or_coordinates(self):
        r = self.q.reply(self.read)
        self.assertEqual(len(r["nearby"]), 5)
        self.assertFalse(r["target"]["enabled"])
        self.assertNotIn("hidden", str(r))
        self.assertNotIn("reference", str(r))

    def test_read_before_display(self):
        self.assertEqual(self.q.reply(self.write)["state"], "rejected")
        self.assertFalse(self.q.tried)

    def test_no_action_injection(self):
        self.q.reply(self.read)
        for op in ["click", "type", "screenshot", "start", "move", "hotkey"]:
            self.assertEqual(self.q.reply({"op": op, "text": "anything"})["state"], "rejected")
        self.assertTrue(all(c.args[0] == "status" for c in self.request.call_args_list))

    def test_pinned_once_no_redirection(self):
        self.q.reply(self.read)
        self.assertTrue(self.q.reply({**self.write, "target": "different", "x": 20})["shown"])
        self.assertEqual(self.request.call_args.kwargs["target"], observation()["target"]["reference"])
        self.assertEqual(self.q.reply(self.write)["state"], "expired")
        self.assertEqual(sum(c.args[0] == "ui_show" for c in self.request.call_args_list), 1)

    def test_new_question_supersedes(self):
        self.q.reply(self.read)
        self.state["ask_id"] += 1
        self.assertEqual(self.q.reply(self.write)["state"], "expired")

    def test_paused_stopped_and_cancelled(self):
        self.q.reply(self.read)
        for paused, active in [(True, True), (False, False)]:
            self.state.update(paused=paused, active=active)
            self.assertEqual(self.q.reply(self.write)["state"], "expired")
        self.state.update(paused=False, active=True)
        self.q.cancelled.set()
        self.assertEqual(self.q.reply(self.write)["state"], "expired")

    def test_expiry(self):
        self.q.started = time.monotonic() - 40
        self.assertEqual(self.q.reply(self.read)["state"], "expired")

    def test_fallback_final_needs_real_observation(self):
        line = json.dumps(
            {"type": "final", "text": "这是一个简短的界面讲解。", "reason": {"kind": "completed"}}
        ).encode()
        self.q.collect_final(io.BytesIO(line))
        self.assertFalse(self.q.shown)
        self.q.reply(self.read)
        self.q.collect_final(io.BytesIO(line))
        self.assertTrue(self.q.shown)

    def test_non_final_or_markup_does_not_render(self):
        self.q.reply(self.read)
        for kind, text in [
            ("delta", "这是还没有确认的文字。"),
            ("final", "<｜｜DSML｜｜ invoke>"),
            ("final", "https://invalid.example"),
            ("final", "x" * 80),
        ]:
            rec = {"type": kind, "text": text, "reason": {"kind": "completed"}}
            self.q.collect_final(io.BytesIO(json.dumps(rec).encode()))
            self.assertFalse(self.q.shown)

    def test_patch_contains_no_workbook_or_prompt(self):
        cfg = ask.settings("placeholder", b"test")
        self.assertNotIn("screenshot", json.dumps(cfg))
        self.assertEqual(cfg[0]["config"]["toolLoading"], "eager")

    def test_ask_only_schemas_and_bad_inputs(self):
        asyncio.run(self.schemas())

    async def schemas(self):
        args = ["-B", "-X", "utf8", str(root / "server.py"), "--ask-only"]
        with open(os.devnull, "w") as sink:
            async with (
                stdio_client(StdioServerParameters(command=sys.executable, args=args), errlog=sink) as (
                    r,
                    w,
                ),
                ClientSession(r, w) as c,
            ):
                await c.initialize()
                tools = {t.name: t.inputSchema for t in (await c.list_tools()).tools}
                self.assertEqual(
                    set(tools), {"start", "point_here", "inspect_ui", "explain_ui", "teach_ui", "lesson_result", "stop"}
                )
                self.assertFalse(tools["start"].get("properties", {}))
                for bad in [
                    {"application": "wrong/path", "label": "插入"},
                    {"application": "wps", "label": "插入", "wait_seconds": 6},
                    {"application": "wps", "label": "插入", "pointer": "shared"},
                ]:
                    self.assertTrue((await c.call_tool("point_here", bad)).isError)
                for bad in [
                    {"source": "cursor", "x": 5},
                    {"source": "point", "x": 7},
                    {"source": "overview", "allow_ocr": True},
                    {"source": "overview", "vision": "pixels"},
                    {"source": "outline", "vision": "pixels"},
                    {"source": "outline", "page": 2},
                    {"source": "outline", "allow_ocr": True, "vision": "off"},
                    {"source": "cursor", "vision": "off", "allow_ocr": True},
                    {"source": "cursor", "vision": "unknown"},
                    {"source": "cursor", "page": 2},
                    {"source": "overview", "page": 0},
                    {"source": "overview", "page": True},
                    {"source": "overview", "page": 11},
                    {"source": "point", "x": True, "y": 0},
                ]:
                    self.assertTrue((await c.call_tool("inspect_ui", bad)).isError)
                for invalid in [
                    {"expect": "appears"},
                    {"expect": "appears", "label": "搜索", "result_reference": "abc123def123-2"},
                    {"expect": "changed"},
                    {"scope": "right"},
                    {"seconds": True},
                    {"seconds": 91},
                    {"seconds": 0},
                    {"label": "x"},
                    {"label": "搜索", "region": {"x": 0, "y": 0, "x2": 1500, "y2": 1000}},
                ]:
                    args = {"reference": "abc123def123-0", "text": "试试这个。", **invalid}
                    self.assertTrue((await c.call_tool("teach_ui", args)).isError)
                self.assertTrue(
                    (await c.call_tool("explain_ui", {"reference": "bad", "text": "x"})).isError
                )


if __name__ == "__main__":
    unittest.main()
