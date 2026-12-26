# -*- coding: utf-8 -*-
"""مكان الأقسام في الـPDF: القياس بالرسم، ومفيش صفحة فيها سطرين.

الورقة هنا بنفس شكل ورقة واليد: مقدمة، أربع أبحاث فردية (كل واحدة صفحتها)،
تطبيق عملي، خلاصة، مراجع. الأقسام مضبوطة عشان قسم منها يعدّي الصفحة
بسطرين — وده اللي كان بيسيب صفحة فيها سطرين أو تلاتة في نسخة قديمة.
"""
import re
import unittest

import pdf_builder

SENT = ("التحول الرقمي غيّر طريقة تعلم الطلاب وأدواتهم في البحث، "
        "ولاحظنا فرق واضح في السرعة والفهم عند استخدام الأدوات الرقمية.")


def _paper(per_student=10, intro=10, practical=18, concl=10, refs=6):
    students = []
    for i, name in enumerate(["وليد عيسى", "محمد أحمد", "سارة علي", "عمر حسن"], 1):
        students.append({
            "student_name": name,
            "question": "كيف أثر التحول الرقمي في تطوير مهارات البرمجة لدى الطلاب؟",
            "role": "البحث والتنفيذ",
            "executed_part": "الجزء " + str(i),
            "heading": "أثر التحول الرقمي في تطوير مهارات البرمجة",
            "paragraphs": [SENT] * per_student,
            "key_points": ["نقطة أولى", "نقطة ثانية", "نقطة ثالثة"],
            "word_count": 260,
        })
    return {
        "cover": {"team": ["وليد عيسى", "محمد أحمد", "سارة علي", "عمر حسن"],
                  "grade": "الثالث الثانوي", "school": "مدرسة", "teacher": "مدرس",
                  "academic_year": "2026"},
        "subject": "الحاسب الآلي",
        "title": "أثر التحول الرقمي في تطوير مهارات البرمجة لدى الطلاب",
        "index": ["المقدمة", "البحث الفردي 1", "البحث الفردي 2", "التطبيق العملي",
                  "الخلاصة", "المراجع"],
        "introduction": "\n".join([SENT] * intro),
        "individual_research": students,
        "practical_application": "\n".join([SENT] * practical),
        "conclusion": "\n".join([SENT] * concl),
        "references": ["مرجع رقم %d. مجلة التربية. https://doi.org/10.21608/x.%d" % (i, i)
                       for i in range(1, refs + 1)],
        "ai_disclosure": "تم استخدام أدوات الذكاء الاصطناعي في تنظيم الأفكار.",
    }


def _build(data):
    """بيبيع الورقة ويرجّع (الصفحات، سطور كل صفحة، أقل ارتفاع سطر)."""
    counts, heights, main = {}, [], {}

    orig_init = pdf_builder._PDF.__init__
    orig_multi = pdf_builder._PDF.multi_cell

    def init(self, *a, **k):
        orig_init(self, *a, **k)
        main.setdefault("pdf", self)

    def multi(self, *a, **k):
        if self is main.get("pdf"):
            page = self.page_no()
            counts[page] = counts.get(page, 0) + 1
            h = k.get("h")
            if h is None and len(a) > 1:
                h = a[1]
            heights.append(float(h or 0))
        return orig_multi(self, *a, **k)

    pdf_builder._PDF.__init__ = init
    pdf_builder._PDF.multi_cell = multi
    try:
        raw = pdf_builder.build_pdf_bytes(data)
    finally:
        pdf_builder._PDF.__init__ = orig_init
        pdf_builder._PDF.multi_cell = orig_multi

    pages = len(re.findall(rb"/Type\s*/Page(?![s])", raw))
    lines = [counts.get(p, 0) for p in range(1, pages + 1)]
    return pages, lines, (min(heights) if heights else 0.0)


class TestSectionLayout(unittest.TestCase):

    def test_no_page_is_left_with_a_stray_tail(self):
        """قسم بيعدّي الصفحة بسطرين لازم يتضغط، مش يسيب صفحة فيها سطرين."""
        pages, lines, _min_h = _build(_paper())
        self.assertEqual(pages, 10, lines)
        # الغلاف والفهرس صفحات ثابتة (7 سطور)، والباقي لازم يكون فيه محتوى معقول
        self.assertEqual(lines[1], 7, lines)
        self.assertGreaterEqual(min(lines[2:]), 8, lines)

    def test_the_squeeze_never_goes_below_the_floor(self):
        """الضغط بيقلل ارتفاع السطر بس، ومابينزلش تحت الأرضية."""
        _pages, _lines, min_h = _build(_paper())
        self.assertGreaterEqual(round(min_h, 2), 4.7)

    def test_a_much_longer_section_still_renders(self):
        """قسم أطول من الضغط المسموح بيفضل يكمل على الصفحة اللي بعدها."""
        pages, lines, _min_h = _build(_paper(per_student=22, intro=14,
                                             practical=26, concl=16, refs=8))
        self.assertGreater(pages, 10, lines)
        self.assertGreaterEqual(min(lines[2:]), 8, lines)


if __name__ == "__main__":
    unittest.main()
