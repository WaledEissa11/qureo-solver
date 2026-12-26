# -*- coding: utf-8 -*-
"""بوابة التسليم: كل فحص لوحده، وكل فحص بيمنع لما يلاقي حالته.

والعطل = منع، مش تعدية.
"""
import unittest

import delivery_gate as dg


def pages_of(*texts):
    return list(texts)


class TestEveryPageHasText(unittest.TestCase):

    def test_a_blank_page_is_caught(self):
        fails = dg.check_pages_have_text(pages_of("صفحة فيها كلام", "  \n ", "صفحة تانية"))
        self.assertEqual([f["check"] for f in fails], ["blank_page"])
        self.assertEqual(fails[0]["page"], 2)

    def test_a_full_paper_passes(self):
        self.assertEqual(dg.check_pages_have_text(pages_of("كلام كتير هنا", "وكلام تاني")), [])


class TestEmptyBrackets(unittest.TestCase):

    def test_every_shape_is_caught(self):
        for bad in ("محرر بايثون () هنا.", "محرر ( ) هنا.", "محرر ) ( هنا."):
            with self.subTest(bad=bad):
                fails = dg.check_empty_brackets(pages_of(bad))
                self.assertEqual([f["check"] for f in fails], ["empty_brackets"], bad)
                self.assertEqual(fails[0]["page"], 1)

    def test_a_real_parenthetical_passes(self):
        self.assertEqual(dg.check_empty_brackets(
            pages_of("محرر بايثون (IDLE أو VS Code) موجود.")), [])


class TestOperatorLineEndings(unittest.TestCase):

    def test_a_line_ending_on_an_operator_is_caught(self):
        for tail in ("=", "+", "-", "*", "/"):
            with self.subTest(tail=tail):
                fails = dg.check_operator_line_endings(
                    pages_of("المعادلة: المقارنات %s\nسطر تاني" % tail))
                self.assertIn("operator_line_end", [f["check"] for f in fails])

    def test_a_dangling_colon_at_the_end_of_a_page_is_caught(self):
        fails = dg.check_operator_line_endings(pages_of("التفسير العلمي:\nالمعادلة:"))
        self.assertIn("dangling_colon", [f["check"] for f in fails])

    def test_a_colon_that_introduces_text_passes(self):
        self.assertEqual(dg.check_operator_line_endings(
            pages_of("خطوات التجربة:\n1. فتح الملف.")), [])

    def test_a_code_line_ending_with_a_colon_passes(self):
        self.assertEqual(dg.check_operator_line_endings(
            pages_of("def bubble_sort(nums):\n    return nums")), [])


class TestCodeBlocks(unittest.TestCase):

    def test_mangled_code_is_caught(self):
        fails = dg.check_code_blocks(
            pages_of("[ < x x x < ] = [x x x == ] = [2//()] = :1 => () :() :"))
        self.assertIn("code_mangled", [f["check"] for f in fails])

    def test_unbalanced_brackets_are_caught(self):
        fails = dg.check_code_blocks(pages_of("def f(x:\n    return x"))
        self.assertIn("code_unbalanced", [f["check"] for f in fails])

    def test_a_punctuation_only_line_is_caught(self):
        fails = dg.check_code_blocks(pages_of("::: --- ===\nسطر عادي"))
        self.assertIn("code_mangled", [f["check"] for f in fails])

    def test_code_promised_but_absent_is_caught(self):
        fails = dg.check_code_blocks(pages_of("اكتب الكود التالي ثم شغله."))
        self.assertIn("code_missing", [f["check"] for f in fails])

    def test_real_code_passes(self):
        self.assertEqual(dg.check_code_blocks(pages_of(
            "def bubble_sort(nums):\n    for i in range(len(nums)):\n"
            "        if nums[i] > nums[i + 1]:\n            return nums")), [])

    def test_a_table_row_is_not_code(self):
        self.assertEqual(dg.check_code_blocks(pages_of("| ______ | ______ |")), [])


