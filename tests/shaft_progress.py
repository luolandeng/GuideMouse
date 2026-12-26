"""No desktop. A checkpoint must match both the saved prefix and the planned geometry."""

import sys
import tempfile
import unittest
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from guidemouse import shaft_progress as cp
from guidemouse.shaft import PLAN, PROFILE, REQUIRED, ShaftLesson


class Model:
    def __init__(self, n):
        self.entities = []
        for i, (kind, layer, spec) in enumerate(PLAN[:n]):
            obj = SimpleNamespace(Handle=str(40 + i), ObjectName="AcDb" + kind, Layer=layer)
            if kind == "Polyline":
                (x, y), (u, v) = spec
                obj.Coordinates = [x, y, u, y, u, v, x, v]
                obj.Closed = True
                obj.GetBulge = lambda _: 0.0
                obj.Elevation = 0
            elif kind == "Line":
                obj.StartPoint = (*spec[0], 0)
                obj.EndPoint = (*spec[1], 0)
            elif kind == "Circle":
                obj.Center = (325, 155, 0)
                obj.Radius = spec
                obj.Normal = (0, 0, 1)
            elif kind == "Dimension":
                obj.ObjectName = "AcDbRotatedDimension"
                obj.TextStyle = "GM-Title"
                obj.TextHeight = 3.5
                obj.Measurement = spec
                obj.TextOverride = ""
                obj.TextPrefix = "%%c" if i >= 29 else ""
                obj.TextPosition = (100, 211, 0)
            else:
                obj.TextString = "阶梯轴  A3 1:1 mm"
                obj.StyleName = "GM-Title"
                obj.Height = 5.0
                obj.InsertionPoint = (303, 23, 0)
            self.entities.append(obj)

    @property
    def Count(self):
        return len(self.entities)

    def Item(self, i):
        return self.entities[i]


class ProgressTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.scene = dict(pid=2, canvas=357, started="a", owner=37, drawing="Drawing2.dwg", schema=1)
        self.j = cp.Journal(self.scene, PLAN, self.folder)
        self.j.begin(16383)
        self.j.arm(0, 8, 0)
        self.j.commit(Model(8))
        self.j.arm(8, 21, 1)

    def load(self):
        other = cp.Journal(self.scene, PLAN, self.folder)
        other.load()
        return other

    def test_every_resume_boundary_runs_only_missing_entities(self):
        # Exercise the actual scheduler. Simulate only screen I/O and the expected
        # CAD object readbacks, with the document growing one command at a time.
        for n in range(33):
            with self.subTest(completed=n):
                model = Model(33)
                lesson = ShaftLesson.__new__(ShaftLesson)
                lesson.start_count = n
                lesson.idx = cp.STEPS[n]
                lesson.resuming = True
                lesson.snaps = lesson.clicks = 0
                lesson.tools = {k: (35 + 80 * j, 113) for j, k in enumerate(REQUIRED)}
                lesson.view = (1280, 875, 1205 / 360)
                lesson.center = (210, 148.5)
                lesson.bounds = (0, 273, 2560, 1478)
                lesson.canvas = 11
                lesson.owner = 12
                lesson.session = 1
                lesson.drawing = "mock"
                lesson.restore_warning = ""
                lesson.fields = []
                lesson.measures = list(cp.LENGTHS[: max(0, n - 26)])
                lesson.setup = Mock(return_value=nullcontext())
                for fn in (
                    "layer",
                    "guard",
                    "pin",
                    "snap",
                    "setting",
                    "wait_command",
                    "key",
                    "focused",
                    "hold",
                    "verify_style",
                    "verify_letters",
                    "lettering",
                ):
                    setattr(lesson, fn, Mock())
                lesson.doc = Mock()
                lesson.doc.ModelSpace.Count = n
                lesson.doc.ModelSpace.Item = model.Item
                lesson.request = Mock(return_value={"resume_token": 0, "matches": [1]})
                lesson.entity = lambda i, kind, model=model: model.Item(i)
                for i in (0, 1):
                    model.Item(i).GetBoundingBox = Mock(return_value=PLAN[i][2])
                commands = []

                def arm(end, lesson=lesson, commands=commands):
                    self.assertGreater(end, lesson.doc.ModelSpace.Count)
                    commands.append(end)

                def count(expected, lesson=lesson, commands=commands):
                    self.assertEqual(commands[-1], expected)
                    lesson.doc.ModelSpace.Count = expected

                lesson.arm = arm
                lesson.count = count
                report = lesson.draw_shaft()
                self.assertEqual(report["steps"], 86)
                self.assertEqual(report["dimensions"], list(cp.LENGTHS))
                self.assertEqual(report["entities"], 33)
                self.assertEqual(
                    commands, [v for v in (1, 2, 4, 6, 7, 8, 21, 22, 23, *range(24, 34)) if v > n]
                )
                self.assertEqual(len(lesson.fields), max(0, 21 - max(8, n)) + max(0, 26 - max(23, n)))

    def test_tab_rounding_is_not_a_camera_change(self):
        from guidemouse.shaft import validate_view

        validate_view((210, 148.5), 360.04177580167925, 3.35, 0)
        for center, height, twist in [
            ((205, 148.5), 360, 0),
            ((210, 148.5), 363, 0),
            ((210, 148.5), 360, 0.002),
        ]:
            with self.assertRaises(RuntimeError):
                validate_view(center, height, 3.35, twist)

    def test_crash_in_line_recovers_live_prefix(self):
        fresh = self.load()
        rows = fresh.inspect(Model(14))
        info = cp.review(fresh, rows)
        self.assertEqual(info["verified_step"], 30)
        self.assertEqual(info["next_section"], "阶梯轮廓")
        cp.consume(info["checkpoint_id"], fresh, rows)
        self.assertEqual(len(self.load().rows), 14)
        with self.assertRaises(RuntimeError):
            cp.consume(info["checkpoint_id"], fresh, rows)

    def test_replaced_handle_and_foreign_document(self):
        m = Model(14)
        m.Item(2).Handle = "new"
        with self.assertRaises(RuntimeError):
            self.load().inspect(m)
        for k in ("drawing", "owner", "started"):
            copy = dict(self.scene)
            copy[k] = "changed"
            with self.assertRaises(RuntimeError):
                cp.Journal(copy, PLAN, self.folder).load()

    def test_new_geometry_cannot_exceed_current_command(self):
        for n in (7, 22, 33):
            with self.assertRaises(RuntimeError):
                self.load().inspect(Model(n))
        for n in range(8, 22):
            self.assertEqual(len(self.load().inspect(Model(n))), n)
        m = Model(14)
        m.Item(13).StartPoint = (0, 0, 0)
        with self.assertRaises(RuntimeError):
            self.load().inspect(m)

    def test_serial_change_invalidates_receipt(self):
        fresh = self.load()
        token = cp.review(fresh, fresh.inspect(Model(14)))["checkpoint_id"]
        with self.assertRaises(RuntimeError):
            cp.consume(token, fresh, fresh.inspect(Model(15)))
        with self.assertRaises(RuntimeError):
            cp.consume("made-up", fresh, fresh.inspect(Model(14)))

    def test_expired_check(self):
        fresh = self.load()
        rows = fresh.inspect(Model(14))
        with patch.object(cp.time, "monotonic", side_effect=[10, 311]):
            token = cp.review(fresh, rows)["checkpoint_id"]
            with self.assertRaises(RuntimeError):
                cp.consume(token, fresh, rows)

    def test_identical_count_modified_geometry(self):
        self.j.commit(Model(21))
        self.j.arm(21, 33, 1)
        self.j.commit(Model(33))
        for i, attr, value in [
            (0, "Closed", False),
            (3, "Layer", "0"),
            (7, "EndPoint", (0, 0, 0)),
            (15, "EndPoint", (0, 0, 3)),
            (24, "Radius", 17),
            (25, "Center", (326, 155, 0)),
            (28, "Measurement", 161.94),
            (29, "TextHeight", 5),
            (31, "TextPosition", (320, 301, 0)),
            (32, "TextString", "other"),
        ]:
            model = Model(33)
            setattr(model.Item(i), attr, value)
            with self.assertRaises(RuntimeError):
                self.load().inspect(model)
        full = cp.review(self.j, self.j.inspect(Model(33)))
        self.assertTrue(full["complete"])
        self.assertNotIn("checkpoint_id", full)
        self.assertEqual(PLAN[14][2][0], PROFILE[6])


if __name__ == "__main__":
    unittest.main(verbosity=2)
