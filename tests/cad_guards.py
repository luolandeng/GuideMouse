"""Read-only unit tests of CAD state checks. No installed CAD or desktop input needed."""

from __future__ import annotations

import math
import sys
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from guidemouse import native_cad as cad
from guidemouse import solidworks as sw
from guidemouse.sw_setup import require_blank, unique


class AutoCad(unittest.TestCase):
    def setUp(self):
        self.state = dict(
            active=True, session=3, pointer="shared", paused=False, resume_token=0, dock_active=False
        )
        self.at = (1500, 810)
        self.events = []
        self.lesson = L = cad.NativeLesson.__new__(cad.NativeLesson)
        L.user = Mock()
        L.request = self.command
        L.pid = 101
        L.owner = 2
        L.canvas = 4
        L.session = 3
        L.idx = 3
        L.bounds = (0, 252, 2560, 1470)
        L.drawing = "Drawing1.dwg"
        L.position = self.at
        L.resume_token = 0
        L.edit_origin = None
        L.return_until = 0.0
        L.is_dynamic = lambda h: h == 8
        L.focus = Mock(return_value=4)
        L.edit_value = Mock(return_value="4")
        for key in ("gui", "win32process", "win32api"):
            context = patch.object(cad, key)
            setattr(self, key, context.start())
            self.addCleanup(context.stop)
        self.gui.GetCursorPos.side_effect = lambda: self.at
        self.gui.GetWindowRect.return_value = L.bounds
        self.gui.GetWindowText.return_value = "Autodesk AutoCAD 2026 - [Drawing1.dwg]"
        self.gui.IsWindowVisible.return_value = True
        self.gui.GetForegroundWindow.return_value = L.owner
        self.win32process.GetWindowThreadProcessId.return_value = (10, 101)
        self.win32api.GetAsyncKeyState.return_value = 0

    def command(self, op, **kw):
        if op == "takeover":
            self.state["resume_token"] += 1
        if op == "cad_position":
            self.at = (kw["x"], kw["y"])
        if op != "status":
            self.events.append(op)
        return self.state.copy()

    def test_resume_original_location_not_click(self):
        self.at = (120, 92)
        self.lesson.guard()
        self.assertEqual(self.events, ["takeover", "cad_position"])
        self.assertEqual(self.at, (1500, 810))
        self.gui.PostMessage.assert_not_called()

    def test_native_edit_owns_focus_and_restores_pointer(self):
        self.gui.GetForegroundWindow.return_value = 8
        self.lesson.focus.return_value = 7
        self.at = (1290, 1050)
        self.lesson.guard()
        self.assertEqual(self.events, ["takeover"])
        self.assertEqual(self.lesson.edit_origin, (1500, 810))
        self.gui.GetForegroundWindow.return_value = 2
        self.lesson.focus.return_value = 4
        self.at = (1500, 810)
        self.lesson.return_until = time.monotonic() + 0.8
        self.lesson.guard()
        self.assertEqual(self.events, ["takeover"])
        self.assertIsNone(self.lesson.edit_origin)
        self.at = (1200, 720)
        self.lesson.guard()
        self.assertEqual(self.events, ["takeover", "takeover", "cad_position"])

    def test_changed_numeric_prefix_refuses_enter(self):
        self.gui.GetForegroundWindow.return_value = 8
        self.lesson.focus.return_value = 7
        with self.assertRaisesRegex(RuntimeError, "不一致"):
            self.lesson.key(13, 7, "40")
        self.gui.PostMessage.assert_not_called()

    def test_session_mismatch(self):
        self.state["session"] = 4
        with self.assertRaises(RuntimeError):
            self.lesson.guard()

    def test_stop_and_keys(self):
        self.state["active"] = False
        with self.assertRaises(RuntimeError):
            self.lesson.key(67, 4)
        self.gui.PostMessage.assert_not_called()

    def test_other_dialog(self):
        self.gui.GetForegroundWindow.return_value = 12
        with self.assertRaisesRegex(RuntimeError, "对话框"):
            self.lesson.guard()

    def test_other_process(self):
        self.win32process.GetWindowThreadProcessId.return_value = (12, 254)
        with self.assertRaises(RuntimeError):
            self.lesson.guard()

    def test_moved_view(self):
        self.gui.GetWindowRect.return_value = (0, 252, 2100, 1500)
        with self.assertRaises(RuntimeError):
            self.lesson.guard()

    def test_new_drawing(self):
        self.gui.GetWindowText.return_value = "Autodesk AutoCAD 2026 - [Drawing2.dwg]"
        with self.assertRaises(RuntimeError):
            self.lesson.guard()

    def test_invalid_radii(self):
        for pair in [(1, 1), (5, 12), (1, 0), (12500, 1), (True, False), (21, 20.0)]:
            with self.assertRaises(ValueError):
                cad.run(self.command, *pair)


class SolidWorks(unittest.TestCase):
    def arc(self, x=0.0, ratio=1.0, construction=False):
        return SimpleNamespace(
            GetRadius=0.032,
            ConstructionGeometry=construction,
            GetCenterPoint2=SimpleNamespace(X=x, Y=0.0, Z=0.0),
            GetLength=0.032 * math.tau * ratio,
        )

    def test_full_circle(self):
        self.assertEqual(sw.inspect_arc(self.arc())["radius_mm"], 32)

    def test_reject_wrong_shapes(self):
        for arc in [self.arc(x=0.01), self.arc(ratio=0.5), self.arc(construction=True)]:
            with self.assertRaises(RuntimeError):
                sw.inspect_arc(arc)

    def test_ambiguous_button(self):
        for candidates in ([], [1, 2]):
            with self.assertRaises(RuntimeError):
                unique(candidates, "圆")

    def test_modified_part(self):
        with self.assertRaisesRegex(RuntimeError, "未修改"):
            require_blank(SimpleNamespace(GetSaveFlag=True))

    def test_existing_selection(self):
        fake = SimpleNamespace(
            GetSaveFlag=False,
            GetActiveSketch2=None,
            GetBodies2=lambda *args: (),
            SelectionManager=SimpleNamespace(GetSelectedObjectCount2=lambda n: 1),
        )
        with self.assertRaisesRegex(RuntimeError, "取消选择"):
            require_blank(fake)


if __name__ == "__main__":
    unittest.main(verbosity=2)
