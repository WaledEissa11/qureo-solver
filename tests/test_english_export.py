"""Regression tests for fully English document exports."""
import unittest
import zipfile
import io

import docx_builder


class EnglishExportTests(unittest.TestCase):
    def sample(self):
        return {
            "language": "English",
            "title": "Artificial Intelligence and Translation",
            "subject": "English",
            "cover": {
                "ministry": "Ministry of Education and Technical Education",
                "grade": "Secondary School",
                "academic_year": "2026–2027",
                "team": ["Student One"],
            },
            "index": ["Introduction", "Individual Research", "Conclusion", "References"],
            "introduction": "Artificial intelligence is changing translation practice.",
            "individual_research": [{
                "student_name": "Student One",
                "question": "How does AI affect translation?",
                "role": "",
                "executed_part": "",
                "heading": "Translation Technologies",
                "paragraphs": ["AI tools can support translators when outputs are reviewed."],
                "key_points": ["Human review remains essential."],
            }],
            "practical_application": "Compare two translations and document the differences.",
            "conclusion": "AI can support translation but does not replace human judgment.",
            "references": ["UNESCO. (2023). Guidance for generative AI in education and research."],
            "reference_flags": ["verified"],
            "ai_disclosure": "AI tools were used for drafting support. The student reviewed the final work.",
        }

    def test_docx_english_export_uses_ltr_and_english_labels(self):
        payload = docx_builder.build_docx_bytes(self.sample())
        with zipfile.ZipFile(io.BytesIO(payload)) as archive:
            xml = archive.read("word/document.xml").decode("utf-8")
        self.assertIn("Table of Contents", xml)
        self.assertIn("Research Question", xml)
        self.assertIn("AI Use Disclosure", xml)
        self.assertIn('<w:bidi w:val="0"/>', xml)
        self.assertNotIn("فهرس البحث", xml)
        self.assertNotIn("السؤال الفرعي", xml)
        self.assertNotIn("إقرار استخدام أدوات الذكاء الاصطناعي", xml)

    def test_unknown_student_role_is_not_fabricated_in_export(self):
        payload = docx_builder.build_docx_bytes(self.sample())
        with zipfile.ZipFile(io.BytesIO(payload)) as archive:
            xml = archive.read("word/document.xml").decode("utf-8")
        self.assertNotIn("John Doe", xml)
        self.assertNotIn("Student Role:", xml)


if __name__ == "__main__":
    unittest.main()
