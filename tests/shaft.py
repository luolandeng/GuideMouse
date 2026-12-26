"""No CAD, display or input required."""

import sys
import unittest
from contextlib import nullcontext
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from guidemouse.shaft import PROFILE, REQUIRED, ShaftLesson, buttons, equal, project


class ShaftTests(unittest.TestCase):
    def test_split_buttons(self):
        whole = dict(left=255, right=309, top=86, bottom=119, x=282, y=102)
        arrow = dict(left=289, right=309, top=86, bottom=119, x=299, y=102)
        toolbar = {name: [arrow, whole] for name in REQUIRED}
        self.assertLess(buttons(toolbar)["矩形"][0], 289)
        toolbar["直线"] = [whole, dict(arrow, x=88)]
        with self.assertRaises(RuntimeError):
            buttons(toolbar)
        with self.assertRaises(RuntimeError):
            buttons({})

    def test_metric(self):
        self.assertEqual(PROFILE[0], PROFILE[-1])
        self.assertEqual({abs(y - 155) * 2 for x, y in PROFILE}, {0, 30, 40, 80})
        self.assertEqual(max(x for x, y in PROFILE) - min(x for x, y in PROFILE), 160)
        self.assertEqual(project((960, 520, 3.5), (210, 150), (230, 170)), (1030, 450))
        equal([325, 155, 0], [325, 155], "center")
        with self.assertRaises(RuntimeError):
            equal([325, 154.95, 0], [325, 155], "center")

    def test_font_substitution_is_rejected(self):
        style = Mock(FontFile="gbenor.shx", BigFontFile="gbcbig.shx", Width=1, Height=0, ObliqueAngle=0)
        ShaftLesson.verify_style(style)
        style.FontFile = "simhei.ttf"
        with self.assertRaises(RuntimeError):
            ShaftLesson.verify_style(style)
        style.FontFile = "gbenor.shx"
        style.Width = 0.7
        with self.assertRaises(RuntimeError):
            ShaftLesson.verify_style(style)

    def test_dimension_plan_and_total_alignment(self):
        lesson = ShaftLesson.__new__(ShaftLesson)
        lesson.layer = lesson.setting = lesson.note = Mock()
        lesson.dimension = Mock()
        lesson.dimensions()
        dims = [call.args for call in lesson.dimension.call_args_list]
        self.assertEqual([d[3] for d in dims], [60, 20, 160, 30, 40, 80])
        for a, b, place, length, *is_diameter in dims:
            self.assertTrue(a[0] == b[0] or a[1] == b[1])
            self.assertEqual(abs(b[0] - a[0]) + abs(b[1] - a[1]), length)
            if is_diameter:
                self.assertTrue(place[0] < 65 or place[0] > 235)
        self.assertEqual(dims[2][0][1], dims[2][1][1])

    def test_capture_state_uses_prompt_during_live_command(self):
        lesson = ShaftLesson.__new__(ShaftLesson)
        lesson.guard = Mock()
        lesson.bounds = (0, 273, 2560, 1478)
        lesson.request = Mock(return_value={"matches": [{"x": 400}]})
        lesson.doc = Mock()
        lesson.wait_command("LINE")
        lesson.pin()
        lesson.doc.GetVariable.assert_not_called()
        self.assertEqual(lesson.command, "LINE")
        lesson.doc.GetVariable.return_value = ""
        lesson.wait_command("")
        self.assertEqual(lesson.command, "")

    def test_paused_drawing_keeps_prompt_window(self):
        lesson = ShaftLesson.__new__(ShaftLesson)
        lesson.bounds = (0, 273, 2560, 1478)
        now = [0.0]

        def paused_guard():
            now[0] += 5

        lesson.guard = paused_guard
        lesson.request = Mock(side_effect=[{"matches": []}, {"matches": [{"x": 340}]}])
        with patch("guidemouse.shaft.time.monotonic", side_effect=lambda: now[0]):
            lesson.wait_command("LINE")
        self.assertEqual(lesson.command, "LINE")

    def test_full_lesson_plan_offline(self):
        """The action plan is real, all hardware and entity readbacks are stand-ins."""
        lesson = ShaftLesson.__new__(ShaftLesson)
        lesson.setup = Mock(return_value=nullcontext())
        for method in (
            "guard",
            "layer",
            "pin",
            "snap",
            "setting",
            "wait_command",
            "key",
            "hold",
            "focused",
            "count",
            "verify_lines",
            "verify_style",
            "verify_letters",
            "lettering",
        ):
            setattr(lesson, method, Mock())
        lesson.tools = {k: (35 + 80 * j, 113) for j, k in enumerate(REQUIRED)}
        lesson.view = (1280, 875, 1205 / 360)
        lesson.center = (210, 148.5)
        lesson.bounds = (0, 273, 2560, 1478)
        lesson.canvas = 11
        lesson.owner = 12
        lesson.restore_warning = ""
        lesson.drawing = "mock"
        lesson.doc = Mock()
        lesson.doc.ModelSpace.Count = 33
        lesson.idx = lesson.snaps = lesson.clicks = 0
        lesson.fields = []
        lesson.measures = []
        lesson.doc.ModelSpace.Item.side_effect = [
            Mock(ObjectName="AcDbRotatedDimension", Measurement=v) for v in (60, 20, 160, 30, 40, 80)
        ]
        paper = Mock(Closed=True)
        paper.GetBoundingBox.side_effect = [((0, 0), (420, 297)), ((25, 5), (415, 292))]
        lesson.entity = Mock(
            side_effect=[
                paper,
                paper,
                *(Mock(Center=(325, 155), Radius=r) for r in (40, 20, 15)),
                Mock(TextString="阶梯轴 A3 1:1 mm"),
            ]
        )
        lesson.request = Mock(return_value={"resume_token": 0, "matches": [1]})
        result = lesson.draw_shaft()
        actions = [c.kwargs for c in lesson.request.call_args_list if c.args[0].startswith("cad_")]
        self.assertEqual([a["step"] for a in actions], list(range(1, 87)))
        self.assertTrue(all(a["total"] == len(actions) for a in actions))
        self.assertEqual(result["markers"], 20)
        self.assertEqual(len(result["dynamic_values"]), 16)
        self.assertEqual(result["dimensions"], [60, 20, 160, 30, 40, 80])
        self.assertEqual(len([a for a in actions if a["cue"] == "tool"]), 19)
        self.assertIn("protect", actions[-1])

    def test_previews_group_digits(self):
        lesson = ShaftLesson.__new__(ShaftLesson)
        lesson.fields = []
        lesson.canvas = 12
        lesson.action = Mock()
        lesson.wait_command = Mock()
        lesson.focused = Mock(return_value=34)
        lesson.key = Mock()
        lesson.hold = Mock()
        lesson.length((5, 10), 80, "向右 80", "正交")
        lesson.action.assert_called_once()
        self.assertEqual(lesson.action.call_args.kwargs["keys"], "80   ↵")
        self.assertEqual(
            [x.args for x in lesson.key.call_args_list], [(56, 12, None), (48, 34, "8"), (13, 34, "80")]
        )


if __name__ == "__main__":
    unittest.main()
