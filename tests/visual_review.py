"""Local UI inspection contracts. No desktop input, network, or test windows."""

import json
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
import ask_here as ask
import server
from guidemouse import bridge

REF = "012345abcdef-1"


class ReviewTests(unittest.TestCase):
    def test_overview_wire_preserves_all_controls_compactly(self):
        controls = [
            dict(
                name="切换辅助侧栏",
                role="button",
                state="on",
                location="top_right",
                auto_goal="off",
                source="uia",
                shortcut="Ctrl+B",
                x=2510,
                y=320,
                enabled=True,
                visual=None,
                bounds=[2500, 300, 2530, 330],
                reference=f"012345abcdef-{n}",
            )
            for n in range(1, 25)
        ]
        view = dict(state="overview", controls=controls, partial=True, next_page=2)
        with patch.object(server, "request", return_value={"interface": view}) as rpc:
            wire = server.inspect_ui.__wrapped__(source="overview", page=2)
            self.assertEqual(json.loads(wire), view)
            self.assertLess(len(wire.encode()), 8192)
            self.assertEqual(rpc.call_args.kwargs["offset"], 24)
            self.assertFalse(rpc.call_args.kwargs["capture"])

    def test_no_ocr_on_default_point(self):
        with patch.object(server, "request", return_value={"interface": {}}) as rpc:
            server.inspect_ui.__wrapped__()
            self.assertEqual(rpc.call_args.args, ("ui_probe",))
            self.assertFalse(rpc.call_args.kwargs["capture"])
            self.assertEqual(rpc.call_args.kwargs["cue"], "auto")

    def test_target_and_result_can_differ(self):
        with patch.object(server, "request", return_value={"interface": {"passed": False}}) as rpc:
            data = server.teach_ui.__wrapped__(
                REF, "试一次。", expect="enabled", result_reference="012345abcdef-2"
            )
            self.assertFalse(data["passed"])
            rpc.assert_called_once()
            self.assertEqual(rpc.call_args.args, ("ui_teach",))
            self.assertEqual(rpc.call_args.kwargs["target"], REF)
            self.assertEqual(rpc.call_args.kwargs["check"]["target"], "012345abcdef-2")

    def test_unconfirmed_click_is_never_replayed(self):
        outcome = {"state": "unconfirmed", "passed": False, "input_sent": True}
        with patch.object(server, "request", return_value={"interface": outcome}) as rpc:
            result = server.click_and_verify.__wrapped__(
                REF, "试一次。", expect="appears", label="更多设置", scope="right"
            )
            self.assertEqual(result, outcome)
            rpc.assert_called_once()
            self.assertEqual(rpc.call_args.args, ("ui_act",))
            self.assertEqual(rpc.call_args.kwargs["check"]["shape"], "right")
        self.assertTrue({"teach_ui", "click_and_verify"} <= bridge._ACTIONS)

    def test_explicit_crop_has_to_be_bounded_and_exclusive(self):
        rect = server.Region(x=100, y=100, x2=500, y2=150)
        with patch.object(server, "request", return_value={"interface": {}}) as rpc:
            for kwargs in [
                dict(scope="top", label="更多设置"),
                {},
                dict(label="更多设置", expect="appears", result_reference=REF),
            ]:
                with self.assertRaises(ValueError):
                    server.teach_ui.__wrapped__(REF, "看这里", region=rect, **kwargs)
            rpc.assert_not_called()
            server.teach_ui.__wrapped__(REF, "看这里", region=rect, label="更多设置", expect="appears")
            self.assertEqual(rpc.call_args.kwargs["check"]["x2"], 500)

    def test_f7_cannot_request_an_action_or_choose_its_own_goal(self):
        for source, state, enabled, watches in [
            ("uia", "on", True, True),
            ("uia", "collapsed", True, True),
            ("uia", "", False, True),
            ("uia", "", True, False),
            ("uia", "selected", True, False),
            ("pixels", "unknown", None, False),
            ("ocr", "unknown", None, False),
        ]:
            with self.subTest(source=source, state=state, enabled=enabled):
                control = dict(
                    reference=REF,
                    name="按钮",
                    role="button",
                    visual="magnifier",
                    state=state,
                    source=source,
                    enabled=enabled,
                    pixels="private",
                    x=109,
                    value="private",
                )
                view = {"target": control, "application": "fixture", "controls": []}
                rpc = Mock(
                    side_effect=lambda op, **kw: (
                        dict(active=True, paused=False, ask_id=4)
                        if op == "status"
                        else {"interface": {"shown": True, "state": "shown"}}
                    )
                )
                q = ask.Question(4, view, rpc)
                summary = q.reply({"op": "inspect"})["target"]
                self.assertEqual(summary["visual"], "magnifier")
                self.assertTrue({"x", "value", "reference", "pixels"}.isdisjoint(summary))
                if enabled is None:
                    self.assertNotIn("enabled", summary)
                else:
                    self.assertIs(summary["enabled"], enabled)
                q.reply(
                    {
                        "op": "explain",
                        "text": "先看一下这个按钮。",
                        "target": "other",
                        "check": {"value": "click"},
                    }
                )
                self.assertEqual(rpc.call_args.args, ("ui_show",))
                self.assertEqual(rpc.call_args.kwargs["target"], REF)
                self.assertEqual(
                    rpc.call_args.kwargs.get("check"), {"value": "auto", "seconds": 24} if watches else None
                )


if __name__ == "__main__":
    unittest.main()
