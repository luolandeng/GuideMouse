"""Reproducible fault injection on a private offline host only."""

import io
import sys
import threading
import time
import unittest
from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from guidemouse.bridge import HostLost, Renderer, StepInterrupted, Stopped


class Faults(unittest.TestCase):
    def setUp(self):
        self.r = Renderer(ROOT / "runtime/Preview.Host.exe", offline=True)
        self.addCleanup(self.r.close)

    def test_guard_keeps_dock_without_replay(self):
        r = self.r
        start = r.request("start")
        pid = r.process_id
        r.request("move", x=280, y=200, text="已核实的动作", seconds=0.02, step=3, total=7)
        with self.assertRaises(StepInterrupted):
            r.request("wait", cue="qa_block", seconds=1)
        st = r.request("status")
        self.assertTrue(st["active"] and st["paused"] and st["has_review"])
        self.assertEqual(st["step"], 3)
        self.assertEqual(st["interruption"], "snap")
        event = st["connection"]["last_incident"]
        self.assertEqual((event["kind"], event["step"]), ("action_blocked", 3))
        self.assertNotIn("已核实", str(event))
        with self.assertRaises(StepInterrupted):
            r.request("move", x=270, y=220, text="不能排队")
        self.assertFalse(r.request("status")["busy"])
        ready = r.request("resume")
        self.assertEqual((ready["active"], ready["paused"], ready["completed"]), (True, False, 0))
        time.sleep(0.12)
        self.assertEqual(r.request("status")["step"], 3)
        self.assertEqual(r.process_id, pid)
        self.assertEqual(r.request("status")["session"], start["session"])
        self.assertEqual(
            r.request("move", x=275, y=210, text="下一步", seconds=0.02, step=4, total=7)["completed"], 1
        )
        r.request("stop")
        self.assertFalse(r.request("status")["active"])

    def test_native_check_is_scoped(self):
        r = self.r
        first = r.request("start")
        r.request("stop")
        second = r.request("start")
        with self.assertRaises(Stopped):
            r.request("interrupt", owner=first["session"])
        self.assertFalse(r.request("status")["paused"])
        r.request("interrupt", owner=second["session"])
        self.assertEqual(r.request("status")["interruption"], "cad_check")
        r.request("stop")
        self.assertFalse(r.request("status")["active"])

    def test_host_exit_during_action(self):
        r = self.r
        r.request("start")
        p = r._p
        self.assertEqual(p.args, [str(ROOT / "runtime/Preview.Host.exe"), "--offline"])
        with ThreadPoolExecutor(1) as pool:
            job = pool.submit(r.request, "wait", seconds=15)
            end = time.monotonic() + 3
            while r.request("status")["phase"] != "waiting":
                self.assertLess(time.monotonic(), end)
                time.sleep(0.02)
            p.terminate()
            p.wait(timeout=3)
            with self.assertRaises(HostLost):
                job.result(timeout=3)
        state = r.request("status")
        self.assertFalse(state["active"] or state["busy"])
        self.assertEqual(state["connection"]["generation"], 2)
        event = state["connection"]["last_incident"]
        self.assertEqual((event["kind"], event["host_pid"]), ("host_lost", p.pid))
        self.assertEqual(state["completed"], 0)
        self.assertTrue(r.request("start")["active"])
        r.request("stop")

    def test_stale_lease_cannot_cross_processes(self):
        r = self.r
        r.request("start")
        hello = threading.Event()
        go = threading.Event()

        def native(request):
            hello.set()
            self.assertTrue(go.wait(4))
            request("status")

        with ThreadPoolExecutor(1) as pool:
            lease = pool.submit(r.exclusive, native)
            self.assertTrue(hello.wait(3))
            p = r._p
            self.assertEqual(p.args, [str(ROOT / "runtime/Preview.Host.exe"), "--offline"])
            p.terminate()
            p.wait(timeout=3)
            self.assertFalse(r.request("status")["active"])
            go.set()
            with self.assertRaises(HostLost):
                lease.result(timeout=3)
        self.assertEqual(r.request("status")["connection"]["generation"], 2)

    def test_invalid_response_releases_all_callers(self):
        r = self.r
        r._p = SimpleNamespace(pid=99, stdout=io.BytesIO(b'{"id":1,"active":true}\n'), stdin=io.BytesIO())
        a, b = Future(), Future()
        r._waiters = {1: a, 2: b}
        r._read(r._p)
        for f in (a, b):
            with self.assertRaises(HostLost):
                f.result(timeout=0.1)
        self.assertEqual(r._last_incident["code"], "protocol")
        self.assertFalse(r._waiters)

    def test_old_timeout_does_not_disconnect_successor(self):
        r = self.r
        r.request("start")
        pid = r.process_id
        with patch.object(r, "_submit", return_value=(object(), Future())):
            with self.assertRaises(HostLost):
                r._exchange("status", {}, timeout=0.01)
        self.assertEqual(pid, r.process_id)
        self.assertTrue(r.request("status")["active"])
        self.assertIsNone(r.request("status")["connection"]["last_incident"])
        r.request("stop")


if __name__ == "__main__":
    unittest.main(verbosity=2)
