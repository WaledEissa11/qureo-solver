# -*- coding: utf-8 -*-
"""انحدار: بحث فريق من طالب واحد لازم يعدّي الحد الأدنى للكلمات.

البج الحقيقي: هدف الطالب الواحد كان 1300-2000 كلمة، والبرومبت بيطلبهم في
6 فقرات (≈350 كلمة للفقرة). الموديل بيكتب فقرة عادية (~180 كلمة) مهما اتطلب
منه، فالقسم بيخلص ~1000 كلمة والبحث كله تحت 3000.

التست ده بيقلّد الموديل ده: بيحترم عدد الفقرات المطلوب، وبيكتب فقرة عادية.
"""

import re
import unittest

from tests.test_acceptance import StubModel, TempDB, engine_with
import research_engine
from validators import count_total_words


class ParagraphStub(StubModel):
    """موديل صناعي بيحترم عدد الفقرات، وبيكتب فقرة عادية (~230 كلمة).

    الجمل متنوعة عشان فحص الأسلوب (find_ai_patterns) ما يشوفش افتتاحيات
    مكررة ويقصّش النص، فنقيس طول البحث الحقيقي مش أثر إعادة الصياغة.
    """

    PARA_MAX = 230

    _SENTENCES = [
        "في المدارس المصرية تجرب الحصص الرقمية ببطء، والنتيجة تختلف من فصل لآخر بحسب تدريب المعلم.",
        "الطلاب يقرأون أسرع على الشاشة، لكن الفهم يتراجع حين يطول النص وتقل فرص التوقف والمراجعة.",
        "المعلمون لاحظوا فرقاً واضحاً بين من يكتب بيده ومن يكتب على لوحة المفاتيح في سرعة الاسترجاع.",
        "دراسة صغيرة في إحدى المدارس وجدت أن التكرار المتباعد يحسن الاسترجاع بعد أسبوع من الحصة.",
        "الملاحظة الميدانية تحتاج وقتاً أطول من الاستبيان، لكنها تكشف ما لا تظهره الأرقام المختصرة.",
        "التحول الرقمي غيّر شكل الواجب ومصدره، ولم يغيّر جوهر ما نطلبه من الطالب في النهاية.",
        "نتائج الاختبار القصير لا تقيس التفكير العميق، وهي مؤشر أولي يحتاج تفسيراً قبل التعميم.",
        "الفصول التي استخدمت الأدوات الرقمية سجلت حضوراً أعلى في المتوسط، والفرق لم يكن حاسماً.",
        "المناهج القديمة تفترض قارئاً ورقياً، والواقع تجاوز هذا الافتراض قبل أن تعدّل المناهج نفسها.",
        "الأسر تلعب دوراً في تنظيم وقت المراجعة أكثر من أي تطبيق، وهذا ما أغفلته معظم التوصيات.",
        "المنصات التعليمية تتيح متابعة التقدم لحظة بلحظة، لكنها تدفع الطالب إلى مقارنة مستمرة بغيره.",
        "التقييم المستمر أفضل من اختبار واحد، بشرط أن تُصحح الأخطاء فوراً لا بعد أسبوعين.",
        "البحث العلمي في المدرسة يبدأ بسؤال صغير وينتهي بمنهج واضح وأداة محددة وعينة معروفة.",
        "المكتبة المدرسية ما زالت المصدر الأكثر موثوقية في المراجع الأساسية التي لا تتغير بسرعة.",
        "الحصة الواحدة لا تكفي لبناء مهارة، والتكرار المتباعد هو الأجدى في معظم التجارب المدرسية.",
        "التدريب على الكتابة يحسن البنية والترتيب، والقراءة الواسعة تحسن المحتوى وقدرة الطالب على الحجاج.",
        "القياس الدقيق يحتاج أداة ثابتة، وأي أداة جديدة تحتاج تجربة قبل أن يُعتمد عليها في الحكم.",
        "المقارنة بين مجموعتين صغيرتين لا تعطي حكماً قاطعاً، وإن أعطت اتجاهاً يمكن البناء عليه لاحقاً.",
        "التحليل النوعي يفسر الأرقام ويربطها بالسياق، والأرقام وحدها لا تفسر شيئاً خارج سياقها.",
        "المراجع الحديثة تفضل التجارب الطويلة، والوقت المتاح في المدرسة محدود ويحتاج تخطيطاً دقيقاً.",
    ]

    def _words_text(self, seed, n):
        out, i = [], 0
        while len(" ".join(out).split()) < int(n):
            out.append(self._SENTENCES[i % len(self._SENTENCES)])
            i += 1
        return " ".join(out)

    def _plan(self, prompt):
        """(عدد الفقرات، كلمات الفقرة) زي ما البرومبت بيطلبهم.

        الموديل الحقيقي بيكتب فقرة عادية حتى لو اتطلبت منه 350 كلمة، فبنحط
        سقف 230 كلمة للفقرة: بيحترم العدد، ومش بيطوّل الفقرة أكتر من كده.
        """
        m = re.search(r"(\d+)\s*فقرات", prompt)
        n = max(1, min(20, int(m.group(1)) if m else 5))
        m2 = re.search(r"كل فقرة (\d+)-(\d+) كلمة", prompt)
        per = self.PARA_MAX if not m2 else min(self.PARA_MAX, int(m2.group(2)))
        return n, max(80, per)

    def _para(self, seed, words):
        return self._words_text(seed, words)

    def _rewrite_of(self, sentence):
        """إعادة صياغة بنفس الطول تقريبًا.

        الستَب بيرجّع الجملة زي ما هي: إعادة الصياغة بتاعة الموديل الحقيقي
        بتحافظ على الطول تقريبًا، والستَب القديم كان بيرجّع جملة قصيرة واحدة
        للكل فيقصّ النص ويخرّب القياس.
        """
        return str(sentence)

    def call_json(self, prompt, max_tokens=8192, required_keys=None):
        if "اكتب البحث الفردي للطالب رقم" in prompt:
            name = prompt.split("الطالب: ", 1)[1].split(" |", 1)[0].strip()
            n, per = self._plan(prompt)
            return {"student_name": name, "question": "سؤال فرعي",
                    "heading": "عنوان البحث", "role": "دور الطالب",
                    "executed_part": "الجزء المنفذ",
                    "paragraphs": [self._para("%s %d" % (name, i), per) for i in range(n)],
                    "key_points": ["نقطة أولى", "نقطة ثانية"]}
        if "لدينا بحث فردي للطالب" in prompt:
            name = prompt.split("لدينا بحث فردي للطالب ", 1)[1].split(" في مشروع", 1)[0].strip()
            n, per = self._plan(prompt)
            return {"student_name": name, "question": "سؤال فرعي",
                    "heading": "عنوان البحث",
                    "paragraphs": [self._para("توسيع %s %d" % (name, i), per) for i in range(n)],
                    "key_points": ["نقطة موسعة"]}
        return super().call_json(prompt, max_tokens, required_keys)


