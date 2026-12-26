"""State machine tests with a temporary DPAPI store and no desktop interaction."""

import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from guidemouse import course as cm

WATCH = dict(x=10, y=10, x2=150, y2=42)
PLAN = [dict(op="click", x=101 + i, y=200, text=f"Step {i + 1}") for i in range(3)]


class Courses(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.view = dict(
            app="Example.exe",
            hwnd=12,
            title="Draft",
            pid=11,
            birth="a",
            rect=[0, 0, 900, 700],
            screen=[900, 700],
            dpi=96,
        )
        self.state = dict(active=True, session=1, pointer="shared", connection=dict(generation=1))
        self.content = "A"
        self.inputs = []
        self.fail = False
        self.guarded = dict(state="matched", completed=1)
        self.enterContext(
            patch.multiple(cm, ROOT=Path(directory.name), TICKETS={}, foreground=lambda: dict(self.view))
        )

    def request(self, op, **kw):
        if op == "screenshot":
            return SimpleNamespace(data=self.content)
        if op == "status":
            return self.state
        if op == "locate_controls":
            box = dict(left=96, top=198, right=103, bottom=202)
            return {"tools": {"Arc": [box, box]}}
        self.inputs.append((op, kw))
        if self.fail:
            raise ConnectionError("lost acknowledgement")
        if op == "guarded":
            return self.guarded, None
        return {}

    def call(self, action, ref=None, **params):
        opts = dict(
            action=action,
            course_id=None,
            ticket=None,
            steps=None,
            watch=None,
            limit=1,
            name=None,
            verdict=None,
        )
        if ref:
            opts.update(course_id=ref["course_id"], ticket=ref.get("ticket"))
        if action == "new":
            opts.update(steps=PLAN, name="sample")
        return cm.run(self.request, {**opts, **params})

    def test_exact_name_reconnect_and_duplicate_new(self):
        a = self.call("new", name="机械课")
        self.call("resume", a)
        old = self.call("check", a)
        duplicate = self.call("new", name="机械课", steps=PLAN[1:])
        self.assertEqual(duplicate["state"], "already_exists")
        self.assertNotIn("ticket", duplicate)
        self.assertEqual(duplicate["courses"][0]["done"], 1)
        with self.assertRaises(ValueError):
            self.call("resume", old)
        cm.TICKETS.clear()
        self.call("new", name="机械课补充")
        catalog = self.call("list", name="机械课")
        self.assertEqual([x["course_id"] for x in catalog["courses"]], [a["course_id"]])
        self.assertNotIn("Step", json.dumps(catalog))
        self.assertEqual(self.call("check", name="机械")["state"], "not_found")
        fresh = self.call("check", name="机械课")
        self.assertEqual((fresh["course_id"], fresh["done"]), (a["course_id"], 1))
        self.assertEqual(fresh["next_step"], 2)
        finished = self.call("resume", fresh, limit=2)
        self.assertEqual(finished["state"], "complete")
        self.assertIsNone(finished["next_step"])
        self.assertEqual(finished["batch"], dict(done_before=1, confirmed_count=2, confirmed_steps=[2, 3]))
        self.assertEqual([kw["x"] for _, kw in self.inputs], [101, 102, 103])
        self.assertEqual(self.call("new", name="机械课")["courses"][0]["state"], "complete")

    def test_same_name_never_guesses_document(self):
        a = self.call("new")
        self.view["title"] = "Second drawing"
        b = self.call("new")
        reply = self.call("check", name="sample")
        self.assertEqual((reply["state"], len(reply["courses"])), ("ambiguous", 2))
        self.assertNotIn("ticket", reply)
        self.assertNotIn("upcoming", self.call("check", a))
        with self.assertRaises(ValueError):
            self.call("check", b, name="different")
        self.assertEqual(self.call("check", b)["allowed"], "resume")
        self.assertFalse(self.inputs)

    def test_delayed_change_stops_next_click_in_batch(self):
        a = self.call("new", watch=WATCH)
        # First ticket check, post-action checkpoint, then late UI change.
        with patch.object(cm, "_observe", side_effect=[cm._load(a["course_id"])["digest"], "ok", "dialog"]):
            reply = self.call("resume", a, limit=3)
        self.assertEqual((reply["state"], reply["done"], reply["uncertain"]), ("changed", 1, False))
        self.assertEqual((reply["batch"]["confirmed_steps"], reply["next_step"]), ([1], 2))
        self.assertEqual(len(self.inputs), 1)
        self.assertEqual(self.call("check", a)["allowed"], "revise")

    def test_toolbar_lookup_timeout_preserves_prior_click_and_requires_fresh_check(self):
        plan = [PLAN[0], dict(PLAN[1], control="Arc"), PLAN[2]]
        a = self.call("new", steps=plan)
        with patch.object(cm, "controls", side_effect=TimeoutError("toolbar lookup")):
            with self.assertRaisesRegex(TimeoutError, "toolbar lookup"):
                self.call("resume", a, limit=3)
        self.assertEqual([kw["step"] for _, kw in self.inputs], [1])
        with self.assertRaisesRegex(ValueError, "ticket"):
            self.call("resume", a, limit=3)
        fresh = self.call("check", name="sample")
        self.assertEqual((fresh["done"], fresh["next_step"], fresh["uncertain"]), (1, 2, False))
        self.assertEqual(fresh["allowed"], "resume")
        resumed = self.call("resume", fresh, limit=2)
        self.assertEqual(resumed["batch"]["confirmed_steps"], [2, 3])
        self.assertEqual([kw["step"] for _, kw in self.inputs], [1, 2, 3])

    def test_lost_reply_keeps_uncertainty_across_new_attempt(self):
        a = self.call("new")
        self.fail = True
        with self.assertRaises(ConnectionError):
            self.call("resume", a)
        self.fail = False
        duplicate = self.call("new")
        self.assertEqual(duplicate["courses"][0]["state"], "uncertain")
        self.assertEqual(self.call("check", name="sample")["allowed"], "resolve")
        self.assertEqual(len(self.inputs), 1)

    def test_reconnect_two_courses(self):
        a = self.call("new")
        self.assertEqual(a["verification"], "window_only")
        a = self.call("resume", a, limit=2)
        self.view.update(title="B", app="Other.exe")
        b = self.call("new")
        cm.TICKETS.clear()
        self.assertEqual(self.call("check", a)["state"], "wrong_document")
        self.assertEqual(self.call("resume", self.call("check", b))["done"], 1)
        self.view.update(title="Draft", app="Example.exe")
        r = self.call("resume", self.call("check", a))
        self.assertEqual(r["state"], "complete")
        self.assertEqual([kw["x"] for op, kw in self.inputs], [101, 102, 101, 103])
        self.assertEqual([c["done"] for c in self.call("list")["courses"]], [3, 1])

    def test_wrong_document_pointer_and_layout(self):
        a = self.call("new")
        self.view["title"] = "Different"
        self.assertNotIn("ticket", self.call("check", a))
        self.view.update(title="Draft", hwnd=34)
        self.state["pointer"] = "virtual"
        self.assertEqual(self.call("check", a)["state"], "wrong_pointer")
        self.state["pointer"] = "shared"
        b = self.call("check", a)
        self.assertEqual(b["allowed"], "revise")
        with self.assertRaises(ValueError):
            self.call("resume", b)
        self.call("revise", self.call("check", a), steps=PLAN[2:])
        self.assertEqual(self.inputs, [])
        self.assertEqual(self.call("resume", self.call("check", a))["total"], 1)
        self.assertEqual(self.inputs[0][1]["expectedWindow"], 34)

    def test_preview_reconnect_is_bounded_and_redacted(self):
        a = self.call(
            "new", steps=PLAN * 5 + [dict(op="fill", x=10, y=40, text="field", value="do not return")]
        )
        self.assertEqual(len(a["upcoming"]), 12)
        self.assertNotIn("upcoming", self.call("list")["courses"][0])
        self.call("resume", a, limit=12)
        cm.TICKETS.clear()
        b = self.call("check", a)
        self.assertEqual(len(b["upcoming"]), 4)
        self.assertEqual(b["upcoming"][0], b["next"])
        self.assertNotIn("do not return", json.dumps(b))

    def test_toolbar_miss_blocks_input_and_remaining_batch(self):
        self.assertEqual(len(cm.controls(self.request, ["Arc"])["Arc"]), 1)
        step = {**PLAN[0], "control": "Arc", "x": 103}
        a = self.call("new", steps=[step, PLAN[1]])
        r = self.call("resume", a, limit=2)
        self.assertEqual((r["state"], r["done"], r["uncertain"]), ("control_missed", 0, False))
        self.assertFalse(self.inputs)
        self.call("revise", self.call("check", a), steps=[{**step, "x": 100}])
        self.assertEqual(self.call("resume", self.call("check", a))["done"], 1)
        self.assertEqual(len(self.inputs), 1)

    def test_relocating_a_live_preview_keeps_the_plan(self):
        a = self.call("new", watch=WATCH)
        self.call("resume", a)
        self.content = "changing"
        b = self.call("check", a)
        self.content = "changed again"
        new = {**WATCH, "x": 20}
        with self.assertRaises(ValueError):
            self.call("revise", b, watch=new)
        b = self.call("check", a)
        self.content = "animation"
        r = self.call("revise", b, watch=new, reviewed=True)
        self.assertEqual((r["done"], r["total"], len(self.inputs)), (1, 3, 1))
        self.assertEqual(self.call("check", r)["allowed"], "resume")
        self.view["dpi"] = 120
        with self.assertRaises(ValueError):
            self.call("revise", self.call("check", r), watch=WATCH, reviewed=True)

    def test_content_drift(self):
        a = self.call("new", watch=WATCH)
        self.content = "B"
        with self.assertRaises(ValueError):
            self.call("resume", a)
        a = self.call("check", a)
        self.assertEqual((a["verification"], a["allowed"]), ("region_changed", "revise"))
        r = self.call("revise", a, steps=PLAN[1:])
        self.assertEqual(self.call("check", r)["verification"], "window_and_region")
        self.assertFalse(self.inputs)

    def test_crash_after_click(self):
        a = self.call("new", watch=WATCH)
        self.fail = True
        with self.assertRaises(ConnectionError):
            self.call("resume", a, limit=3)
        self.fail = False
        cm.TICKETS.clear()
        self.content = "clicked"
        b = self.call("check", a)
        self.assertTrue(b["uncertain"])
        self.assertEqual(b["allowed"], "resolve")
        with self.assertRaises(ValueError):
            self.call("resume", b)
        self.call("resolve", self.call("check", a), verdict="applied")
        self.assertEqual(len(self.inputs), 1)
        self.call("resume", self.call("check", a))
        self.assertEqual([k["x"] for _, k in self.inputs], [101, 102])

    def test_ocr_miss_before_and_after_input(self):
        s = {**PLAN[0], "target": "File", "check": {**WATCH, "label": "Open"}}
        a = self.call("new", steps=[s])
        self.guarded = dict(state="timeout", completed=0)
        self.assertEqual(self.call("resume", a)["state"], "target_missed")
        self.guarded["completed"] = 1
        r = self.call("resume", self.call("check", a))
        self.assertTrue(r["uncertain"])
        self.assertEqual(r["batch"]["confirmed_steps"], [])
        r = self.call("resolve", self.call("check", a), verdict="not_applied")
        self.assertEqual(r["done"], 0)
        self.guarded["state"] = "matched"
        self.assertEqual(self.call("resume", self.call("check", r))["done"], 1)

    def test_one_use_expiry_session_and_version(self):
        a = self.call("new")
        self.call("resume", a)
        with self.assertRaises(ValueError):
            self.call("resume", a)
        b = self.call("check", a)
        with patch.object(cm.time, "monotonic", return_value=float("inf")), self.assertRaises(ValueError):
            self.call("resume", b)
        b = self.call("check", a)
        self.state["session"] += 1
        with self.assertRaises(ValueError):
            self.call("resume", b)
        b = self.call("check", a)
        cm._save(cm._load(a["course_id"]))
        with self.assertRaises(ValueError):
            self.call("resume", b)
        self.assertEqual(len(self.inputs), 1)

    def test_encrypted_fill_and_corruption(self):
        a = self.call("new", steps=[{**PLAN[0], "op": "fill", "value": "example-private-data"}, PLAN[1]])
        p = cm._path(a["course_id"])
        self.assertNotIn(b"example-private-data", p.read_bytes())
        self.assertNotIn("example-private-data", json.dumps(self.call("list")))
        self.assertEqual(self.call("resume", a, limit=2)["done"], 1)
        p.write_bytes(b"truncated")
        self.assertEqual(self.call("list")["unreadable"], 1)
        with self.assertRaises(ValueError):
            self.call("check", a)
        with self.assertRaises(ValueError):
            self.call("forget", course_id="../x")
        self.call("forget", a)
        self.assertFalse(p.exists())

    def test_pause_and_virtual_step_loss(self):
        self.state["pointer"] = "virtual"
        a = self.call("new")
        self.state["paused"] = True
        with self.assertRaises(RuntimeError):
            self.call("resume", a)
        self.state["paused"] = False
        self.fail = True
        with self.assertRaises(ConnectionError):
            self.call("resume", self.call("check", a))
        self.assertFalse(self.call("check", a)["uncertain"])


if __name__ == "__main__":
    unittest.main()
