"""tests/test_phase8.py — تستات العيوب التلاتة اللي ظهرت في مخرجات حقيقية على جهاز واليد."""
import unittest

import ai_providers
import database
import research_engine
import text_fix
import tests.test_acceptance as acc


class TestListNumbering(unittest.TestCase):
    def test_closing_sentence_after_a_list_stops_being_an_item(self):
        text = ("1. مسطرة\n2. خيط\n3. موبايل\n"
                "1. كل الأدوات دي موجودة في البيت، مش هتشتري حاجة غالية")
        fixed, changes = text_fix.fix_list_numbering(text)
        self.assertEqual(changes, 1)
        self.assertTrue(fixed.endswith("كل الأدوات دي موجودة في البيت، مش هتشتري حاجة غالية"))
        self.assertNotIn("\n1. كل الأدوات", fixed)

    def test_numbering_never_goes_backwards(self):
        fixed, _ = text_fix.fix_list_numbering("3. مسطرة\n4. خيط\n5. كوباية")
        self.assertEqual(fixed.split("\n"), ["1. مسطرة", "2. خيط", "3. كوباية"])

    def test_clean_list_is_left_alone(self):
        text = "1. أ\n2. ب\n3. ج"
        self.assertEqual(text_fix.fix_list_numbering(text), (text, 0))

    def test_arabic_indic_digits_are_understood(self):
        fixed, _ = text_fix.fix_list_numbering("١. مسطرة\n٢. خيط")
        self.assertEqual(fixed.split("\n"), ["1. مسطرة", "2. خيط"])

    def test_prose_without_lists_is_untouched(self):
        text = "الطلاب قرأوا 40 نصا على الشاشة، والوقت زاد 12 دقيقة."
        self.assertEqual(text_fix.fix_list_numbering(text), (text, 0))


class TestPaperHeadingAndLists(unittest.TestCase):
    """المحرك الحقيقي بموديل صناعي: عنوان القسم = عنوان البحث، وترقيم الأدوات مظبوط."""

    def setUp(self):
        import tempfile
        from pathlib import Path
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self._old = database.DB_PATH
        database.DB_PATH = Path(self.tmp.name) / "p8.db"
        database.init_db()
        self.addCleanup(setattr, database, "DB_PATH", self._old)
        database.set_setting("check_sources", "0")

    def test_every_section_heading_is_the_full_paper_title(self):
        result = acc.run_paper(acc.StubModel())
        for sec in result["individual_research"]:
            self.assertEqual(sec["heading"], result["title"])

    def test_tools_list_numbering_is_repaired_in_the_final_paper(self):
        stub = acc.StubModel()
        stub.practical_list = True
        result = acc.run_paper(stub)
        text = result["practical_application"]
        self.assertNotIn("\n1. كل الأدوات", text)
        self.assertIn("كل الأدوات دي موجودة في البيت", text)
        self.assertGreaterEqual(result.get("text_fix_changes", 0), 1)


class TestProviderErrorMessages(unittest.TestCase):
    def test_404_names_the_provider_and_the_model(self):
        msg = ai_providers.explain_http("groq", "llama-3.3-70b-versatile", 404)
        self.assertIn("groq", msg)
        self.assertIn("llama-3.3-70b-versatile", msg)
        self.assertIn("404", msg)

    def test_401_points_at_the_key(self):
        msg = ai_providers.explain_http("openrouter", "openai/gpt-4o-mini", 401)
        self.assertIn("المفتاح", msg)

    def test_openrouter_default_is_a_model_that_exists(self):
        # اتغيّر في مرحلة 9: الافتراضي بقى موديل :free لأن المشروع كله مجاني بقرار واليد.
        import inspect
        import re
        src = inspect.getsource(ai_providers.OpenRouterProvider.__init__)
        default = re.search(r'os\.getenv\("OPENROUTER_MODEL", "([^"]+)"\)', src)
        self.assertIsNotNone(default)
        self.assertTrue(default.group(1).endswith(":free"), default.group(1))


if __name__ == "__main__":
    unittest.main()


class TestModelDiscovery(unittest.TestCase):
    """القايمة الحقيقية من /models بتاع المزوّد، مش قايمة مكتوبة بالإيد."""

    class _Resp:
        def __init__(self, payload, status=200):
            self._payload = payload
            self.status_code = status
            self.text = str(payload)[:200]

        def json(self):
            return self._payload

    def test_groq_default_is_a_model_that_exists_for_the_account(self):
        import inspect
        import re
        src = inspect.getsource(ai_providers.GroqProvider.__init__)
        default = re.search(r'os\.getenv\("GROQ_MODEL", "([^"]+)"\)', src)
        self.assertIsNotNone(default)
        self.assertEqual(default.group(1), "openai/gpt-oss-120b")

    def test_groq_models_come_from_the_api(self):
        import check_models
        payload = {"data": [{"id": "openai/gpt-oss-120b"}, {"id": "whisper-large-v3"},
                            {"id": "allam-2-7b"}]}
        seen = {}

        def fake_get(url, **kwargs):
            seen["url"] = url
            seen["auth"] = kwargs.get("headers", {}).get("Authorization")
            return self._Resp(payload)

        models, error = check_models.fetch_models("groq", "test-key", http_get=fake_get)
        self.assertIsNone(error)
        self.assertEqual(models, ["openai/gpt-oss-120b", "whisper-large-v3", "allam-2-7b"])
        self.assertEqual(seen["url"], "https://api.groq.com/openai/v1/models")
        self.assertEqual(seen["auth"], "Bearer test-key")
        self.assertFalse(check_models.looks_like_chat("whisper-large-v3"))
        self.assertTrue(check_models.looks_like_chat("openai/gpt-oss-120b"))

    def test_gemini_filters_out_models_without_generate_content(self):
        import check_models
        payload = {"models": [
            {"name": "models/gemini-x", "supportedGenerationMethods": ["generateContent"]},
            {"name": "models/embedding-001", "supportedGenerationMethods": ["embedContent"]},
        ]}
        models, error = check_models.fetch_models(
            "gemini", "k", http_get=lambda url, **kw: self._Resp(payload))
        self.assertIsNone(error)
        self.assertEqual(models, ["gemini-x"])

    def test_http_error_is_reported_not_swallowed(self):
        import check_models
        models, error = check_models.fetch_models(
            "openrouter", "k", http_get=lambda url, **kw: self._Resp({"error": "nope"}, 404))
        self.assertEqual(models, [])
        self.assertIn("404", error)
