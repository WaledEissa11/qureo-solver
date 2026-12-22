import unittest
from pathlib import Path
from unittest.mock import patch

import app
import ai_providers
import task_manager as tm
import setup_keys
from ai_providers import QuotaExhausted
from research_engine import ResearchEngine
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

    def test_rejects_non_string_subject(self):
        self.assertIsNotNone(app.validate_research_payload({
            "title": "عنوان", "team": "A, B", "subject": ["لغة عربية"]
        }))

    def test_rejects_oversized_practical_data(self):
        self.assertIsNotNone(app.validate_research_payload({
            "title": "عنوان", "team": "A, B", "practical_data": "x" * 2001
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

class TestFrontendEscaping(unittest.TestCase):
    def test_display_name_is_escaped_before_html_insertion(self):
        source = (Path(__file__).resolve().parents[1] / "static" / "js" / "app.js").read_text(encoding="utf-8")
        self.assertIn("esc(BYNAME)", source)


class TestBrowserSecurityHeaders(unittest.TestCase):
    def test_security_headers_are_present(self):
        client = app.app.test_client()
        with patch.object(app, "BASIC_AUTH", ""):
            response = client.get("/health", headers={"Host": f"localhost:{PORT}"})
        self.assertEqual(response.headers.get("X-Content-Type-Options"), "nosniff")
        self.assertEqual(response.headers.get("X-Frame-Options"), "SAMEORIGIN")
        self.assertEqual(response.headers.get("Referrer-Policy"), "strict-origin-when-cross-origin")
        self.assertEqual(response.headers.get("Permissions-Policy"), "camera=(), microphone=(), geolocation=()")


class TestSecretRedaction(unittest.TestCase):
    def test_redacts_telegram_bot_token(self):
        token = "123456789:ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghi"
        self.assertNotIn(token, tm.redact("telegram error: " + token))

    def test_ai_log_redaction_covers_bearer_and_json_keys(self):
        bearer = "Bearer sk-proj-ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
        api_key = "AIza" + "A" * 35
        text = 'Authorization: ' + bearer + ' response={"api_key":"private-value"} ' + api_key
        redacted = ai_providers.redact(text)
        self.assertNotIn("sk-proj-ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789", redacted)
        self.assertNotIn("private-value", redacted)
        self.assertNotIn(api_key, redacted)

    def test_ai_log_redaction_covers_telegram_tokens(self):
        token = "123456789:ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghi"
        self.assertNotIn(token, ai_providers.redact("bot error " + token))



class TestLocalKeySetupHardening(unittest.TestCase):
    def test_accepts_provider_token_characters(self):
        self.assertEqual(
            setup_keys.validate_provider_key("sk-or-v1-ABC_123.xyz", "OPENROUTER_API_KEY"),
            "sk-or-v1-ABC_123.xyz",
        )

    def test_rejects_shell_metacharacters_and_newlines(self):
        for value in ("token123;id", "token123$(id)", "token123\\nEVIL=1", "token with spaces"):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    setup_keys.validate_provider_key(value, "GROQ_API_KEY")

    def test_env_file_permissions_are_owner_only(self):
        import os
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / ".env"
            setup_keys.write_keys(path, "gsk_1234567890", "sk-or-v1-1234567890")
            self.assertEqual(os.stat(path).st_mode & 0o777, 0o600)
            saved = path.read_text(encoding="utf-8")
            self.assertIn("GROQ_API_KEY=gsk_1234567890", saved)
            self.assertIn("OPENROUTER_API_KEY=sk-or-v1-1234567890", saved)

    def test_preserves_custom_openrouter_model(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / ".env"
            path.write_text("OPENROUTER_MODEL=custom/model:free\\nOTHER_SETTING=keep\\n", encoding="utf-8")
            setup_keys.write_keys(path, "gsk_1234567890", "sk-or-v1-1234567890")
            saved = path.read_text(encoding="utf-8")
            self.assertIn("OPENROUTER_MODEL=custom/model:free", saved)
            self.assertIn("OTHER_SETTING=keep", saved)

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



class TestQuotaPartialResult(unittest.TestCase):
    def _saved_resume_state(self):
        individual = [
            {"student_name": f"طالب {i}", "question": f"سؤال {i}",
             "paragraphs": ["بحث مكتمل ومحفوظ."]}
            for i in range(1, 6)
        ]
        master = {
            "title": "بحث اختباري",
            "introduction": "مقدمة محفوظة",
            "conclusion": "خلاصة محفوظة",
            "practical_application": "تطبيق محفوظ",
            "references": [
                "مرجع 1 موثق كاملاً", "مرجع 2 موثق كاملاً",
                "مرجع 3 موثق كاملاً", "مرجع 4 موثق كاملاً",
            ],
        }
        return {
            "title": "بحث اختباري", "subject": "التاريخ",
            "language": "العربية", "mode": "express",
            "theme_color": "أخضر", "grade": "الثاني الثانوي",
            "team": [f"طالب {i}" for i in range(1, 6)],
            "questions": [f"سؤال {i}" for i in range(1, 6)],
            "warnings": [], "real_refs": ["مرجع حقيقي محفوظ"],
            "master": master, "individual": individual,
            "expand_done": True,
        }

    def test_quota_from_reference_regeneration_returns_saved_research(self):
        engine = ResearchEngine.__new__(ResearchEngine)
        resume = self._saved_resume_state()
        with patch.object(engine, "_regenerate_references",
                          side_effect=QuotaExhausted("quota exhausted")):
            result = engine.generate_project({}, resume=resume)

        self.assertEqual(result.get("status"), "success")
        self.assertTrue(result.get("delivery_gate", {}).get("ok"))
        self.assertEqual(len(result.get("individual_research", [])), 5)
        self.assertTrue(any("نفاد رصيد" in warning
                            for warning in result.get("warnings", [])))

    def test_quota_without_saved_research_still_raises(self):
        engine = ResearchEngine.__new__(ResearchEngine)
        with patch.object(engine, "_generate_project",
                          side_effect=QuotaExhausted("quota exhausted")):
            with self.assertRaises(QuotaExhausted):
                engine.generate_project({}, resume={})


if __name__ == "__main__":
    unittest.main(verbosity=2)
