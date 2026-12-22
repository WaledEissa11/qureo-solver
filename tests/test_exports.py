"""Regression tests for generated Word/PDF export primitives."""
from io import BytesIO
import unittest
import zipfile
import xml.etree.ElementTree as ET

from docx import Document

import docx_builder
import pdf_builder


class TestDocxExport(unittest.TestCase):
    def sample(self):
        return {
            "title": "بحث عن حماية البيانات & الخصوصية",
            "subject": "علوم الحاسب",
            "cover": {
                "ministry": "وزارة التربية والتعليم",
                "grade": "الصف الثاني الثانوي",
                "academic_year": "2026 / 2027",
                "team": ["طالب <أ>", "طالب & ب"],
            },
            "index": ["المقدمة", "المراجع"],
            "introduction": "نص عربي يحتوي على <علامة> و & ورمز اقتباس.",
            "individual_research": [{
                "student_name": "طالب <أ>",
                "question": "كيف نحمي البيانات؟",
                "heading": "مقدمة فردية",
                "role": "تحليل المصادر",
                "executed_part": "مراجعة أمثلة",
                "paragraphs": ["فقرة عربية للاختبار."],
                "key_points": ["الخصوصية أولًا"],
            }],
            "practical_application": "تطبيق عملي قابل للمراجعة.",
            "conclusion": "الخلاصة والتوصيات.",
            "references": ["Smith, J. (2024). Privacy research."],
            "reference_flags": ["needs_check"],
            "ai_disclosure": "استُخدمت أدوات الذكاء الاصطناعي للمساعدة.",
        }

    def test_docx_is_a_valid_openable_office_document(self):
        payload = docx_builder.build_docx_bytes(self.sample())
        self.assertTrue(payload.startswith(b"PK"))
        with zipfile.ZipFile(BytesIO(payload)) as archive:
            self.assertIn("word/document.xml", archive.namelist())
            self.assertTrue(archive.testzip() is None)
            ET.fromstring(archive.read("word/document.xml"))
        document = Document(BytesIO(payload))
        text = "\n".join(p.text for p in document.paragraphs)
        self.assertIn("بحث عن حماية البيانات & الخصوصية", text)
        self.assertIn("طالب <أ>", text)
        self.assertIn("محتاج مراجعة", text)
        self.assertIn("إقرار استخدام أدوات الذكاء الاصطناعي", text)

    def test_docx_escapes_xml_metacharacters_without_losing_text(self):
        payload = docx_builder.build_docx_bytes({
            "title": 'A & B < C > D "quoted"',
            "cover": {"team": ["X & Y"]},
            "references": [],
        })
        document = Document(BytesIO(payload))
        text = "\n".join(p.text for p in document.paragraphs)
        self.assertIn('A & B < C > D "quoted"', text)
        self.assertIn("X & Y", text)


class TestPdfTextSafety(unittest.TestCase):
    def test_pdf_sanitizer_preserves_arabic_and_removes_unsupported_glyphs(self):
        cleaned = pdf_builder._sanitize("العربية English 123 😀 漢字")
        self.assertIn("العربية", cleaned)
        self.assertIn("English 123", cleaned)
        self.assertNotIn("😀", cleaned)
        self.assertNotIn("漢", cleaned)

    def test_pdf_long_tokens_are_split_before_layout(self):
        value = "A" * 175
        result = pdf_builder._split_long_words(value, max_chars=80)
        chunks = result.split()
        self.assertEqual([len(x) for x in chunks], [80, 80, 15])


if __name__ == "__main__":
    unittest.main()
