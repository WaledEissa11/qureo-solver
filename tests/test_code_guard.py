# -*- coding: utf-8 -*-
"""سطور الكود لازم تعدّي كل مراحل التنظيف والتصدير زي ما هي.

كانت أسماء الدوال والمتغيرات بتتمسح (حارس «الإنجليزي الدخيل») والـbidi
بيقلب ترتيب الرموز، فسطر بايثون كان بيطلع في الـPDF رموز مبعثرة.
"""
import unittest

import code_guard
import content_guard
import math_plain
import review_pass
import text_fix


SNIPPET = """def sort_numbers(nums):
    return sorted(nums)

numbers = [3, 1, 2]
print(sort_numbers(numbers))"""

SECTION = (
    "افتح محرر النصوص واكتب الكود التالي:\n"
    "```python\n"
    + SNIPPET + "\n"
    "```\n"
    "احفظ الملف باسم sort.py وشغّله من سطر الأوامر."
)


def _doc(text=SECTION):
    return {
        "language": "ar",
        "introduction": "مقدمة قصيرة عن الموضوع.",
        "conclusion": "خلاصة البحث.",
        "individual_research": [],
        "practical_application": text,
        "references": ["Crossref (2024). Test title. https://doi.org/10.1234/abc"],
    }


class TestCodeDetection(unittest.TestCase):

    def test_code_lines_are_recognised(self):
        for line in ("def f(x):", "    return sorted(nums)", "print(a)",
                     "numbers = [3, 1, 2]", "for i in range(5):", "    ]"):
            self.assertTrue(code_guard.is_code_line(line), line)

    def test_arabic_prose_is_not_code(self):
        for line in ("الطالب يسجل الوقت في الجدول.",
                     "نستخدم Python في التجربة.",   # كلمة إنجليزية جوه نص عربي
                     "افتح محرر النصوص واكتب الكود التالي:"):
            self.assertFalse(code_guard.is_code_line(line), line)

    def test_a_reference_line_is_not_code(self):
        self.assertFalse(code_guard.is_code_line(
            "Smith, J. (2020). A title. Journal of Things, 12(3), 45-67."))

    def test_a_fenced_block_is_code_even_without_code_shape(self):
        text = "```\nكلام جوه بلوك كود\n```"
        self.assertEqual([f for f, _l in code_guard.lines(text)], [True, True, True])


class TestThePipelineLeavesCodeAlone(unittest.TestCase):

    def _run_pipeline(self, data):
        # نفس ترتيب المعالجة في research_engine قبل التصدير
        math_plain.plain_math_document(data)
        text_fix.fix_stray_english(data)
        text_fix.neutralize_result_claims_in_doc(data)
        cleaned, _removed = content_guard.strip_fabricated_sentences(
            data["practical_application"])
        data["practical_application"] = cleaned
        review_pass.enforce_citations(data)
        return data

    def test_the_code_block_survives_byte_for_byte(self):
        out = self._run_pipeline(_doc())["practical_application"]
        self.assertIn(SNIPPET, out)
        for line in SNIPPET.split("\n"):
            self.assertIn(line, out, line)

    def test_an_unfenced_snippet_survives_too(self):
        text = ("خطوات التجربة:\n"
                "def sort_numbers(nums):\n"
                "    return sorted(nums)\n"
                "print(sort_numbers([3, 1, 2]))\n"
                "سجّل الوقت.")
        out = self._run_pipeline(_doc(text))["practical_application"]
        for line in ("def sort_numbers(nums):", "    return sorted(nums)",
                     "print(sort_numbers([3, 1, 2]))"):
            self.assertIn(line, out, line)

    def test_prose_around_the_code_is_still_cleaned(self):
        # أدوات ربط إنجليزية دخيلة بتتشال، والكود اللي جنبها بيفضل زي ما هو
        text = ("مقدمة about the الرموز هنا.\n"
                "```\nprint(1)\n```\n"
                "وفي الختام with the خلاص.")
        out = self._run_pipeline(_doc(text))["practical_application"]
        self.assertNotIn(" about ", out)
        self.assertNotIn(" with ", out)
        self.assertIn("print(1)", out)

    def test_a_fabricated_number_inside_code_is_not_a_claim(self):
        text = "```\nrate = 50 % 7\nprint(rate)\n```"
        out = self._run_pipeline(_doc(text))["practical_application"]
        self.assertIn("rate = 50 % 7", out)


INLINE = ("افتح محرر النصوص واكتب الكود التالي: def bubble_sort(nums):\n"
          "    n = len(nums)\n"
          "    for i in range(n):\n"
          "        if nums[j] > nums[j + 1]:\n"
          "            nums[j], nums[j + 1] = nums[j + 1], nums[j]\n"
          "    return nums\n"
          "\n"
          "numbers = [5, 3, 8, 1]\n"
          "print(bubble_sort(numbers))\n"
          "احفظ الملف وشغله.")


