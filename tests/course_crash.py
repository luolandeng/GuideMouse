"""Crash a private course worker before acknowledgement. No renderer or desktop input."""

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from guidemouse import course

VIEW = {"app": "Editor.exe", "title": "Lesson", "hwnd": 19}


def call(request, action, **options):
    params = dict(course_id=None, ticket=None, steps=None, watch=None, limit=1)
    return course.run(request, dict(params, action=action, **options))


def execute(directory, stage):
    course.ROOT = directory / "store"
    course.foreground = lambda: dict(VIEW)

    def request(op, **args):
        if op == "status":
            return dict(active=True, pointer="shared", session=1, connection={"generation": 1})
        assert op == "click"
        with (directory / "effects").open("a", encoding="ascii") as f:
            f.write(str(args["step"]) + "\n")
            f.flush()
            os.fsync(f.fileno())
        if stage == "first" and args["step"] == 2:
            # The mock app has accepted the action, but the caller never gets a response.
            os._exit(77)
        return {}

    if stage == "first":
        plan = [dict(op="click", text=f"Step {n}", x=10, y=n) for n in (1, 2, 3)]
        r = call(request, "new", name="Crash test", steps=plan)
        call(request, "resume", course_id=r["course_id"], ticket=r["ticket"], limit=3)
        raise AssertionError("fault did not fire")

    # New process. The old in-memory ticket, caller and agent history no longer exist.
    r = call(request, "check", name="Crash test")
    assert r["done"] == 1 and r["uncertain"] and r["allowed"] == "resolve"
    cid = r["course_id"]
    with unittest.TestCase().assertRaisesRegex(ValueError, "allowed=resolve"):
        call(request, "resume", course_id=cid, ticket=r["ticket"])
    assert (directory / "effects").read_text(encoding="ascii").splitlines() == ["1", "2"]
    r = call(request, "check", course_id=cid)
    call(request, "resolve", course_id=cid, ticket=r["ticket"], verdict="applied")
    r = call(request, "check", course_id=cid)
    out = call(request, "resume", course_id=cid, ticket=r["ticket"])
    assert out["state"] == "complete" and out["done"] == 3


class CrashTest(unittest.TestCase):
    def test_actual_process_exit_after_effect(self):
        with tempfile.TemporaryDirectory() as tmp:
            for stage, expected in (("first", 77), ("second", 0)):
                child = subprocess.run(
                    [sys.executable, "-X", "utf8", __file__, tmp, stage], check=False, timeout=20
                )
                self.assertEqual(child.returncode, expected)
            self.assertEqual((Path(tmp) / "effects").read_text().splitlines(), ["1", "2", "3"])


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[2] in ("first", "second"):
        execute(Path(sys.argv[1]), sys.argv[2])
    else:
        unittest.main(verbosity=2)