class TestOneStudentWordFloor(TempDB):
    def test_single_student_paper_clears_the_word_floor(self):
        stub = ParagraphStub(team=["وليد"])
        res = engine_with(stub).generate_project({
            "title": "الذكاء الاصطناعي والرياضيات: حدود التقاطع وآفاق التكامل",
            "subject": "الرياضيات",
            "team": "وليد",
            "mode": "express",
            "output_language": "العربية",
        })
        self.assertEqual(len(res.get("individual_research") or []), 1)
        total = count_total_words(res)
        self.assertGreaterEqual(
            total, research_engine.TARGET_TOTAL_MIN,
            "الورقة النهائية %d كلمة، والحد الأدنى %d"
            % (total, research_engine.TARGET_TOTAL_MIN))


class TestTargetsAndPlans(unittest.TestCase):
    def setUp(self):
        self.engine = research_engine.ResearchEngine.__new__(research_engine.ResearchEngine)

    def test_teams_of_two_to_six_keep_their_targets(self):
        got = [self.engine._per_student_target(n) for n in range(2, 7)]
        self.assertEqual(got, [1000, 667, 580, 580, 580])

    def test_single_target_follows_the_shared_sections(self):
        self.assertEqual(self.engine._per_student_target(1, shared_words=1280),
                         research_engine.TARGET_TOTAL_MIN + research_engine.SINGLE_STUDENT_MARGIN - 1280)
        self.assertEqual(self.engine._per_student_target(1, shared_words=800),
                         research_engine.TARGET_TOTAL_MIN + research_engine.SINGLE_STUDENT_MARGIN - 800)
        # الحدود: مش أقل من الحد الأدنى للطالب، ومش أكبر من السقف
        self.assertEqual(self.engine._per_student_target(1, shared_words=5000),
                         research_engine.MIN_STUDENT_WORDS)
        self.assertEqual(self.engine._per_student_target(1, shared_words=0),
                         research_engine.SINGLE_STUDENT_TARGET_MAX)

    def test_paragraph_plan_is_unchanged_for_teams(self):
        self.assertEqual(self.engine._para_plan(580), (4, 165))
        self.assertEqual(self.engine._para_plan(1000), (6, 186))
        self.assertEqual(self.engine._para_plan(1300), (6, 236))

    def test_paragraph_plan_grows_the_count_for_one_student(self):
        paras, per = self.engine._para_plan(1970, single=True)
        self.assertGreater(paras, 6)
        self.assertLessEqual(paras * (per + 30), 1970 * 1.4)


if __name__ == "__main__":
    unittest.main(verbosity=2)
