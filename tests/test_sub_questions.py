# -*- coding: utf-8 -*-
"""الأسئلة الفرعية بتتولد من عنوان البحث، والقايمة الثابتة احتياطي بس.

قبل كده، أي طلب من غير أسئلة فرعية (زي طلب بوت الطلبات) كان بياخد أسئلة
جاهزة سياسية/اقتصادية، فبحث الحاسب الآلي كان بيطلع فيه قسم عن الدبلوماسية.
"""
import unittest

import research_engine
import tests.test_acceptance as acc

DATA = {
    "title": "أثر التحول الرقمي في تطوير مهارات البرمجة لدى الطلاب",
    "subject": "الحاسب الآلي",
    "team": ", ".join(acc.TEAM4),
    "mode": "express",
    "output_language": "العربية",
}

ASKED = "أسئلة فرعية مختلفة، سؤال واحد لكل طالب"

QUESTIONS = [
    "كيف أثرت أدوات البرمجة الرقمية في طريقة تعلم الطلاب كتابة الشيفرة؟",
    "ما الفرق بين تعلم البرمجة على محرر تقليدي وبيئة تطوير متكاملة؟",
    "ما أثر التصحيح الآلي للأخطاء في سرعة إنجاز مشروع برمجي مدرسي؟",
    "كيف يمكن قياس تحسن مهارات البرمجة عند الطالب بعد استخدام الأدوات الرقمية؟",
]


class _AskingStub(acc.StubModel):
    """موديل بيرد على سؤال الأسئلة الفرعية بقايمة، وعلى الباقي زي الوهمي."""

    def __init__(self, questions=None, boom=False, *a, **k):
        super().__init__(*a, **k)
        self.questions = list(QUESTIONS if questions is None else questions)
        self.boom = boom
        self.asked = []

    def call_json(self, prompt, max_tokens=8192, required_keys=None):
        if ASKED in prompt:
            self.asked.append(prompt)
            if self.boom:
                raise RuntimeError("الموديل وقع")
            return {"questions": self.questions}
        return super().call_json(prompt, max_tokens, required_keys)


class TestSubQuestions(unittest.TestCase):

    def test_the_questions_come_from_the_title(self):
        stub = _AskingStub()
        engine = acc.engine_with(stub)
        seen = {}
        engine.generate_project(dict(DATA),
                                checkpoint_cb=lambda st: seen.update(
                                    {"questions": st.get("questions")}))
        self.assertEqual(len(stub.asked), 1, "لازم نداء واحد للأسئلة")
        self.assertIn(DATA["title"], stub.asked[0])
        self.assertIn("الحاسب الآلي", stub.asked[0])
        self.assertEqual(seen["questions"], QUESTIONS[:len(acc.TEAM4)])

    def test_every_section_is_asked_with_its_own_question(self):
        """السؤال بيروح للموديل جوه نداء القسم — مش قايمة جاهزة."""
        stub = _AskingStub()
        acc.engine_with(stub).generate_project(dict(DATA))
        section_prompts = [p for p in stub.prompts if "اكتب البحث الفردي للطالب رقم" in p]
        self.assertEqual(len(section_prompts), len(acc.TEAM4))
        for prompt, question in zip(section_prompts, QUESTIONS):
            self.assertIn(question, prompt)

    def test_the_fixed_list_is_only_the_fallback(self):
        stub = _AskingStub(boom=True)
        seen = {}
        res = acc.engine_with(stub).generate_project(
            dict(DATA), checkpoint_cb=lambda st: seen.update({"questions": st.get("questions")}))
        self.assertEqual(len(seen["questions"]), len(acc.TEAM4))
        self.assertEqual(seen["questions"][0], research_engine._ANGLES_FALLBACK[0])
        self.assertEqual(len(res.get("individual_research") or []), len(acc.TEAM4),
                         "الورقة بتتولد عادي رغم وقوع النداء")

    def test_an_empty_answer_falls_back_too(self):
        stub = _AskingStub(questions=[])
        seen = {}
        acc.engine_with(stub).generate_project(
            dict(DATA), checkpoint_cb=lambda st: seen.update({"questions": st.get("questions")}))
        self.assertEqual(seen["questions"][0], research_engine._ANGLES_FALLBACK[0])

    def test_written_sub_questions_win_over_the_model(self):
        stub = _AskingStub()
        data = dict(DATA, sub_questions="سؤال مكتوب بخط اليد عن البرمجة؟")
        seen = {}
        acc.engine_with(stub).generate_project(
            data, checkpoint_cb=lambda st: seen.update({"questions": st.get("questions")}))
        self.assertEqual(stub.asked, [], "لو الطالب كتب أسئلته مش بنسأل الموديل")
        self.assertEqual(seen["questions"][0], "سؤال مكتوب بخط اليد عن البرمجة؟")


class TestCoverMatchesTheTask(unittest.TestCase):
    """الغلاف بياخد المادة والعنوان والفريق من المهمة، مش من الموديل."""

    def test_the_cover_is_forced_to_the_task_values(self):
        # الموديل الوهمي بيرجّع مادة وتايتل وفريق مختلفين عن الطلب
        stub = acc.StubModel(team=["اسم من الموديل"])
        res = acc.engine_with(stub).generate_project(dict(DATA))
        cover = res.get("cover") or {}
        self.assertEqual(cover.get("subject"), DATA["subject"])
        self.assertEqual(cover.get("title"), DATA["title"])
        self.assertEqual(cover.get("team"), list(acc.TEAM4))

    def test_a_missing_cover_is_created(self):
        class NoCover(acc.StubModel):
            def _master(self, prompt):
                out = super()._master(prompt)
                out.pop("cover", None)
                return out

        res = acc.engine_with(NoCover()).generate_project(dict(DATA))
        cover = res.get("cover") or {}
        self.assertEqual(cover.get("subject"), DATA["subject"])
        self.assertEqual(cover.get("title"), DATA["title"])
        self.assertEqual(cover.get("team"), list(acc.TEAM4))


if __name__ == "__main__":
    unittest.main()
