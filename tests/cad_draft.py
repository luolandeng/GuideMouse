"""Saved, model-authored CAD lessons. All inputs are offline fakes."""

import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from guidemouse import cad_draft as draft
from guidemouse import course
from guidemouse.draft_plan import Item, bounds, fingerprint, signature, validate, verify_file, verify_prefix


class PlanTest(unittest.TestCase):
    def setUp(self):
        self.rect = Item(op="rect", a=[0, 0], b=[110, 70])
        self.circle = Item(op="circle", a=[17, 35], r=7)
        self.dia = Item(op="diameter", a=[17, 35], r=7, at=[-11, 55])
        self.dim = Item(op="dim", a=[0, 0], b=[110, 0], at=[55, -14])
        self.c = dict(
            course_id="a" * 32,
            revision="r1",
            done=0,
            rows=[],
            kind="cad_draft",
            steps=validate([self.rect, self.dim, self.circle, self.dia]),
            format=1,
            uncertain=False,
            view={"app": "acad.exe"},
            name="demo",
            pointer="shared",
        )
        self.obj = SimpleNamespace(
            ObjectName="AcDbCircle",
            Handle="BC",
            Layer="03 轮廓",
            Radius=7,
            Center=(17, 35, 0),
            Normal=(0, 0, 1),
        )

    def test_mm_plan(self):
        self.assertEqual(bounds(self.c["steps"]), ((-11, 110), (-14, 70)))
        self.assertEqual(len(validate([Item(op="line", a=[0, 1], b=[5, 10])])), 1)

    def test_smart_dimension_requires_one_whole_edge(self):
        from guidemouse.draft_plan import one_edge

        rect, dim = validate([self.rect, self.dim])
        self.assertTrue(one_edge(dim, [rect]))
        self.assertTrue(one_edge(dict(dim, a=dim["b"], b=dim["a"]), [rect]))
        self.assertFalse(one_edge(dict(dim, b=[109, 0]), [rect]))
        self.assertFalse(one_edge(dim, []))

    def test_pitch_and_quantity(self):
        second = Item(op="circle", a=[93, 35], r=7)
        pitch = Item(op="dim", a=[17, 35], b=[93, 35], at=[55, 85])
        plan = validate([self.circle, second, pitch, self.dia])
        self.assertTrue(plan[2]["pitch"])
        self.assertEqual(plan[3]["quantity"], 2)
        with self.assertRaises(ValueError):
            validate([self.circle, pitch])

    def test_caption_failure_never_loses_a_saved_receipt(self):
        c = dict(self.c, steps=validate([self.circle]), path="example.dwg")
        model = SimpleNamespace(Count=0, Item=lambda _: self.obj)
        doc = SimpleNamespace(
            ModelSpace=model, Saved=True, FullName=c["path"], GetVariable=lambda _: 0, Save=lambda: None
        )
        agent = draft.Drawing.__new__(draft.Drawing)
        agent.doc = doc
        agent.fields = []
        agent.center = (10, 10)
        agent.view = (300, 200, 5)
        agent.bounds = (0, 0, 600, 400)
        agent.pin = lambda: None
        agent.choose_tools = lambda _: None
        agent.draw_one = lambda *_: setattr(model, "Count", 1)
        agent.count = lambda n: self.assertEqual(model.Count, n)
        agent.setting = lambda *_: None

        def interrupted(*args):
            raise RuntimeError("occluded")

        agent.note = interrupted
        with (
            patch.object(draft, "verify_file"),
            patch.object(draft, "fingerprint", return_value="ok"),
            patch.object(course, "_save"),
        ):
            receipt = agent.execute(c, 1)
        self.assertIn("occluded", receipt["notice"])
        self.assertEqual(receipt["state"], "complete")
        self.assertTrue(receipt["saved"])
        self.assertEqual(receipt["batch"]["confirmed_steps"], [1])
        with self.assertRaises(ValueError):
            agent.execute(c, 1)

    def test_invalid_plans(self):
        for data in [
            dict(op="circle", a=(1, 2), r=True),
            dict(op="circle", a=[1, 2], r=0),
            dict(op="line", a=[1, 2], b=[1, 2]),
            dict(op="rect", a=[0, 0], b=[0, 1]),
            dict(op="dim", a=[0, 1], b=[4, 6], at=[50, 10]),
            dict(op="circle", a=[1.3, 0], r=5),
            dict(op="circle", a=(0, 0), r=3, extra="x"),
        ]:
            with self.assertRaises(ValueError):
                Item(**data)
        for plan in [[self.rect, self.rect], [self.dia], [self.dim], [self.circle, self.circle]]:
            with self.assertRaises(ValueError):
                validate(plan)

    def test_path_or_object_change(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "test.dwg"
            path.write_bytes(b"1")
            self.c.update(path=str(path), file_sha256=fingerprint(path))
            verify_file(self.c, path)
            copy = path.parent / "second" / path.name
            copy.parent.mkdir()
            copy.write_bytes(b"1")
            with self.assertRaisesRegex(RuntimeError, "wrong_document"):
                verify_file(self.c, copy)
            path.write_bytes(b"2")
            with self.assertRaisesRegex(RuntimeError, "file_changed"):
                verify_file(self.c, path)

    def test_modified_geometry_and_duplicate(self):
        c = self.c
        c["steps"] = validate([self.circle])
        row = signature(self.obj, c["steps"][0])
        c.update(done=1, rows=[row])
        model = SimpleNamespace(Item=lambda i: self.obj, Count=1)
        verify_prefix(model, c)
        for k, v in [("Radius", 9), ("Center", (18, 35, 0)), ("Handle", "BD"), ("Layer", "0")]:
            with patch.object(self.obj, k, v), self.assertRaises(RuntimeError):
                verify_prefix(model, c)
        with patch.object(model, "Count", 2), self.assertRaises(RuntimeError):
            verify_prefix(model, c)

    def test_dimension_override_rejected(self):
        obj = SimpleNamespace(
            ObjectName="AcDbRotatedDimension",
            Handle="CC",
            Layer="04 尺寸",
            TextStyle="GM-Title",
            Measurement=110,
            TextOverride="",
            TextHeight=3.5,
            TextPosition=(55, -14, 0),
        )
        signature(obj, self.c["steps"][1])
        for k, v in [("TextOverride", "110"), ("Measurement", 111), ("TextStyle", "other")]:
            with patch.object(obj, k, v), self.assertRaises(RuntimeError):
                signature(obj, self.c["steps"][1])

    def test_old_ticket_never_replays(self):
        c = self.c
        ticket = draft.issue(c, 7, {"pid": 10}, "resume")
        with self.assertRaises(ValueError):
            draft.consume(c, 7, {"pid": 11}, "resume", ticket)
        fresh = draft.issue(c, 8, {"pid": 11}, "resume")
        draft.consume(c, 8, {"pid": 11}, "resume", fresh)
        with self.assertRaises(ValueError):
            draft.consume(c, 8, {"pid": 11}, "resume", fresh)
        stale = draft.issue(c, 8, {"pid": 11}, "resume")
        c["revision"] = "r2"
        with self.assertRaises(ValueError):
            draft.consume(c, 8, {"pid": 11}, "resume", stale)

    def test_encrypted_reopen_by_name(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(course, "ROOT", Path(temp)):
            course._save(self.c)
            self.assertEqual(draft.select("demo", None)["course_id"], self.c["course_id"])
            self.assertEqual(course._catalog("demo")["courses"][0]["tool"], "cad_draft")
            with self.assertRaises(ValueError):
                draft.select("not demo", self.c["course_id"])
            course._save(dict(self.c, course_id="b" * 32))
            with self.assertRaises(ValueError):
                draft.select("demo", None)


if __name__ == "__main__":
    unittest.main()
