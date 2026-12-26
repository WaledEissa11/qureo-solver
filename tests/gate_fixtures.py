# -*- coding: utf-8 -*-
"""أوراق حقيقية للاختبارات: واحدة عدّاية وواحدة بتوقع في البوابة.

الورقة بتتبني بـministry_pdf نفسه — يعني الاختبار بيقيس PDF حقيقي مرسوم،
مش نص متزيّف. البناء بيتحسب مرة واحدة لكل عملية.
"""
import copy

_CACHE = {}


def _para(seed, words=95):
    body = ("التحول الرقمي أثر على الهوية اللغوية لدى الشباب في المدن المصرية "
            * 20).split()
    return ("%s " % seed) + " ".join(body[:words]) + "."


def _students():
    out = []
    for i, name in enumerate(["أحمد محمود", "سارة علي", "محمد حسن"], 1):
        out.append({
            "student_name": name,
            "question": "ما أثر التحول الرقمي على الهوية اللغوية؟ (%d)" % i,
            "heading": "المحور %d: أثر التحول الرقمي" % i,
            "paragraphs": [_para("مقدمة المحور %d." % i),
                           _para("تحليل المحور %d." % i),
                           _para("نتيجة المحور %d." % i)],
            "key_points": ["نقطة أولى", "نقطة ثانية", "نقطة ثالثة"],
        })
    return out


def _base():
    return {
        "title": "أثر التحول الرقمي على الهوية اللغوية لدى الشباب",
        "subject": "اللغة العربية",
        "language": "ar",
        "cover": {"team": ["أحمد محمود", "سارة علي", "محمد حسن"],
                  "grade": "الثاني الثانوي", "academic_year": "2026/2027",
                  "executed_part": "الفصل الأول", "role": ""},
        "introduction": _para("مقدمة مشتركة.", 120),
        "individual_research": _students(),
        "practical_application": _para("تطبيق عملي.", 90),
        "conclusion": _para("خلاصة.", 90),
        "references": ["%d. علي، أحمد (2023). الهوية اللغوية في العصر الرقمي. "
                       "https://doi.org/10.1000/xyz%d" % (i, i)
                       for i in range(1, 9)],
        "ai_disclosure": "",
    }


def passing_result():
    """ورقة سليمة: عدّت البوابة بـ0 ملاحظات (اتأكدنا منها بالتشغيل)."""
    return copy.deepcopy(_base())


def failing_result():
    """نفس الورقة بعيبين حقيقيين: قوسين فاضيين، وقسم مراجع فاضي."""
    data = _base()
    data["individual_research"][0]["paragraphs"][0] = \
        "محرر بايثون () بيشتغل كويس على الجهاز."
    data["references"] = []
    return data


def pdf_of(result):
    """(الـPDF بالبايت، مساره في الكاش) — البناء مرة واحدة لكل نتيجة."""
    key = id(result)
    if key not in _CACHE:
        from ministry_pdf import build_ministry_pdf_bytes
        _CACHE[key] = build_ministry_pdf_bytes(result)
    return _CACHE[key]
