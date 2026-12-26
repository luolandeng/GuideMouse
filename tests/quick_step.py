"""Offline tests for the one-use teaching bridge, a real stdio client and a fake view."""

import asyncio
import json
import os
import secrets
import sys
import threading
import time
import unittest
from multiprocessing.connection import Listener
from pathlib import Path
from unittest.mock import Mock

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import teach_here as quick
from guidemouse.direct import location_question, lookup, named_point
from guidemouse.outline import compact, model_input
from guidemouse.step import Step, explicit_result


def control(**overrides):
    item = dict(
        name="选项二",
        role="tab",
        source="uia",
        state="not_selected",
        enabled=True,
        reference="abcdef012345-1",
        location="top",
        auto_goal="selected",
        shortcut="",
        bounds=[111, 222, 333, 444],
        x=122,
        y=310,
        hwnd=112233,
        value="private-content",
    )
    item.update(overrides)
    return item


def view(*items):
    return dict(state="overview", controls=list(items), application="fixture", caption="private-caption")


class QuickTests(unittest.TestCase):
    def setUp(self):
        self.tip = {"id": 1, "text": "这里可以检查文档。"}
        self.owner = Mock(return_value=True)
        self.calls = []
        self.status = {"active": True, "paused": False, "pointer": "virtual"}
        self.target = control()

    def call(self, op, **args):
        self.calls.append((op, args))
        if op == "status":
            return self.status
        self.assertEqual(args["target"], "abcdef012345-1")
        self.assertIn(op, ("ui_show", "ui_teach"))
        if op == "ui_teach":
            return {"interface": {"state": "verified", "passed": True, "input_sent": False}}
        return {"interface": {"state": "shown", "shown": True, "hold_ms": 3100}}

    def step(self, **kwargs):
        return Step([self.target], self.call, self.owner, **kwargs)

    def test_no_document_or_coordinates(self):
        raw = view(self.target)
        items, payload = model_input("用途", raw)
        self.assertEqual(items, [self.target])
        self.assertEqual(json.loads(payload)["controls"][0][0], 1)
        for banned in ("abcdef", "private", "bounds", "112233", "hwnd", "locationX"):
            self.assertNotIn(banned, payload)
        safe = compact(raw)
        self.assertIn("abcdef012345-1", json.dumps(safe))
        self.assertNotIn("private", json.dumps(safe))

    def test_local_question(self):
        for phrase in ("选项二在哪里", "“选项二”在哪儿？", "请问「选项二」选项卡在哪?", "选项二按钮在哪里"):
            self.assertEqual(location_question(phrase), "选项二")
        for phrase in (
            "帮我打开选项二",
            "选项二在哪里，等我点",
            "选项二有什么用？",
            "选项二在哪里，核对一下",
        ):
            self.assertIsNone(location_question(phrase))

    def test_local_match(self):
        self.assertEqual(lookup(view(self.target), "选项二"), self.target)
        for v in [
            view(control(enabled=False)),
            view(control(source="ocr")),
            view(control(source="pixels")),
            view(control(role="edit")),
            view(control(), control(reference="abcdef012345-2", enabled=False)),
            view(control(name="选项二和三")),
            {"state": "protected"},
        ]:
            self.assertIsNone(lookup(v, "选项二"))

    def test_fast_mcp(self):
        owner = {"app": "fixture.exe", "hwnd": 1}
        target = Mock(return_value=owner)
        request = Mock(
            side_effect=[self.status, {"interface": view(self.target)}, {"interface": {"shown": True}}]
        )
        result = named_point(request, target, "FIXTURE.exe", "选项二", None)
        self.assertTrue(result["shown"])
        self.assertEqual([c.args[0] for c in request.call_args_list], ["status", "ui_probe", "ui_show"])
        self.assertFalse(request.call_args_list[1].kwargs["capture"])
        self.assertEqual(request.call_args.kwargs["target"], self.target["reference"])

    def test_no_other_window(self):
        owner = {"app": "fixture.exe", "hwnd": 1}
        target = Mock(return_value=owner)
        request = Mock()
        self.assertEqual(named_point(request, target, "other", "选项二", None)["state"], "switch_required")
        request.assert_not_called()
        for mode in ({"paused": True}, {"pointer": "shared"}, {"active": False}):
            request = Mock(return_value={**self.status, **mode})
            self.assertFalse(named_point(request, target, "fixture", "选项二", None)["shown"])
            request.assert_called_once_with("status")
        target.side_effect = [owner, owner, {**owner, "hwnd": 2}]
        request = Mock(side_effect=[self.status, {"interface": view(self.target)}])
        self.assertFalse(named_point(request, target, "fixture", "选项二", None)["shown"])
        self.assertEqual(request.call_count, 2)

    def test_local_stop(self):
        request = Mock(
            side_effect=[
                {"interface": view(self.target)},
                self.status,
                {"interface": {"shown": True}},
                {"active": False},
            ]
        )
        self.assertEqual(quick.local_tip(request, self.owner, "选项二", Mock()), {"state": "stopped"})
        self.assertEqual(
            [c.args[0] for c in request.call_args_list], ["ui_probe", "status", "ui_show", "status"]
        )
        self.assertIsNone(
            quick.local_tip(Mock(return_value={"interface": view()}), self.owner, "选项二", Mock())
        )

    def test_tab_scope_retains_icon_lookup(self):
        self.assertTrue(quick.tab_question("请切到对应的选项卡。"))
        self.assertTrue(quick.tab_question("Which tab opens the toolbox?"))
        self.assertFalse(quick.tab_question("在这个选项卡中点哪个图标？"))
        self.assertFalse(quick.tab_question("这个图标长什么样？"))
        self.assertFalse(quick.tab_question("现在已经打开插入选项卡。我想把照片放进文档。"))
        self.assertFalse(quick.tab_question("点击选项卡下面的图标。"))
        self.assertFalse(quick.tab_question("要找哪个选项卡里的按钮？"))

    def test_reject_sensitive_and_duplicated_input(self):
        items = [
            control(reference=f"abcdef012345-{i}", name=n)
            for i, n in enumerate(
                [
                    "用户账户",
                    "Password",
                    "a@b",
                    "123456",
                    "key.docx",
                    "https://example.org",
                    "token=abc",
                    "浏览\u202e",
                ],
                1,
            )
        ]
        self.assertFalse(compact(view(*items))["controls"])
        self.assertFalse(compact(view(control(role="link"), control(source="pixels")))["controls"])
        self.assertEqual(len(compact(view(self.target, self.target))["controls"]), 1)
        self.assertFalse(compact({"state": "protected", "controls": [self.target]})["controls"])

    def test_bounded(self):
        raw = view(*(control(name="甲" * 42, reference=f"abcdef012345-{i}") for i in range(1, 100)))
        self.assertTrue(compact(raw)["partial"])
        self.assertLess(
            len(json.dumps(compact(raw), ensure_ascii=False, separators=(",", ":")).encode()), 8000
        )
        items, payload = model_input("问题", raw)
        self.assertEqual(len(items), len(json.loads(payload)["controls"]))
        self.assertLessEqual(len(items), 80)

    def test_show_once_and_hold(self):
        task = self.step()
        t = time.monotonic()
        self.assertTrue(task.execute(self.tip)["shown"])
        self.assertLess(abs(task.hold_until - t - 3.1), 0.25)
        self.assertEqual(task.execute(self.tip)["state"], "expired")
        self.assertEqual([v[0] for v in self.calls], ["status", "ui_show"])

    def test_no_coordinates_or_input_authority(self):
        for change in (
            {"id": 0},
            {"id": True},
            {"id": 2},
            {"text": "<execute>"},
            {"text": "x" * 69},
            {"text": "file://abc"},
            {"x": 12},
            {"target": "other"},
            {"action": "click"},
            {"practice": 1},
            {"text": "\n"},
            {"input": "a"},
        ):
            self.assertEqual(self.step().execute({**self.tip, **change})["state"], "rejected")
        self.assertFalse(self.calls)

    def test_old_view_and_wrong_mode(self):
        self.owner.return_value = False
        self.assertEqual(self.step().execute(self.tip)["state"], "stale")
        self.owner.return_value = True
        self.status["pointer"] = "shared"
        self.assertEqual(self.step().execute(self.tip)["state"], "stopped")
        self.status.update(active=False, pointer="virtual")
        self.assertEqual(self.step().execute(self.tip)["state"], "stopped")
        self.assertTrue(all(op == "status" for op, _ in self.calls))

    def test_expiry_and_change_on_dispatch(self):
        task = self.step()
        task.begun -= 41
        self.assertEqual(task.execute(self.tip)["state"], "expired")
        self.owner.side_effect = [True, False]
        self.assertEqual(self.step().execute(self.tip)["state"], "stale")
        self.assertEqual([op for op, _ in self.calls], ["status"])

    def test_disarm_during_pause(self):
        self.status["paused"] = True
        task = self.step()
        cancel = threading.Timer(0.05, task.cancelled.set)
        cancel.start()
        self.assertEqual(task.execute(self.tip)["state"], "stopped")
        self.assertTrue(all(op == "status" for op, _ in self.calls))
        cancel.join()

    def test_controlled_resume(self):
        self.status["paused"] = True
        trigger = threading.Timer(0.05, lambda: self.status.update(paused=False))
        trigger.start()
        self.assertTrue(self.step().execute(self.tip)["shown"])
        self.assertEqual(self.calls[-1][0], "ui_show")
        trigger.join()

    def test_review_needs_supported_transition(self):
        for bad in (
            {"seconds": True},
            {"seconds": 0},
            {"expect": "off"},
            {"label": "密码"},
            {"expect": "appears"},
            {"label": "000000"},
            {"label": "zz", "scope": "outside"},
        ):
            self.assertIsNone(self.step().review(self.target, bad))
        check = self.step().review(self.target, {"label": "章节", "scope": "top_right"})
        self.assertEqual((check["value"], check["shape"]), ("selected", "right"))
        self.assertTrue(self.step().execute({**self.tip, "practice": True})["passed"])
        self.assertEqual(self.calls[-1][0], "ui_teach")

    def test_explicit_label_is_not_silently_dropped(self):
        ask = "切换页签后，核对选中状态和左上方新出现的“章节”按钮。"
        self.assertEqual(explicit_result(ask), ("章节", "left"))
        for other in ("检查不要出现“标题”", "只讲解“菜单”的意思", "核对出现“标题”和出现“菜单”"):
            self.assertIsNone(explicit_result(other))
        self.step(question=ask).execute({**self.tip, "practice": True, "expect": "appears"})
        self.assertEqual(
            self.calls[-1][1]["check"],
            {"value": "selected", "shape": "left", "label": "章节", "seconds": 18},
        )

    def test_tentative_shape_and_ocr_never_act(self):
        for item in (
            control(
                name="竖线分支",
                role="icon",
                state="unknown",
                source="pixels",
                enabled=None,
                visual="branch_nodes",
                shape_hint="竖线分支",
            ),
            control(name="章节", role="label", state="unknown", source="ocr", enabled=None),
        ):
            self.target = item
            self.assertIn("unconfirmed", model_input("在哪", view(item))[1])
            result = self.step().execute({"id": 1, "text": "点击这里", "practice": True})
            self.assertTrue(result["shown"])
            self.assertIn("notice", result)
            self.assertEqual(self.calls[-1][0], "ui_show")
            self.assertIn("悬停", self.calls[-1][1]["text"])
            self.assertNotIn("check", self.calls[-1][1])

    def test_disabled_no_click(self):
        self.target = control(enabled=False)
        self.step().execute({"id": 1, "text": "直接点击它", "practice": True})
        self.assertNotIn("点击", self.calls[-1][1]["text"])
        self.assertEqual(self.calls[-1][0], "ui_show")

    def test_no_repeated_hover_reminder(self):
        self.target = control(name="图案", role="label", state="unknown", source="ocr", enabled=None)
        tip = "把鼠标停上去核对提示。"
        self.step().execute({"id": 1, "text": tip})
        self.assertEqual(self.calls[-1][1]["text"], tip)

    def test_no_secrets_in_patch(self):
        cfg = quick.tool_config("local", bytes(32))
        self.assertEqual(len(cfg), 2)
        self.assertEqual(cfg[0]["config"]["args"][-1], "--tool")
        self.assertFalse(cfg[0]["config"]["reconnect"]["enabled"])
        self.assertNotIn("private", json.dumps(cfg))
        self.assertNotIn("agent-default-model", json.dumps(cfg))

    def test_declined_tool_releases_listener(self):
        address = r"\\.\pipe\GuideMouse-" + secrets.token_hex(16)
        pipe = Listener(address, family="AF_PIPE", authkey=secrets.token_bytes(32))
        thread = threading.Thread(target=quick.host_connection, args=(pipe, self.step()), daemon=True)
        thread.start()
        time.sleep(0.03)
        quick.close_listener(pipe, thread)
        self.assertFalse(thread.is_alive())
        self.assertFalse(self.calls)

    def test_stdio_mcp_only_show_step(self):
        asyncio.run(self.stdio())

    async def stdio(self):
        address = r"\\.\pipe\GuideMouse-" + secrets.token_hex(16)
        secret = secrets.token_bytes(32)
        listener = Listener(address, family="AF_PIPE", authkey=secret)
        thread = threading.Thread(target=quick.host_connection, args=(listener, self.step()), daemon=True)
        thread.start()
        cfg = quick.tool_config(address, secret)[0]["config"]
        par = StdioServerParameters(command=sys.executable, args=cfg["args"], env=cfg["env"])
        try:
            with open(os.devnull, "w") as sink:
                async with stdio_client(par, errlog=sink) as (r, w), ClientSession(r, w) as session:
                    await session.initialize()
                    self.assertEqual([t.name for t in (await session.list_tools()).tools], ["show_step"])
                    self.assertTrue((await session.call_tool("show_step", {**self.tip, "id": 0})).isError)
                    shown = await session.call_tool("show_step", self.tip)
                    self.assertFalse(shown.isError)
                    self.assertIn("shown", shown.content[0].text)
                    again = await session.call_tool("show_step", self.tip)
                    self.assertIn("expired", again.content[0].text)
        finally:
            quick.close_listener(listener, thread)
        self.assertEqual([c[0] for c in self.calls], ["status", "ui_show"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
