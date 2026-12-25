# -*- coding: utf-8 -*-
"""تستات عيبين اتشافوا في بحث حقيقي:

1. قسم «التطبيق العملي» وصل من الموديل فيه خطوات مرقمة ونقاط وصفوف جدول،
   واتحوّل لكتلة نص واحدة قبل الرسم.
2. كل المراجع في الـPDF كانت «(محتاج مراجعة)» رغم إن الـDOI مسجّل وموجود،
   لأن صفحة الناشر (بنك المعرفة) بترفض الفحص الآلي بـ429 أو بتقطع الاتصال.
"""
import io
import unittest
from unittest import mock

import content_guard
import docx_builder
import reference_verify as rv
import review_pass

STRUCTURED = (
    "العنوان: بناء أداة حساب المتوسط الحسابي\n"
    "1. هتكتب برنامج صغير بلغة بايثون.\n"
    "2. تجربوا مع بعض في البيت.\n"
    "- الفرضية: الطالب يقدر يضيف شرط.\n"
    "- المتغيرات: المستقلة والتابعة والثابتة.\n"
    "| الإدخال الأول | الإدخال الثاني | الإدخال الثالث |\n"
    "| ______ | ______ | ______ |"
)


class TestStructureSurvives(unittest.TestCase):
    def test_guard_keeps_the_line_breaks(self):
        clean, _removed = content_guard.strip_fabricated_sentences(STRUCTURED)
        self.assertEqual(clean.splitlines(), STRUCTURED.splitlines())

    def test_guard_still_removes_a_fabricated_claim_on_its_own_line(self):
        text = STRUCTURED + "\nأظهرت النتائج أن 85% من الطلاب تحسنوا."
        clean, removed = content_guard.strip_fabricated_sentences(text)
        self.assertEqual(removed, 1, clean)
        self.assertNotIn("85%", clean)
        self.assertEqual(clean.splitlines(), STRUCTURED.splitlines())

    def test_citation_pass_keeps_the_line_breaks(self):
        data = {"practical_application": STRUCTURED + "\n(معروف حمزة, 2019) جملة بإحالة.",
                "references": ["معروف حمزة (2020). مرجع حقيقي. القاهرة."]}
        result = review_pass.enforce_citations(data)
        self.assertTrue(result["applied"], result)
        self.assertEqual(str(data["practical_application"]).splitlines(),
                         STRUCTURED.splitlines())

    def test_docx_puts_every_step_in_its_own_paragraph(self):
        import docx
        data = {"language": "العربية", "cover": {}, "introduction": "مقدمة",
                "conclusion": "خلاصة", "practical_application": STRUCTURED,
                "references": [], "individual_research": [], "ai_disclosure": "إقرار"}
        doc = docx.Document(io.BytesIO(docx_builder.build_docx_bytes(data)))
        texts = [p.text.strip() for p in doc.paragraphs]
        for line in STRUCTURED.splitlines():
            self.assertIn(line, texts, "السطر ده اتدمج في فقرة تانية: " + line)


class TestDoiRegistryVerification(unittest.TestCase):
    """الـDOI بيتحقق من السجل الرسمي، مش من صفحة الناشر."""

    REF = ("المطيري وفاء (2023). أثر التفاعل بين نمطي تقديم كائن التعلم الرقمي "
           "والأسلوب المعرفي في بيئات التعلم ثلاثية الأبعاد على تنمية مهارات البرمجة. "
           "مجلة كلية التربية (أسيوط) https://doi.org/10.21608/mfes.2023.241008.1641")
    TITLE = ("أثر التفاعل بين نمطي تقديم كائن التعلم الرقمي والأسلوب المعرفي "
             "في بيئات التعلم ثلاثية الأبعاد على تنمية مهارات البرمجة لدى طالبات "
             "المرحلة الابتدائية")

    def setUp(self):
        rv.reset_cache()
        self.addCleanup(rv.reset_cache)
        self._gap = rv.MIN_GAP
        rv.MIN_GAP = 0.0
        self.addCleanup(setattr, rv, "MIN_GAP", self._gap)

    def test_registered_doi_is_verified_without_touching_the_publisher(self):
        with mock.patch.object(rv, "_crossref_metadata",
                               return_value={"status": "ok", "title": self.TITLE,
                                             "year": "2023"}), \
                mock.patch.object(rv, "_head",
                                  side_effect=AssertionError("مش المفروض يفتح صفحة الناشر")), \
                mock.patch.object(rv, "_get",
                                  side_effect=AssertionError("مش المفروض يفتح صفحة الناشر")):
            res = rv.check_ref(self.REF)
        self.assertEqual(res["status"], "verified", res)
        self.assertIn("مطابق", res["reason"])

    def test_a_blocked_publisher_page_no_longer_hides_a_real_doi(self):
        """429 من بنك المعرفة مش معناه إن المرجع غلط."""
        with mock.patch.object(rv, "_crossref_metadata",
                               return_value={"status": "ok", "title": self.TITLE,
                                             "year": "2023"}), \
                mock.patch.object(rv, "_head",
                                  side_effect=rv.requests.ConnectionError("dropped")):
            res = rv.check_ref(self.REF)
        self.assertEqual(res["status"], "verified", res)

    def test_unknown_doi_is_rejected(self):
        ref = ("مرجع مكذوب (2024). عنوان مش موجود خالص. القاهرة. "
               "https://doi.org/10.21608/fake.2024.999999.9999")
        with mock.patch.object(rv, "_crossref_metadata",
                               return_value={"status": "not_found"}):
            res = rv.check_ref(ref)
        self.assertEqual(res["status"], "unverified", res)
        self.assertIn("مش موجود", res["reason"])

    def test_registered_doi_with_a_different_title_is_rejected(self):
        with mock.patch.object(rv, "_crossref_metadata",
                               return_value={"status": "ok",
                                             "title": "دراسة تانية خالص عن حاجة تانية",
                                             "year": "2023"}):
            res = rv.check_ref(self.REF)
        self.assertEqual(res["status"], "unverified", res)

    def test_registry_offline_falls_back_to_the_page(self):
        page = ("<html><head><title>%s</title></head><body>" % self.TITLE
                + ("<p>%s</p>" % self.TITLE) * 12 + "</body></html>")

        class R:
            status_code = 200
            headers = {"Content-Type": "text/html; charset=utf-8"}
            content = page.encode()
            url = "https://mfes.journals.ekb.eg/article_328322.html"

        with mock.patch.object(rv, "_crossref_metadata", return_value={"status": "error"}), \
                mock.patch.object(rv, "_head", return_value=R()), \
                mock.patch.object(rv, "_get", return_value=R()), \
                mock.patch.object(rv, "_is_public_http_url", return_value=True):
            res = rv.check_ref(self.REF)
        self.assertEqual(res["status"], "verified", res)


if __name__ == "__main__":
    unittest.main(verbosity=2)
