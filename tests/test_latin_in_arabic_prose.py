# -*- coding: utf-8 -*-
"""اللاتيني المشروع جوه النص العربي بيفضل زي ما هو.

حارس «الإنجليزي الدخيل» كان بقايمة كلمات مسموحة، فأي كلمة لاتينية تانية
بتتمسح: أسماء برامج (VS Code)، أجزاء معادلات (n-1)، وأسماء منتجات.
"""
import unittest

import content_guard
import math_plain
import review_pass
import text_fix


CASES = (
    # أقواس فيها أسماء برامج لاتينية
    "الأدوات: حاسوب محمول، محرر بايثون (IDLE أو VS Code)، ملفات نصية.",
    # معادلة على نفس السطر
    "المعادلة: المقارنات = n(n-1)/2",
    # سطر معادلة كامل
    "المعادلة: المقارنات = N × (N − 1) ÷ 2",
    # جملة عربية فيها اسم منتج
    "نستخدم Python وVS Code في التجربة.",
    # متغيرات ومعاملات
    "لو n = 10 تكون المقارنات 45.",
)


def _pipeline(text):
    data = {"practical_application": text, "introduction": text,
            "conclusion": text, "individual_research": [],
            "references": ["X (2024). https://doi.org/10.1234/abc"]}
    math_plain.plain_math_document(data)
    text_fix.fix_stray_english(data)
    text_fix.neutralize_result_claims_in_doc(data)
    data["practical_application"], _n = content_guard.strip_fabricated_sentences(
        data["practical_application"])
    review_pass.enforce_citations(data)
    return data["practical_application"]


class TestLatinContentSurvives(unittest.TestCase):

    def test_every_case_comes_out_of_the_pipeline_unchanged(self):
        for case in CASES:
            with self.subTest(case=case):
                self.assertEqual(_pipeline(case), case)

    def test_a_parenthetical_keeps_its_latin_names(self):
        out = text_fix._strip_stray_english(
            "محرر بايثون (IDLE أو VS Code) موجود في البيت.")[0]
        self.assertIn("IDLE", out)
        self.assertIn("VS Code", out)

    def test_a_formula_keeps_its_parts(self):
        out = text_fix._strip_stray_english("المقارنات = n(n-1)/2")[0]
        self.assertIn("n-1", out)

    def test_a_product_name_survives(self):
        out = text_fix._strip_stray_english("نستخدم LanguageTool وGoogle Docs.")[0]
        self.assertIn("LanguageTool", out)
        self.assertIn("Google Docs", out)


class TestStrayEnglishIsStillRemoved(unittest.TestCase):

    def test_english_filler_words_are_still_deleted(self):
        out, n = text_fix._strip_stray_english("مقدمة about the topic هنا في الفقرة.")
        self.assertGreaterEqual(n, 2)
        self.assertNotIn(" about ", out)
        self.assertNotIn(" the ", out)
        self.assertIn("topic", out, "الكلمة اللي مش ضوضاء بتفضل")

    def test_a_capitalised_word_is_never_deleted(self):
        out, _n = text_fix._strip_stray_english("برنامج The Tool مفيد.")
        self.assertIn("The", out)
        self.assertIn("Tool", out)


if __name__ == "__main__":
    unittest.main()
