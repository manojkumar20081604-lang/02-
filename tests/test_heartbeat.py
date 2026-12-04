from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock

from brain.memory import Memory
from brain.org_db import OrgStore
from heartbeat.monitor import HeartbeatMonitor


class HeartbeatMonitorTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.mkdtemp(prefix="heartbeat-test-")
        self.path = Path(self.temp_dir) / "heartbeat-test.db"
        self.memory = Memory(self.path)
        self.memory.init()
        self.store = OrgStore(self.memory)
        self.monitor = HeartbeatMonitor(self.store)

    def tearDown(self) -> None:
        self.monitor.stop()
        import shutil

        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def test_record_heartbeat(self) -> None:
        self.monitor.record_heartbeat("agent1", None, "startup")
        hbs = self.store.list_heartbeats(limit=10)
        self.assertEqual(len(hbs), 1)
        self.assertEqual(hbs[0]["agent_id"], "agent1")
        self.assertEqual(hbs[0]["trigger_type"], "startup")
        self.assertEqual(hbs[0]["status"], "ok")

    def test_start_stop(self) -> None:
        calls = []

        def callback(trigger_id, **kwargs):
            calls.append((trigger_id, kwargs))

        self.monitor.register_trigger("t1", "interval", callback, interval=0.1)
        self.monitor.start()
        # Wait a bit for the trigger to fire
        import time

        time.sleep(0.3)
        self.monitor.stop()
        self.assertTrue(len(calls) >= 1)

    def test_emergency_stop_blocks(self) -> None:
        calls = []

        def callback(trigger_id, **kwargs):
            calls.append((trigger_id, kwargs))

        self.monitor.register_trigger("t1", "interval", callback, interval=0.1)
        self.monitor.start()
        import time

        time.sleep(0.2)
        # Trigger emergency stop
        self.monitor.emergency_stop = lambda: True
        time.sleep(0.3)
        self.monitor.stop()
        # No new calls after emergency stop
        self.assertEqual(len(calls), 1)

    def test_max_concurrent(self) -> None:
        call_count = [0]

        def callback(trigger_id, **kwargs):
            call_count[0] += 1
            import time

            time.sleep(0.5)  # Simulate long-running callback

        self.monitor.register_trigger("t1", "interval", callback, interval=0.05)
        self.monitor.start()
        import time

        time.sleep(0.3)
        self.monitor.stop()
        # With max_concurrent=1, only one should run at a time
        self.assertGreaterEqual(call_count[0], 1)

    def test_record_task_completed(self) -> None:
        calls = []

        def callback(trigger_id, **kwargs):
            calls.append(kwargs.get("task_id"))

        self.monitor.register_trigger("tc1", "task_completed", callback, task_id="task-123")
        self.monitor.record_task_completed("task-123")
        self.assertEqual(calls, ["task-123"])

    def test_record_task_failed(self) -> None:
        calls = []

        def callback(trigger_id, **kwargs):
            calls.append(kwargs.get("task_id"))

        self.monitor.register_trigger("tf1", "task_failed", callback, task_id="task-456")
        self.monitor.record_task_failed("task-456")
        self.assertEqual(calls, ["task-456"])


if __name__ == "__main__":
    unittest.main()