class TestReferences(unittest.TestCase):

    def test_an_empty_references_section_is_caught(self):
        fails = dg.check_references(pages_of(
            "المراجع والمصادر\n\nإقرار استخدام أدوات الذكاء الاصطناعي:"))
        self.assertIn("references_empty", [f["check"] for f in fails])

    def test_a_count_mismatch_is_caught(self):
        page = "المراجع والمصادر\n1. مرجع أول\n2. مرجع تاني"
        fails = dg.check_references(pages_of("صفحة", page),
                                    {"references": ["a", "b", "c"]})
        self.assertIn("reference_count", [f["check"] for f in fails])

    def test_a_matching_count_passes(self):
        page = "المراجع والمصادر\n1. مرجع أول\n2. مرجع تاني"
        self.assertEqual(dg.check_references(pages_of("صفحة", page),
                                             {"references": ["a", "b"]}), [])


class TestWordCount(unittest.TestCase):

    def test_a_body_short_of_the_reported_count_is_caught(self):
        body = "كلمة " * 100
        fails = dg.check_word_count(pages_of(body, "المراجع والمصادر\n1. مرجع"),
                                    {"references": ["a"], "introduction": "كلمة " * 400})
        self.assertIn("word_count_inflated", [f["check"] for f in fails])

    def test_a_long_reference_list_does_not_block_a_good_paper(self):
        """المراجع بتتعدّ جوّاه وبتتشال من المقارنة — ورقة سليمة مراجعها كتير ماتتوقفش."""
        body = "كلمة " * 400
        refs = "المراجع والمصادر\n" + "\n".join(
            "%d. مرجع " % i + "كلمة " * 40 for i in range(1, 21))
        data = {"references": ["كلمة " * 40] * 20,
                "introduction": "كلمة " * 400}
        self.assertEqual(dg.check_word_count(pages_of(body, refs), data), [])

    def test_a_page_number_is_not_a_word_count_claim(self):
        """رقم صفحة جنب «عدد الكلمات» في الفهرس مش ادّعاء."""
        self.assertEqual(dg.check_word_count(pages_of("عدد الكلمات: 4", "كلمة"), None), [])

    def test_references_are_not_counted_in_the_body(self):
        body = "كلمة " * 300
        refs = "المراجع والمصادر\n" + ("1. مرجع " + "كلمة " * 500)
        # المتن 300 كلمة والمعلن 300: المراجع الطويلة مش المفروض تزوّد الرقم
        self.assertEqual(dg.check_word_count(pages_of(body, refs),
                                             {"references": ["a"], "introduction": "كلمة " * 300}), [])


class TestTheGateItself(unittest.TestCase):

    def test_a_broken_pdf_counts_as_a_failure(self):
        ok, fails = dg.gate(b"not a pdf", None, "paper-x")
        self.assertFalse(ok)
        self.assertEqual([f["check"] for f in fails], ["gate_crash"])

    def test_a_crashing_check_counts_as_a_failure(self):
        real = dg.CHECKS

        def boom(pages, data=None):
            raise RuntimeError("انفجر")

        real_pages = dg.page_texts
        dg.CHECKS = (boom,)
        dg.page_texts = lambda _b: ["صفحة فيها كلام"]
        try:
            ok, fails = dg.gate(b"anything", None, "paper-y")
        finally:
            dg.CHECKS = real
            dg.page_texts = real_pages
        self.assertFalse(ok)
        self.assertIn("check_crash:boom", [f["check"] for f in fails])

    def test_the_admin_notice_names_the_paper_check_and_page(self):
        notice = dg.failure_notice("paper-7", [
            {"check": "empty_brackets", "page": 12, "detail": "قوسين فاضيين"}])
        self.assertIn("paper-7", notice)
        self.assertIn("قوسين فاضيين", notice)   # اسم المشكلة بالعربي
        self.assertIn("12", notice)
        # الرسالة لازم تقول من أول سطر إن فيه ورقة اتوقفت وطالب مستني
        self.assertIn("اتوقفت", notice.splitlines()[0])
        self.assertIn("الطالب مستني", notice)

    def test_the_gate_notifies_once_and_returns_the_failures(self):
        sent = []
        ok, fails = dg.gate_or_block(b"broken", None, "paper-9", notify=sent.append)
        self.assertFalse(ok)
        self.assertEqual(len(sent), 1)
        self.assertIn("paper-9", sent[0])


if __name__ == "__main__":
    unittest.main()