class TestCodeOnTheSameLineAsArabic(unittest.TestCase):
    """الكود اللي بيبدأ على نفس سطر الجملة العربية — الشكل اللي ضيّع الكود."""

    def test_the_code_part_is_split_from_the_arabic_sentence(self):
        prose, code = code_guard.split_trailing_code(
            "افتح محرر النصوص واكتب الكود التالي: def bubble_sort(nums):")
        self.assertEqual(prose, "افتح محرر النصوص واكتب الكود التالي:")
        self.assertEqual(code, "def bubble_sort(nums):")

    def test_an_english_word_inside_arabic_prose_is_not_code(self):
        for line in ("نستخدم Python في التجربة.", "المصدر (Crossref 2024)"):
            self.assertEqual(code_guard.split_trailing_code(line), (line, ""))

    def test_the_inline_snippet_survives_the_pipeline(self):
        doc = _doc(INLINE)
        math_plain.plain_math_document(doc)
        text_fix.fix_stray_english(doc)
        text_fix.neutralize_result_claims_in_doc(doc)
        doc["practical_application"], _n = content_guard.strip_fabricated_sentences(
            doc["practical_application"])
        review_pass.enforce_citations(doc)
        out = doc["practical_application"]
        for line in INLINE.split("\n")[1:]:
            if line.strip():
                self.assertIn(line, out, line)
        self.assertIn("def bubble_sort(nums):", out)

    def test_the_inline_snippet_reaches_the_pdf_left_aligned(self):
        import fpdf
        drawn = []
        real = fpdf.FPDF.multi_cell

        def spy(self, w=None, h=None, txt="", **kw):
            drawn.append((str(txt), kw.get("align")))
            return real(self, w, h, txt, **kw)

        fpdf.FPDF.multi_cell = spy
        try:
            _pdf(INLINE)
        finally:
            fpdf.FPDF.multi_cell = real
        for line in INLINE.split("\n"):
            if line.strip() and code_guard.is_code_line(line):
                self.assertIn((line, "L"), drawn, line)


def _pdf(text):
        import pdf_builder
        data = {
            "language": "ar",
            "cover": {"ministry": "وزارة التربية والتعليم", "grade": "الصف الثاني الثانوي",
                      "academic_year": "2026 / 2027", "team": ["أحمد"]},
            "subject": "الحاسب الآلي",
            "title": "بناء أداة فرز أعداد بايثون",
            "introduction": "مقدمة قصيرة.",
            "individual_research": [],
            "practical_application": text,
            "conclusion": "خلاصة.",
            "references": ["Crossref (2024). Test. https://doi.org/10.1234/abc"],
        }
        return pdf_builder.build_pdf_bytes(data)


class TestRenderersKeepCodeLeftToRight(unittest.TestCase):

    def test_pdf_never_shapes_a_code_line(self):
        """الـbidi والتشكيل مبيتطبقوش على سطر كود خالص."""
        import pdf_builder
        seen = []
        real = pdf_builder._shape

        def spy(text):
            seen.append(str(text))
            return real(text)

        old = pdf_builder._shape
        pdf_builder._shape = spy
        try:
            _pdf(SECTION)
        finally:
            pdf_builder._shape = old
        self.assertTrue(seen, "المفروض فيه نص عربي اتشكّل")
        for shaped in seen:
            self.assertNotIn("sort_numbers", shaped)

    def test_pdf_draws_every_code_line_left_aligned_and_unchanged(self):
        """اللي بيتبعت للرسم هو السطر زي ما هو وبمحاذاة شمال (مفيش bidi)."""
        import fpdf
        drawn = []
        real = fpdf.FPDF.multi_cell

        def spy(self, w=None, h=None, txt="", **kw):
            drawn.append((str(txt), kw.get("align")))
            return real(self, w, h, txt, **kw)

        fpdf.FPDF.multi_cell = spy
        try:
            _pdf(SECTION)
        finally:
            fpdf.FPDF.multi_cell = real
        for line in SNIPPET.split("\n"):
            if not line.strip():
                continue
            self.assertIn((line, "L"), drawn, line)

    def test_docx_writes_a_code_line_left_aligned_and_without_rtl(self):
        import docx_builder
        data = {
            "language": "ar",
            "cover": {"ministry": "وزارة", "grade": "الصف", "academic_year": "2026",
                      "team": ["أحمد"]},
            "subject": "الحاسب", "title": "بناء أداة فرز",
            "introduction": "مقدمة.", "individual_research": [],
            "practical_application": SECTION, "conclusion": "خلاصة.",
            "references": ["X (2024). https://doi.org/10.1234/abc"],
        }
        raw = docx_builder.build_docx_bytes(data)
        import io as _io
        import zipfile
        with zipfile.ZipFile(_io.BytesIO(raw)) as z:
            xml = z.read("word/document.xml").decode("utf-8")
        idx = xml.index("def sort_numbers(nums):")
        start = xml.rindex("<w:p>", 0, idx)
        para = xml[start:xml.index("</w:p>", idx)]
        self.assertNotIn("<w:rtl/>", para)
        self.assertIn('w:val="left"', para)
        self.assertIn("sort_numbers", para)


if __name__ == "__main__":
    unittest.main()
