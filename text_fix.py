"""text_fix.py — تصليحات نصية حتمية على مخرجات الموديل، من غير ما تلمس المعنى.

1) ترقيم القوايم: الموديل ساعات بيكمّل قايمة ويبدأ الترقيم من 1 تاني، أو بيحط
   رقم على جملة ختامية مش عنصر في القايمة. الدالة دي بتعيد ترقيم عناصر القايمة
   بالترتيب، وبتحوّل السطر اللي بيرجع لـ"1" وسط القايمة لجملة عادية.
"""
import re

_ITEM = re.compile(r"^\s*([0-9٠-٩]{1,3})\s*[\.\)\-]\s+(\S.*)$")

_ARABIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")


def _num(token):
    return int(token.translate(_ARABIC_DIGITS))


def fix_list_numbering(text):
    """يعيد ترقيم أي قايمة مرقّمة بالترتيب، ويحوّل "الرجوع لـ1" لجملة نثرية.

    بيرجّع (النص الجديد، عدد التغييرات).
    """
    if not text:
        return text, 0
    lines = str(text).split("\n")
    out, expected, changes = [], None, 0
    for raw in lines:
        match = _ITEM.match(raw)
        if not match:
            out.append(raw)
            if not raw.strip():
                expected = None
            continue
        number, body = _num(match.group(1)), match.group(2).strip()
        if expected is None:
            expected = 1
        if number == 1 and expected > 2:
            # رقم 1 بعد ما القايمة وصلت 3 أو أكتر = جملة ختامية، مش عنصر جديد
            out.append(body)
            expected = None
            changes += 1
            continue
        new_line = f"{expected}. {body}"
        if new_line != raw.strip():
            changes += 1
        out.append(new_line)
        expected += 1
    return "\n".join(out), changes


def fix_paper_lists(data):
    """يمشي على كل حقول النثر في البحث وبيصلّح ترقيم القوايم جواها."""
    total = 0
    fields = ("introduction", "conclusion", "practical_application")
    for field in fields:
        if data.get(field):
            fixed, n = fix_list_numbering(data[field])
            data[field] = fixed
            total += n
    for sec in data.get("individual_research") or []:
        paras = sec.get("paragraphs") or []
        for idx, para in enumerate(paras):
            fixed, n = fix_list_numbering(para)
            paras[idx] = fixed
            total += n
        sec["paragraphs"] = paras
    return total
