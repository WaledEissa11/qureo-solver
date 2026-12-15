import unittest
from unittest.mock import patch

import app as app_module
from config import PORT


class TestQureSolverAPI(unittest.TestCase):

    def setUp(self):
        app_module.app.config["TESTING"] = True
        self.client = app_module.app.test_client()
        self.host = f"localhost:{PORT}"

    def headers(self, extra=None):
        result = {"Host": self.host}
        if extra:
            result.update(extra)
        return result

    def test_health_endpoint(self):
        response = self.client.get(
            "/health",
            headers=self.headers()
        )

        self.assertEqual(response.status_code, 200)

        data = response.get_json()
        self.assertEqual(data["status"], "ok")
        self.assertEqual(data["service"], "BahthLab by:waled")

    def test_create_task_requires_json(self):
        response = self.client.post(
            "/api/tasks",
            headers=self.headers()
        )

        self.assertEqual(response.status_code, 415)
        self.assertIn("error", response.get_json())

    @patch("app.tm.start_ai_task", return_value="task-123")
    def test_create_task_success(self, mock_start):
        response = self.client.post(
            "/api/tasks",
            json={"instructions": "solve it"},
            headers=self.headers()
        )

        self.assertEqual(response.status_code, 201)

        data = response.get_json()
        self.assertTrue(data["success"])
        self.assertEqual(data["task_id"], "task-123")
        mock_start.assert_called_once()

    @patch("app.tm.get_task", return_value=None)
    def test_get_missing_task(self, mock_get):
        response = self.client.get(
            "/api/tasks/missing-id",
            headers=self.headers()
        )

        self.assertEqual(response.status_code, 404)
        self.assertEqual(
            response.get_json()["error"],
            "Task not found"
        )

    @patch("app.tm.get_task_logs", return_value=[
        {"message": "Task started"}
    ])
    @patch("app.tm.get_task", return_value={
        "id": "task-123",
        "status": "running",
        "progress": 20
    })
    def test_get_task_success(self, mock_get, mock_logs):
        response = self.client.get(
            "/api/tasks/task-123",
            headers=self.headers()
        )

        self.assertEqual(response.status_code, 200)

        data = response.get_json()
        self.assertEqual(data["task"]["id"], "task-123")
        self.assertEqual(data["task"]["status"], "running")
        self.assertEqual(len(data["logs"]), 1)

    @patch("app.tm.get_task", return_value=None)
    def test_stop_missing_task(self, mock_get):
        response = self.client.post(
            "/api/tasks/missing-id/stop",
            headers=self.headers()
        )

        self.assertEqual(response.status_code, 404)

    @patch("app.tm.stop_task", return_value=True)
    @patch("app.tm.get_task", return_value={
        "id": "task-123",
        "status": "running"
    })
    def test_stop_task_success(self, mock_get, mock_stop):
        response = self.client.post(
            "/api/tasks/task-123/stop",
            headers=self.headers()
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.get_json()["success"])
        mock_stop.assert_called_once_with("task-123")

    @patch("app.tm.stop_task", return_value=False)
    @patch("app.tm.get_task", return_value={
        "id": "task-123",
        "status": "completed"
    })
    def test_stop_non_running_task(self, mock_get, mock_stop):
        response = self.client.post(
            "/api/tasks/task-123/stop",
            headers=self.headers()
        )

        self.assertEqual(response.status_code, 409)
        self.assertFalse(response.get_json()["success"])

    def test_reject_invalid_host(self):
        response = self.client.get(
            "/health",
            headers={"Host": "example.com"}
        )

        self.assertEqual(response.status_code, 403)
        self.assertEqual(
            response.get_json()["error"],
            "Host not allowed"
        )

    def test_reject_invalid_origin(self):
        response = self.client.get(
            "/health",
            headers=self.headers({
                "Origin": "https://example.com"
            })
        )

        self.assertEqual(response.status_code, 403)
        self.assertEqual(
            response.get_json()["error"],
            "Origin not allowed"
        )

    def test_unknown_route(self):
        response = self.client.get(
            "/unknown-route",
            headers=self.headers()
        )

        self.assertEqual(response.status_code, 404)
        self.assertEqual(
            response.get_json()["error"],
            "Not found"
        )


if __name__ == "__main__":
    unittest.main()
