import json
import tempfile
import time
import unittest
from pathlib import Path

import database
import task_manager as tm


class TestTaskManagerLifecycle(unittest.TestCase):

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.old_db_path = database.DB_PATH

        database.DB_PATH = Path(self.temp_dir.name) / "test.db"
        database.init_db()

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

    def wait_for_status(self, task_id, expected, timeout=12):
        deadline = time.monotonic() + timeout

        while time.monotonic() < deadline:
            task = tm.get_task(task_id)

            if task and task["status"] == expected:
                return task

            time.sleep(0.05)

        self.fail(
            f"Timeout waiting for {expected}. "
            f"Last task state: {tm.get_task(task_id)}"
        )

    def wait_for_checkpoint(self, task_id, minimum=1, timeout=5):
        deadline = time.monotonic() + timeout

        while time.monotonic() < deadline:
            task = tm.get_task(task_id)

            if task and task["checkpoint"] >= minimum:
                return task

            time.sleep(0.05)

        self.fail(
            f"Checkpoint {minimum} was not reached. "
            f"Last task state: {tm.get_task(task_id)}"
        )

    def test_complete_task_lifecycle(self):

        print("\n[1] Starting demo task")

        task_id = tm.start_demo_task()
        self.assertTrue(task_id)

        task = self.wait_for_checkpoint(task_id, 1)

        self.assertEqual(task["status"], "running")
        self.assertGreaterEqual(task["progress"], 10)
        self.assertEqual(task["attempts"], 1)

        print("[PASS] Task created and running")

        print("[2] Checking checkpoint")

        checkpoint = task["checkpoint"]

        data = json.loads(task["checkpoint_data"])

        self.assertGreaterEqual(checkpoint, 1)
        self.assertEqual(data["step"], checkpoint)
        self.assertEqual(data["total_steps"], 10)

        print("[PASS] Checkpoint saved correctly")

        print("[3] Stopping task")

        running_thread = tm.RUNNING_THREADS.get(task_id)

        self.assertTrue(tm.stop_task(task_id))

        running_thread.join(timeout=5)

        task = self.wait_for_status(task_id, "stopped")

        self.assertEqual(task["checkpoint"], checkpoint)
        self.assertEqual(task["attempts"], 1)

        print("[PASS] Task stopped and checkpoint preserved")

        print("[4] Resuming task")

        self.assertTrue(tm.resume_task(task_id))

        task = self.wait_for_status(task_id, "completed")

        self.assertEqual(task["progress"], 100)
        self.assertEqual(task["checkpoint"], 10)
        self.assertEqual(task["attempts"], 2)
        self.assertIsNotNone(task["finished_at"])

        print("[PASS] Task resumed and completed")
        print("[PASS] Attempts correctly recorded")

        print("[5] Simulating server interruption")

        recovery_id = tm.create_task()

        tm.update_task(
            recovery_id,
            status="running",
            progress=30
        )

        tm.save_checkpoint(
            recovery_id,
            checkpoint=3,
            data={"step": 3, "total_steps": 10},
            progress=30
        )

        recovered = tm.recover_interrupted_tasks()

        self.assertIn(recovery_id, recovered)

        task = tm.get_task(recovery_id)

        self.assertEqual(task["status"], "interrupted")
        self.assertEqual(task["checkpoint"], 3)

        print("[PASS] Interrupted task detected")

        print("[6] Resuming recovered task")

        self.assertTrue(tm.resume_task(recovery_id))

        task = self.wait_for_status(
            recovery_id,
            "completed"
        )

        self.assertEqual(task["progress"], 100)
        self.assertEqual(task["checkpoint"], 10)
        self.assertEqual(task["attempts"], 1)

        print("[PASS] Recovery and resume successful")

        print("[7] Checking task logs")

        logs = tm.get_task_logs(task_id)
        recovery_logs = tm.get_task_logs(recovery_id)

        self.assertGreater(len(logs), 0)
        self.assertGreater(len(recovery_logs), 0)

        self.assertTrue(
            any("إيقاف" in log["message"] for log in logs)
        )

        self.assertTrue(
            any("انقطاع" in log["message"] for log in recovery_logs)
        )

        print("[PASS] Logs recorded correctly")

        print("\nALL TASK MANAGER TESTS PASSED")


if __name__ == "__main__":
    unittest.main(verbosity=2)
