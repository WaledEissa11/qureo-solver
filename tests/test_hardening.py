import unittest
from unittest.mock import patch

import app
import task_manager as tm
from config import PORT


class TestResearchPayloadHardening(unittest.TestCase):
    def test_rejects_non_string_title(self):
        self.assertIsNotNone(app.validate_research_payload({
            "title": 123, "team": "A, B", "sub_questions": ""
        }))

    def test_rejects_non_string_team(self):
        self.assertIsNotNone(app.validate_research_payload({
            "title": "عنوان", "team": ["A", "B"], "sub_questions": ""
        }))

    def test_rejects_non_string_sub_questions(self):
        self.assertIsNotNone(app.validate_research_payload({
            "title": "عنوان", "team": "A, B", "sub_questions": {"bad": True}
        }))

    def test_research_route_rejects_json_array(self):
        client = app.app.test_client()
        with patch.object(app, "BASIC_AUTH", ""):
            response = client.post(
                "/api/research",
                json=[],
                headers={"Host": f"localhost:{PORT}"},
            )
        self.assertEqual(response.status_code, 400)


    def test_research_variant_capacity_conflict_returns_409(self):
        client = app.app.test_client()
        payload = {
            "title": "اختبار",
            "team": "طالب أول، طالب ثان",
            "sub_questions": "",
            "variants": 2,
        }
        with patch.object(app, "BASIC_AUTH", ""), \
             patch.object(app.tm, "start_research_tasks",
                          side_effect=RuntimeError("capacity reached")):
            response = client.post(
                "/api/research",
                json=payload,
                headers={"Host": f"localhost:{PORT}"},
            )
        self.assertEqual(response.status_code, 409)
        self.assertFalse(response.get_json()["success"])

class TestTunnelHostHardening(unittest.TestCase):
    def test_ngrok_domain_is_allowlisted(self):
        self.assertTrue(app._host_allowed("demo.ngrok-free.dev"))

    def test_ngrok_lookalike_is_rejected(self):
        self.assertFalse(app._host_allowed("demo.ngrok-free.dev.attacker.example"))

    def test_ngrok_without_auth_is_rejected(self):
        client = app.app.test_client()
        with patch.object(app, "BASIC_AUTH", ""), \
             patch.object(app, "ALLOW_TUNNEL_NO_AUTH", False), \
             patch.object(app, "EXTRA_HOSTS", set()):
            response = client.get("/health", headers={"Host": "demo.ngrok-free.dev"})
        self.assertEqual(response.status_code, 403)


class TestTaskCapacityHardening(unittest.TestCase):
    def test_single_task_does_not_create_row_when_at_capacity(self):
        with patch.object(tm, "_running_count", return_value=tm.MAX_CONCURRENT_TASKS), \
             patch.object(tm, "create_task") as create:
            with self.assertRaises(RuntimeError):
                tm.start_ai_task({"instructions": "test"})
            create.assert_not_called()

    def test_batch_preflight_prevents_partial_creation(self):
        with patch.object(tm, "_running_count", return_value=tm.MAX_CONCURRENT_TASKS - 1), \
             patch.object(tm, "create_task") as create:
            with self.assertRaises(RuntimeError):
                tm.start_research_tasks([{"title": "A"}, {"title": "B"}])
            create.assert_not_called()


if __name__ == "__main__":
    unittest.main(verbosity=2)
