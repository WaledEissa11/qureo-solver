import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import database
import task_manager as tm


def fake_worker(task_id, stop_event):
    """Stand-in for _ai_worker: 10 checkpoints, honours the stop event."""
    try:
        for step in range(1, 11):
            if stop_event.is_set():
                tm.update_task(task_id, status="stopped")
                return
            time.sleep(0.02)
            tm.save_checkpoint(
                task_id,
                checkpoint=step,
                data={"step": step, "total_steps": 10},
                progress=min(99, step * 10),
            )
        tm.update_task(task_id, status="completed", progress=100)
    finally:
        with tm.TASK_LOCK:
            tm.STOP_EVENTS.pop(task_id, None)
            tm.RUNNING_THREADS.pop(task_id, None)


class TestTaskManagerLifecycle(unittest.TestCase):

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.old_db_path = database.DB_PATH
        database.DB_PATH = Path(self.temp_dir.name) / "test.db"
        database.init_db()

        patcher = mock.patch.object(tm, "_ai_worker", fake_worker)
        patcher.start()
        self.addCleanup(patcher.stop)

        self.addCleanup(self.cleanup_threads)
        self.addCleanup(setattr, database, "DB_PATH", self.old_db_path)
        self.addCleanup(self.temp_dir.cleanup)

    def cleanup_threads(self):
        for event in list(tm.STOP_EVENTS.values()):
            event.set()
        for thread in list(tm.RUNNING_THREADS.values()):
            thread.join(timeout=3)
        tm.STOP_EVENTS.clear()
        tm.RUNNING_THREADS.clear()

    def wait_for(self, task_id, predicate, what, timeout=12):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            task = tm.get_task(task_id)
            if task and predicate(task):
                return task
            time.sleep(0.02)
        self.fail(f"Timeout waiting for {what}. Last state: {tm.get_task(task_id)}")

    def test_complete_task_lifecycle(self):
        task_id = tm.start_ai_task({"instructions": "demo", "task_type": "code"})
        self.assertTrue(task_id)

        task = self.wait_for(task_id, lambda t: t["checkpoint"] >= 1, "first checkpoint")
        self.assertEqual(task["status"], "running")
        self.assertGreaterEqual(task["progress"], 10)
        self.assertEqual(task["attempts"], 1)

        checkpoint = task["checkpoint"]
        data = json.loads(task["checkpoint_data"])
        self.assertEqual(data["step"], checkpoint)
        self.assertEqual(data["total_steps"], 10)

        thread = tm.RUNNING_THREADS.get(task_id)
        self.assertTrue(tm.stop_task(task_id))
        thread.join(timeout=5)

        task = self.wait_for(task_id, lambda t: t["status"] == "stopped", "stopped")
        self.assertGreaterEqual(task["checkpoint"], checkpoint)
        self.assertEqual(task["attempts"], 1)

        self.assertTrue(tm.resume_task(task_id))
        task = self.wait_for(task_id, lambda t: t["status"] == "completed", "completed")
        self.assertEqual(task["progress"], 100)
        self.assertEqual(task["checkpoint"], 10)
        self.assertEqual(task["attempts"], 2)
        self.assertIsNotNone(task["finished_at"])

        recovery_id = tm.create_task()
        tm.update_task(recovery_id, status="running", progress=30)
        tm.save_checkpoint(recovery_id, checkpoint=3,
                           data={"step": 3, "total_steps": 10}, progress=30)

        self.assertIn(recovery_id, tm.recover_interrupted_tasks())
        task = tm.get_task(recovery_id)
        self.assertEqual(task["status"], "interrupted")
        self.assertEqual(task["checkpoint"], 3)

        self.assertTrue(tm.resume_task(recovery_id))
        task = self.wait_for(recovery_id, lambda t: t["status"] == "completed", "recovered")
        self.assertEqual(task["progress"], 100)
        self.assertEqual(task["checkpoint"], 10)

        logs = tm.get_task_logs(task_id)
        self.assertTrue(any("إيقاف" in log["message"] for log in logs))
        self.assertTrue(any("انقطاع" in log["message"] for log in tm.get_task_logs(recovery_id)))

    def test_task_ids_use_full_uuid_entropy(self):
        task_id = tm.create_task()
        self.assertRegex(task_id, r"^[0-9a-f]{32}$")

    def test_progress_bounds_rejected(self):
        task_id = tm.create_task()
        tm.update_task(task_id, status="running")
        with self.assertRaises(ValueError):
            tm.update_task(task_id, progress=150)


if __name__ == "__main__":
    unittest.main(verbosity=2)
