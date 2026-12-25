# -*- coding: utf-8 -*-
"""math_check.py — التحقق من حساب المعادلات في البحث.

مش بنطلب مسألة في كل قسم: لو الموضوع محتاج معادلة بتتكتب وتتحل، ولو مش محتاج
مفيش داعي نصنّع واحدة. اللي بنضمنه إن أي عملية مكتوبة تطلع صح.

    find_bad_arithmetic: بيعيد حساب أي معادلة بسيطة زي «3 + 4 = 7» ويقول لو
        النتيجة غلط.
    check_section_text: مشاكل الحساب في قسم واحد.

الأرقام العربية والهندية بتتحوّل قبل الحساب، والكسور العشرية بفاصلة أو نقطة.
"""
import re

_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")

_NUM = r"\d+(?:[.,]\d+)?"
_OP = r"[+\-×*÷/]"
_EQ_RE = re.compile(r"(%s)\s*(%s)\s*(%s)\s*=\s*(%s)" % (_NUM, _OP, _NUM, _NUM))

def _num(text):
    return float(str(text).replace(",", "."))


def _apply(a, op, b):
    if op == "+":
        return a + b
    if op == "-":
        return a - b
    if op in ("×", "*"):
        return a * b
    if op in ("÷", "/"):
        return None if b == 0 else a / b
    return None


def find_bad_arithmetic(text):
    """كل معادلة حسابية بسيطة في النص نتيجتها غلط."""
    s = str(text or "").translate(_DIGITS)
    bad = []
    for match in _EQ_RE.finditer(s):
        a, op, b, c = match.group(1), match.group(2), match.group(3), match.group(4)
        got = _apply(_num(a), op, _num(b))
        if got is None:
            continue
        want = _num(c)
        if abs(got - want) > 1e-6 * max(1.0, abs(got), abs(want)):
            bad.append(match.group(0))
    return bad


def check_section_text(text):
    """مشاكل الحساب في نص قسم واحد (فاضية = تمام).

    مش بنشترط وجود معادلة: قسم مش محتاج رياضيات مش عيب. العيب إن معادلة
    مكتوبة تطلع نتيجتها غلط.
    """
    bad = find_bad_arithmetic(text)
    if not bad:
        return []
    return ["حساب غلط: " + "، ".join(bad[:3])]


def fix_note(problems):
    """تعليمة بتتضاف للبرومبت لما الحساب يطلع غلط."""
    return (
        "المحاولة السابقة فيها أخطاء حسابية لازم تتصلح في إعادة الكتابة:\n- "
        + "\n- ".join(str(p) for p in problems)
        + "\nأعد حساب كل عملية بنفسك قبل ما تكتبها، ولو المعادلة محتاجة حل "
          "اكتب الخطوات والنتيجة والتحقق بالتعويض العكسي. النتيجة الغلط أسوأ "
          "من عدم وجود معادلة."
    )
