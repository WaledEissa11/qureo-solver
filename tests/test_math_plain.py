# -*- coding: utf-8 -*-
"""LaTeX في البحث: لازم يتحوّل لنص عادي قبل التصدير، والمتغيرات تفضل موجودة.

البج الحقيقي (تشغيل مباشر، صفحة 4 من الـPDF): المعادلات طلعت `$$( ,) = $$`
و`$${ - }{ - } = $$` — الأرقام فضلت والمتغيرات اللاتينية اتمسحت. السببين:
1) مفيش حاجة بتحوّل LaTeX لنص عادي،
2) text_fix.fix_stray_english كان بيمسح أي كلمة لاتينية مش في القايمة المسموحة،
   والحروف المفردة (x, y) كانت بتتمسح كمان.
"""

import re
import unittest

from tests.test_acceptance import StubModel, TempDB, engine_with
from text_fix import fix_stray_english

LEFTOVERS = re.compile(r"\$|\\[A-Za-z]+|[{}]")
TEXT_KEYS = ("introduction", "conclusion", "practical_application")


class TestPlainMath(unittest.TestCase):
    def setUp(self):
        import math_plain
        self.mp = math_plain

    def test_display_math_becomes_plain_text(self):
        out, changes = self.mp.plain_math("$$(x,y) = x^{2} + y$$")
        self.assertEqual(changes, 1)
        self.assertEqual(out, "(x,y) = x² + y")

    def test_inline_math_keeps_the_variables(self):
        out, _ = self.mp.plain_math("الدالة $f(x) = 2x + 1$ عند $x = 3$")
        self.assertEqual(out, "الدالة f(x) = 2x + 1 عند x = 3")

    def test_fractions_times_and_brackets(self):
        out, _ = self.mp.plain_math(r"\[ \frac{a+b}{2} \times 3 \]")
        self.assertEqual(out, "(a+b)/(2) × 3")
        self.assertFalse(LEFTOVERS.search(out))

    def test_a_fraction_with_a_sqrt_inside_stays_a_fraction(self):
        r"""\frac فيه \sqrt: البسط والمقام كانوا بيلزقوا في بعض.

        البج الحقيقي: \frac{-b \pm \sqrt{b^2-4ac}}{2a} طلعت
        «x = -b ± √(b²-4ac)2a» — يعني ضرب في 2a، وده غلط رياضي.
        """
        out, _ = self.mp.plain_math(r"$$x = \frac{-b \pm \sqrt{b^2-4ac}}{2a}$$")
        self.assertIn("/(2a)", out)
        self.assertEqual(out, "x = (-b ± √(b²-4ac))/(2a)")
        self.assertFalse(LEFTOVERS.search(out))

    def test_display_math_alone_in_its_own_paragraph_is_converted(self):
        """فقرة كلها معادلة: كانت بتتعامل كبلوك كود وتفضل LaTeX.

        وبعدها strip_leftovers كانت تمسح الأوامر وتطلع «x = -b b^2-4ac2a».
        """
        out, n = self.mp.plain_math("$$\n x = \\frac{a}{b}\n$$")
        self.assertEqual(n, 1)
        self.assertEqual(out, "x = (a)/(b)")
        self.assertFalse(LEFTOVERS.search(out))

    def test_code_with_escaped_brackets_is_untouched(self):
        """الكود خط أحمر: \\( و\\[ جوه سطر كود مش معادلات.

        قبل الحماية دي كان تحويل المعادلات الظاهرة بيمسح الـ\\ من جوه الكود:
        r"\\(abc\\)" كان يبقى r"abc"، والـ regex يتكسر من غير ما حد ياخد باله.
        """
        for code in ('```python\npattern = r"\\(abc\\)"\n```',
                     '```python\nx = re.sub(r"\\[(.+?)\\]", "", s)\n```'):
            self.assertEqual(self.mp.plain_math(code), (code, 0), code)

    def test_plain_arabic_is_untouched(self):
        text = "نص عربي عادي بدون أي رياضيات، ومفيهوش أي رموز."
        self.assertEqual(self.mp.plain_math(text), (text, 0))

    def test_leftover_guard_strips_dollars_and_commands(self):
        out, n = self.mp.strip_leftovers(r"قيمة $x$ و\frac{a}{b} والباقي")
        self.assertEqual(n, 7)
        self.assertFalse(LEFTOVERS.search(out))


class TestStrayEnglishKeepsVariables(unittest.TestCase):
    def test_single_letter_variables_survive(self):
        data = {"introduction": "المعادلة x + y = 5 صحيحة في كل الحالات."}
        fix_stray_english(data)
        self.assertIn("x + y = 5", data["introduction"])

    def test_stray_english_filler_is_removed_but_real_words_are_kept(self):
        # الضوضاء (أدوات ربط) بتتشال، والكلمات اللي ليها معنى بتفضل:
        # الحذف الأعمى كان بيمسح أسماء برامج وأجزاء معادلات من نص الطالب.
        data = {"introduction": "النتيجة about the overall جيدة والبحث complete."}
        fix_stray_english(data)
        self.assertNotIn(" about ", data["introduction"])
        self.assertNotIn(" the ", data["introduction"])
        self.assertIn("overall", data["introduction"])
        self.assertIn("complete", data["introduction"])


