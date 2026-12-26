# -*- coding: utf-8 -*-
"""ثلاث حالات كانت بتطلع غلط في ورقة الطالب بعد تصليحات ديسمبر.

1) أقواس بتفضل فاضية بعد ما كلمة إنجليزية دخيلة تتشال: «الشيفرة () في».
2) كلمات برمجة في جملة عربية (حلقة for) كانت بتتشال زي الضوضاء.
3) نداء دالة في وسط جملة عربية (print("hi")) كان بيتقلب بالـbidi.
4) بيئة LaTeX (\\begin{equation}) كانت بتطلع «equation=bequation».
"""
import unittest

import code_guard
import math_plain
import text_fix


class TestEmptyParentheticals(unittest.TestCase):

    def test_a_stripped_word_leaves_no_empty_brackets(self):
        out, n = text_fix._strip_stray_english(
            "بيئات تطوير متكاملة سهّلت كتابة وتصحيح الشيفرة (the) في المشروع.")
        self.assertNotIn("()", out)
        self.assertNotIn("( )", out)
        self.assertEqual(n, 1)
        self.assertIn("الشيفرة في المشروع", out)

    def test_brackets_that_arrive_empty_are_removed(self):
        out, _n = text_fix._strip_stray_english(
            "التوثيق الرسمي للغة بايثون وموارد تطوير الويب ().")
        self.assertNotIn("()", out)
        self.assertTrue(out.endswith("الويب."))

    def test_a_real_parenthetical_survives(self):
        out, _n = text_fix._strip_stray_english("محرر بايثون (IDLE أو VS Code) موجود.")
        self.assertIn("(IDLE أو VS Code)", out)


class TestStrippingBoundaries(unittest.TestCase):
    """الكلمة في أول السطر أو آخره: نفس القاعدة، مش استثناء."""

    def test_a_filler_word_at_the_start_of_the_line_is_still_stripped(self):
        out, n = text_fix._strip_stray_english("the مقدمة عن الموضوع.")
        self.assertNotIn("the", out)
        self.assertEqual(n, 1)

    def test_a_filler_word_at_the_end_of_the_line_is_still_stripped(self):
        out, n = text_fix._strip_stray_english("مقدمة عن الموضوع about")
        self.assertNotIn("about", out)
        self.assertEqual(n, 1)

    def test_a_variable_next_to_an_operator_is_kept_at_the_edges(self):
        self.assertIn("a", text_fix._strip_stray_english("a = b في المتن.")[0])


class TestProgrammingWordsSurvive(unittest.TestCase):

    def test_for_in_an_arabic_sentence_is_kept(self):
        out, n = text_fix._strip_stray_english(
            "نستخدم حلقة for في بايثون لطباعة العناصر.")
        self.assertIn("for", out)
        self.assertEqual(n, 0)

    def test_if_and_while_are_kept(self):
        for word in ("if", "while", "in", "not"):
            with self.subTest(word=word):
                out, _n = text_fix._strip_stray_english(f"الشرط {word} بيتنفذ هنا.")
                self.assertIn(word, out)

    def test_english_filler_is_still_stripped(self):
        out, n = text_fix._strip_stray_english("مقدمة about the topic هنا في الفقرة.")
        self.assertNotIn(" the ", out)
        self.assertEqual(n, 2)


class TestInlineCodeInArabicLine(unittest.TestCase):

    def test_a_call_inside_a_sentence_is_split_out(self):
        out = code_guard.break_inline_code(
            'السطر الكودي: print("hello") يطبع نصا.')
        self.assertEqual(out.split("\n"),
                         ["السطر الكودي:", 'print("hello")', "يطبع نصا."])

    def test_an_equation_is_not_split(self):
        for line in ("المعادلة: المقارنات = n(n-1)/2",
                     "لو n = 10 تكون المقارنات 45.",
                     "المعادلة: المقارنات = N × (N − 1) ÷ 2"):
            with self.subTest(line=line):
                self.assertEqual(code_guard.break_inline_code(line), line)

    def test_an_arabic_line_without_code_is_untouched(self):
        line = "نستخدم Python وVS Code في التجربة."
        self.assertEqual(code_guard.break_inline_code(line), line)


class TestLatexEnvironments(unittest.TestCase):

    def test_equation_environment_becomes_plain_math(self):
        out, n = math_plain.plain_math(
            "معادلة أخرى: \\begin{equation}a=b\\end{equation} في المتن.")
        self.assertNotIn("equation", out)
        self.assertNotIn("\\", out)
        self.assertIn("a=b", out)
        self.assertEqual(n, 1)

    def test_align_environment_loses_its_wrapper(self):
        out, _n = math_plain.plain_math(
            "\\begin{align}x &= y + 1 \\\\ z &= 2\\end{align}")
        self.assertNotIn("align", out)
        self.assertNotIn("\\", out)
        self.assertIn("x", out)
        self.assertIn("z", out)

    def test_a_single_letter_variable_is_not_noise(self):
        out, _n = text_fix._strip_stray_english("المعادلة a = b في المتن.")
        self.assertIn("a = b", out)

    def test_environment_survives_the_full_text_pass(self):
        line = "معادلة أخرى: \\begin{equation}a=b\\end{equation} في المتن."
        stripped, _n = text_fix._strip_prose_only(line)
        out, _m = math_plain.plain_math(stripped)
        self.assertIn("a=b", out)
        self.assertNotIn("equation", out)

    def test_inline_dollar_math_still_works(self):
        out, _n = math_plain.plain_math("المعادلة $n(n-1)/2$ للعدد.")
        self.assertIn("n(n-1)/2", out)


if __name__ == "__main__":
    unittest.main()
