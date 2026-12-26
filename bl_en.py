# -*- coding: utf-8 -*-
"""bl_en.py — الغلاف والفهرس بالإنجليزي في البحث الإنجليزي.
شغّله من جوه فولدر المشروع:  python3 bl_en.py

المشكلة اللي شفتها في بحث إنجليزي حقيقي على موقعك:
  الغلاف فيه "الصف الثاني الثانوي - نظام البكالوريا" بالعربي،
  والفهرس كله عناوين عربية، وسطر إقرار الذكاء الاصطناعي عربي.

الملف ده بيخلي المحرك، لما اللغة إنجليزي، يطلب السطور دي إنجليزي.
العربي زي ما هو بالحرف.
"""
import ast, io, os, shutil, sys, time

REPO = os.getcwd()
STAMP = time.strftime("%Y%m%d-%H%M%S")
ENG = os.path.join(REPO, "research_engine.py")
results = []


def note(tag, state, msg=""):
    mark = {"ok": "تم", "skip": "متطبق قبل كده", "miss": "!!"}[state]
    print("  [%s] %s%s" % (tag, mark, (" — " + msg) if msg else ""))
    results.append(state)


BLOCK = '''        _is_en = str(lang or "").strip().lower().startswith("en")
        _ministry_line = ("Ministry of Education and Technical Education" if _is_en
                          else "وزارة التربية والتعليم والتعليم الفني")
        _grade_line = ("Grade 11 - Baccalaureate System" if _is_en else grade)
        _ai_line = ("AI tools were used as an assistant for research, organisation and drafting, "
                    "in line with Ministry of Education guidelines. The student is responsible "
                    "for reviewing all content, data and references before submission."
                    if _is_en else
                    "تم استخدام أدوات الذكاء الاصطناعي كمساعد في البحث والتنظيم والصياغة وفق ضوابط "
                    "وزارة التربية والتعليم. الطالب مسؤول عن مراجعة كل المحتوى والبيانات والمراجع "
                    "والتأكد من صحتها قبل التسليم.")
        _index_json = json.dumps(
            ["Cover", "Table of Contents", "Introduction", "Individual Research",
             "Practical Application", "Conclusion and Recommendations",
             "References and AI Disclosure"] if _is_en else
            ["الغلاف", "الفهرس", "المقدمة المشتركة", "الأبحاث الفردية للطلاب",
             "التطبيق العملي", "الخلاصة والنتائج والتوصيات",
             "المراجع وإقرار الذكاء الاصطناعي"], ensure_ascii=False)
'''


def patch(old, new, tag):
    src = io.open(ENG, encoding="utf-8").read()
    if new in src:
        return note(tag, "skip")
    if old not in src:
        return note(tag, "miss", "ملقيتش السطر")
    src = src.replace(old, new, 1)
    try:
        ast.parse(src)
    except SyntaxError as e:
        return note(tag, "miss", "خطأ syntax: %s" % e)
    shutil.copy(ENG, ENG + ".bak-" + STAMP)
    io.open(ENG, "w", encoding="utf-8").write(src)
    note(tag, "ok")


ANCHOR = '        master_prompt = f"""'
patch(ANCHOR, BLOCK + ANCHOR, "المحرك/تعريف")

patch('"ministry":"وزارة التربية والتعليم والتعليم الفني"',
      '"ministry":"{_ministry_line}"', "المحرك/سطر الوزارة")

patch('"grade":"{grade}"', '"grade":"{_grade_line}"', "المحرك/سطر الصف")

patch('"index":["الغلاف","الفهرس","المقدمة المشتركة","الأبحاث الفردية للطلاب","التطبيق العملي","الخلاصة والنتائج والتوصيات","المراجع وإقرار الذكاء الاصطناعي"]',
      '"index":{_index_json}', "المحرك/الفهرس")

patch('"ai_disclosure":"تم استخدام أدوات الذكاء الاصطناعي كمساعد في البحث والتنظيم والصياغة وفق ضوابط وزارة التربية والتعليم. الطالب مسؤول عن مراجعة كل المحتوى والبيانات والمراجع والتأكد من صحتها قبل التسليم."',
      '"ai_disclosure":"{_ai_line}"', "المحرك/إقرار الذكاء الاصطناعي")

miss = results.count("miss")
print()
if miss:
    print("فيه %d خطوة ما اتعملتش — ابعتهولي المخرجات." % miss)
print("اعمل restart: bash ~/fix.sh")
print("بعدها اعمل بحث إنجليزي جديد: الغلاف والفهرس لازم يطلعوا إنجليزي بالكامل.")
sys.exit(1 if miss else 0)