class TestDocumentConversion(unittest.TestCase):
    def test_every_text_field_loses_its_latex(self):
        import math_plain
        master = {
            "introduction": "النموذج $f(x) = 2x + 1$ يصف العلاقة.",
            "conclusion": r"النتيجة \[\frac{7-1}{2} = 3\] واضحة.",
            "practical_application": "نقيس $x$ عند $x = 3$.",
            "individual_research": [{
                "heading": "عنوان",
                "paragraphs": [r"من المعادلة $y = x^{2}$ نحصل على القيمة."],
                "key_points": [r"$\sqrt{16} = 4$"],
            }],
        }
        changed = math_plain.plain_math_document(master)
        self.assertGreater(changed, 0)
        texts = [master[k] for k in TEXT_KEYS]
        texts += master["individual_research"][0]["paragraphs"]
        texts += master["individual_research"][0]["key_points"]
        for text in texts:
            self.assertFalse(LEFTOVERS.search(text), text)
        self.assertIn("f(x) = 2x + 1", master["introduction"])


class MathStub(StubModel):
    """موديل صناعي بيكتب المعادلات بـLaTeX، زي اللي حصل في التشغيل الحقيقي."""

    def _rewrite_of(self, sentence):
        # إعادة الصياغة في الستَب بترجّع جملة قصيرة واحدة للكل، وده بيقصّ
        # النص ويشيل المعادلات من الفقرات. بنسيبها زي ما هي.
        return str(sentence)

    def _master(self, prompt):
        m = super()._master(prompt)
        m["introduction"] = (
            "النموذج الرياضي للذكاء الاصطناعي يبدأ من دالة الخسارة. "
            "الدالة $L(x,y) = (x - y)^{2}$ تقيس الفرق بين التوقع والقيمة، "
            "وعند $x = 3$ و$y = 1$ تكون القيمة 4. " + self._long("المقدمة", 300))
        m["conclusion"] = (
            r"أفضل قيمة وجدناها عند \[\frac{4}{2} = 2\] وهي أصغر خطأ ممكن. "
            + self._long("الخلاصة", 300))
        return m

    def call_json(self, prompt, max_tokens=8192, required_keys=None):
        if "اكتب البحث الفردي للطالب رقم" in prompt:
            name = prompt.split("الطالب: ", 1)[1].split(" |", 1)[0].strip()
            return {"student_name": name, "question": "سؤال فرعي",
                    "heading": "عنوان البحث", "role": "دور", "executed_part": "جزء",
                    "paragraphs": [
                        r"نبدأ من $f(x) = ax + b$ ونقارن بـ$g(x) = x^{2}$.",
                        r"الفرق بين الدالتين عند $x = 2$ يساوي \[\frac{3}{1} = 3\].",
                        self._long("فقرة عادية", 200),
                    ],
                    "key_points": [r"$\sqrt{9} = 3$", r"$x^{2} \geq 0$"]}
        if "لدينا بحث فردي للطالب" in prompt:
            name = prompt.split("لدينا بحث فردي للطالب ", 1)[1].split(" في مشروع", 1)[0].strip()
            return {"student_name": name, "question": "سؤال فرعي",
                    "heading": "عنوان البحث",
                    "paragraphs": [r"نعيد الصياغة: $h(x) = x + 1$ عند $x = 0$.",
                                   self._long("توسيع", 200)],
                    "key_points": [r"$y = 2x$"]}
        return super().call_json(prompt, max_tokens, required_keys)


class TestMathPaperHasNoLatex(TempDB):
    def test_math_run_has_no_dollar_or_backslash(self):
        res = engine_with(MathStub(team=["وليد"])).generate_project({
            "title": "الذكاء الاصطناعي والرياضيات: حدود التقاطع وآفاق التكامل",
            "subject": "الرياضيات",
            "team": "وليد",
            "mode": "express",
            "output_language": "العربية",
        })
        texts = [res.get(k) or "" for k in TEXT_KEYS]
        for sec in res.get("individual_research") or []:
            texts += [str(p) for p in (sec.get("paragraphs") or [])]
            texts += [str(p) for p in (sec.get("key_points") or [])]
        for text in texts:
            self.assertFalse(LEFTOVERS.search(text), "فضل LaTeX في: %r" % text[:120])
        joined = "\n".join(texts)
        # المتغيرات لازم تفضل موجودة (البج كان بيمسحها)
        self.assertIn("f(x)", joined)
        self.assertIn("x²", joined)


if __name__ == "__main__":
    unittest.main(verbosity=2)
