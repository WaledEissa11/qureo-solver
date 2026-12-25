# -*- coding: utf-8 -*-
"""تستات انحدار لإصلاحات P1.

- _expand_text و _expand_practical كانوا بيستخدموا lang جوه الـf-string وهو
  مش باراميتر، فالنداء كان بيرمي NameError ويتبلع في except Exception: pass.
- pdf_cache_path كان بيدخّل template في اسم الملف من غير تنضيف.
"""

import os
import unittest
from unittest import mock

import research_engine
import task_manager as tm
from research_engine import ResearchEngine


class TestExpansionGetsLanguage(unittest.TestCase):
    """التوسيع لازم يشتغل ويمرّر لغة البحث لتوجيه المادة."""

    def _engine(self, captured):
        engine = ResearchEngine.__new__(ResearchEngine)
        engine._lang = ""

        def fake_call(prompt, max_tokens=8192, required_keys=None):
            captured.append(prompt)
            return {"text": "نص موسّع"}

        engine._call = fake_call
        return engine

    def test_expand_text_runs(self):
        captured = []
        engine = self._engine(captured)
        out = engine._expand_text("المقدمة المشتركة", "نص قديم")
        self.assertEqual(out, "نص موسّع")
        self.assertEqual(len(captured), 1)

    def test_expand_practical_runs(self):
        captured = []
        engine = self._engine(captured)
        out = engine._expand_practical("عنوان البحث", "اللغة العربية", "تطبيق قديم")
        self.assertEqual(out, "نص موسّع")
        self.assertEqual(len(captured), 1)

    def test_expand_text_passes_lang_to_guidance(self):
        captured = []
        engine = self._engine(captured)
        with mock.patch.object(research_engine.subject_guidance, "guidance_for",
                               return_value="GUIDE") as guide:
            engine._expand_text("المقدمة المشتركة", "نص قديم", 400,
                                "اللغة العربية", "English")
        guide.assert_called_once_with("اللغة العربية", "English")


class TestPdfCachePathIsSafe(unittest.TestCase):
    """template جاي من الرابط، فلازم ما يخرجش بره مجلد الكاش."""

    def _cache_dir(self):
        return os.path.realpath(os.path.join(
            os.path.dirname(os.path.abspath(tm.__file__)), "data", "pdf_cache"))

    def test_template_cannot_escape_cache_dir(self):
        for template in ("../../etc/passwd", "..", "a/b", "ministry/../../x"):
            path = tm.pdf_cache_path("task123", template)
            if path is None:
                continue
            self.assertEqual(os.path.dirname(os.path.realpath(path)),
                             self._cache_dir(), template)

    def test_normal_template_still_lands_in_cache_dir(self):
        path = tm.pdf_cache_path("task123", "ministry")
        self.assertIsNotNone(path)
        self.assertTrue(path.endswith("task123_ministry.pdf"))
        self.assertEqual(os.path.dirname(os.path.realpath(path)), self._cache_dir())


if __name__ == "__main__":
    unittest.main(verbosity=2)
