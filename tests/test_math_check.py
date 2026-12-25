# -*- coding: utf-8 -*-
"""حساب المعادلات في البحث: بيتعاد حسابه، والغلط بيتصلح أو بيتعلّم عليه.

مش بنشترط مسألة في كل قسم — لو الموضوع محتاج معادلة بتتكتب وتتحل، ولو مش
محتاج مفيش داعي نصنّع واحدة. اللي بنضمنه إن أي عملية مكتوبة تطلع صح.
"""

import re
import unittest

import math_check
from tests.test_acceptance import StubModel, TempDB, engine_with

LATEX_LEFTOVERS = re.compile(r"\$|\\[A-Za-z]+|[{}]")

PROBLEM_PARAGRAPHS = [
    "نص المسألة: اشترى طالب ثلاثة أقلام، سعر القلم أربعة جنيهات، ونريد معرفة التكلفة الكلية.",
    "المعطيات: عدد الأقلام 3، وسعر القلم الواحد 4 جنيهات.",
    "الخطوة الأولى: نضرب عدد الأقلام في سعر القلم، أي 3 × 4 = 12 جنيهًا.",
    "النتيجة: التكلفة الكلية 12 جنيهًا.",
    "التحقق: نقسم الناتج على سعر القلم، أي 12 ÷ 4 = 3، وهي نفس عدد الأقلام في المعطيات.",
]

WRONG_PARAGRAPHS = [
    "نص المسألة: اشترى طالب ثلاثة أقلام، سعر القلم أربعة جنيهات، ونريد معرفة التكلفة الكلية.",
    "المعطيات: عدد الأقلام 3، وسعر القلم الواحد 4 جنيهات.",
    "الخطوة الأولى: نضرب عدد الأقلام في سعر القلم، أي 3 × 4 = 15 جنيهًا.",
    "النتيجة: التكلفة الكلية 15 جنيهًا.",
    "التحقق: نقسم الناتج على سعر القلم، أي 15 ÷ 4 = 3.",
]


class TestArithmeticRecompute(unittest.TestCase):
    def test_correct_statements_pass(self):
        for text in ("3 + 4 = 7", "10 ÷ 2 = 5", "2 × 6 = 12", "9 - 4 = 5",
                     "٥ × ٤ = ٢٠", "3,5 + 1,5 = 5"):
            self.assertEqual(math_check.find_bad_arithmetic(text), [], text)

    def test_wrong_statements_are_caught(self):
        self.assertEqual(math_check.find_bad_arithmetic("3 + 4 = 9"), ["3 + 4 = 9"])
        self.assertEqual(math_check.find_bad_arithmetic("10 ÷ 2 = 6"), ["10 ÷ 2 = 6"])
        self.assertEqual(math_check.find_bad_arithmetic("٥ × ٤ = ٢١"), ["5 × 4 = 21"])

    def test_division_by_zero_is_not_a_false_alarm(self):
        self.assertEqual(math_check.find_bad_arithmetic("5 ÷ 0 = 0"), [])

    def test_dates_and_plain_prose_are_not_equations(self):
        text = "أسس صلاح الدين الدولة الأيوبية سنة 1171 وتوفي سنة 1193."
        self.assertEqual(math_check.find_bad_arithmetic(text), [])
        self.assertEqual(math_check.check_section_text("قسم تاريخي مفيهوش معادلات."), [])

    def test_section_without_maths_is_not_a_problem(self):
        # مفيش شرط وجود معادلة: القسم الأدبي مش ناقص
        self.assertEqual(math_check.check_section_text("المقدمة نص أدبي عن الشعر الجاهلي."), [])


class WorkedMathStub(StubModel):
    """قسم رياضيات فيه معادلة محلولة وحسابها صح."""

    def _rewrite_of(self, sentence):
        return str(sentence)

    def call_json(self, prompt, max_tokens=8192, required_keys=None):
        self.prompts.append(prompt)
        if "اكتب البحث الفردي للطالب رقم" in prompt:
            name = prompt.split("الطالب: ", 1)[1].split(" |", 1)[0].strip()
            return {"student_name": name, "question": "سؤال فرعي",
                    "heading": "عنوان البحث", "role": "دور", "executed_part": "جزء",
                    "paragraphs": list(PROBLEM_PARAGRAPHS)
                                  + [self._words_text("%s %d" % (name, i), 250)
                                     for i in range(4)],
                    "key_points": ["نقطة أولى", "نقطة ثانية"]}
        return super().call_json(prompt, max_tokens, required_keys)


class WrongMathStub(WorkedMathStub):
    """نفس القسم بس الحساب غلط — لازم يتصلح أو يتعلّم عليه."""

    def call_json(self, prompt, max_tokens=8192, required_keys=None):
        self.prompts.append(prompt)
        if "اكتب البحث الفردي للطالب رقم" in prompt:
            name = prompt.split("الطالب: ", 1)[1].split(" |", 1)[0].strip()
            return {"student_name": name, "question": "سؤال فرعي",
                    "heading": "عنوان البحث", "role": "دور", "executed_part": "جزء",
                    "paragraphs": list(WRONG_PARAGRAPHS)
                                  + [self._words_text("%s %d" % (name, i), 250)
                                     for i in range(4)],
                    "key_points": ["نقطة أولى", "نقطة ثانية"]}
        return super().call_json(prompt, max_tokens, required_keys)


def _run(stub):
    return engine_with(stub).generate_project({
        "title": "الذكاء الاصطناعي والرياضيات: حدود التقاطع وآفاق التكامل",
        "subject": "الرياضيات",
        "team": ", ".join(stub.team),
        "mode": "express",
        "output_language": "العربية",
    })


class TestMathRun(TempDB):
    def test_correct_math_passes_the_check(self):
        stub = WorkedMathStub()
        res = _run(stub)
        sections = res.get("individual_research") or []
        self.assertTrue(sections)
        for sec in sections:
            self.assertTrue((sec.get("math_check") or {}).get("ok"), sec.get("math_check"))
        joined = " ".join(
            str(p) for sec in sections for p in (sec.get("paragraphs") or []))
        self.assertIn("3 × 4 = 12", joined)
        self.assertEqual(math_check.find_bad_arithmetic(joined), [])
        self.assertFalse(LATEX_LEFTOVERS.search(joined))

    def test_wrong_math_is_retried_once_then_flagged(self):
        stub = WrongMathStub()
        res = _run(stub)
        sections = res.get("individual_research") or []
        self.assertTrue(sections)
        for sec in sections:
            check = sec.get("math_check") or {}
            self.assertFalse(check.get("ok"))
            self.assertTrue(any("حساب غلط" in issue for issue in check.get("issues") or []))
        # إعادة كتابة واحدة لكل قسم: 4 أقسام × محاولتين
        gens = [p for p in stub.prompts if "اكتب البحث الفردي للطالب رقم" in p]
        self.assertEqual(len(gens), 2 * len(sections))
        self.assertTrue(any("مراجعة حسابية" in w for w in res.get("warnings") or []))


if __name__ == "__main__":
    unittest.main(verbosity=2)
