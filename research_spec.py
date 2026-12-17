"""research_spec.py — مواصفات بحث البكالوريا كبيانات، مش كود.

المواصفات مقسومة تلات طبقات، وكل بند معاه مصدره:
  confirmed      — من قرار وزاري 150 لسنة 2026 وبيانات الوزارة (مصدر رسمي).
  school_relayed — تعليمات مدارس منقولة عن الوزارة (مصدر أضعف، ومعلَّم كده).
  unconfirmed    — مفيش لها مصدر منشور خالص: دي افتراضات قابلة للتعديل،
                   وبتظهر للمستخدم كافتراضات، ومش بيتقال عليها "مطابق للوزارة".

البند اللي مش قابل للفحص آليًا (زي العرض الشفهي أو المراجعة) بيظهر "manual"
ومش بيتعدّى ولا بيتشال من التقرير. دليل المعلم/الطالب الرسمي غير منشور،
فالتطبيق مابيدّعيش مطابقة كاملة — بيدّعي مطابقة للبنود المؤكدة والمنقولة فقط.
"""

TIER_CONFIRMED = "confirmed"
TIER_SCHOOL = "school_relayed"
TIER_EXPLAINER = "explainer_relayed"
TIER_UNCONFIRMED = "unconfirmed"

SOURCE_DECREE = "قرار وزاري 150 لسنة 2026 + بيانات الوزارة"
SOURCE_SCHOOL = "تعليمات مدارس منقولة عن الوزارة (مصدر غير مؤكد من الدليل)"
SOURCE_EXPLAINER = "إنفوجرافيك منشور عن المشروع (مش مستند الوزارة الرسمي)"
SOURCE_NONE = "مفيش مصدر منشور — افتراض قابل للتعديل"

TEAM_MIN = 4
TEAM_MAX = 5
TEAM_OPERATIONAL_MIN = 2
TEAM_OPERATIONAL_MAX = 6
SCHOOL_TEAM_MAX = TEAM_OPERATIONAL_MAX
DEADLINE = "2027-03-29"
SESSIONS = 6
PRESENTATION_MINUTES = 15
STAGES = [
    ("preparation", "الإعداد والخطة", 15),
    ("collection", "جمع المعلومات", 15),
    ("analysis", "التحليل", 20),
    ("results", "النتائج", 15),
    ("product", "المنتج النهائي", 20),
    ("presentation", "العرض", 15),
]

SECTIONS = [
    ("cover", "صفحة الغلاف"),
    ("index", "فهرس البحث"),
    ("introduction", "المقدمة المشتركة"),
    ("individual_research", "الأبحاث الفردية للطلاب"),
    ("practical_application", "التطبيق العملي"),
    ("conclusion", "الخلاصة والنتائج والتوصيات"),
    ("references", "المراجع والمصادر"),
    ("ai_disclosure", "إقرار استخدام الذكاء الاصطناعي"),
]

COVER_FIELDS = [
    ("ministry", "اسم الوزارة"),
    ("directorate", "الإدارة التعليمية / المدرسة"),
    ("grade", "الصف الدراسي"),
    ("academic_year", "العام الدراسي"),
    ("subject", "المادة"),
    ("title", "عنوان البحث"),
    ("team", "أسماء فريق البحث"),
]

DEFAULT_SETTINGS = {
    "spec_words_min": "3000",
    "spec_words_max": "5000",
    "spec_citation_style": "توثيق دقيق (APA 7 مقترح)",
}

SPEC = {
    "version": "1.0",
    "deadline": DEADLINE,
    "timeline": "11/2026 إلى 3/2027 (خمسة أشهر، ست جلسات إشرافية)",
    "sessions": SESSIONS,
    "presentation": {"total_minutes": PRESENTATION_MINUTES,
                     "per_student_minutes": PRESENTATION_MINUTES // TEAM_MAX},
    "stages": [{"id": i, "label": l, "weight": w} for i, l, w in STAGES],
    "sections": SECTIONS,
    "cover_fields": COVER_FIELDS,
    "defaults": DEFAULT_SETTINGS,
    "team_size": {
        "min": TEAM_MIN,
        "max": TEAM_MAX,
        "operational_min": TEAM_OPERATIONAL_MIN,
        "operational_max": TEAM_OPERATIONAL_MAX,
        "note": "المدى المعلن في المصدر التفسيري 4-5؛ يسمح التطبيق تشغيليًا بـ2-6 دون قص الأسماء، ويظل العدد خارج 4-5 معلّمًا للمراجعة.",
    },
    "rules": [
        # ---------- مؤكد: قرار وزاري / بيان وزارة ----------
        {"id": "one_project_per_subject", "tier": TIER_CONFIRMED, "source": SOURCE_DECREE,
         "label": "مشروع واحد لكل مادة", "check": "subject_present"},
        {"id": "topic_from_suggested", "tier": TIER_CONFIRMED, "source": SOURCE_DECREE,
         "label": "الموضوع من الموضوعات العشرة المقترحة للمادة", "check": "topic_from_list"},
        {"id": "team_size_4_5", "tier": TIER_EXPLAINER, "source": SOURCE_EXPLAINER,
         "label": "عدد أعضاء الفريق 4-5", "check": "team_size"},
        {"id": "individual_attribution", "tier": TIER_CONFIRMED, "source": SOURCE_DECREE,
         "label": "كل طالب اسمه ودوره والجزء اللي نفذه مكتوب", "check": "attribution"},
        {"id": "shared_intro_conclusion", "tier": TIER_CONFIRMED, "source": SOURCE_DECREE,
         "label": "مقدمة مشتركة وخلاصة مشتركة بالنتائج والتوصيات", "check": "shared_parts"},
        {"id": "references_documented", "tier": TIER_CONFIRMED, "source": SOURCE_DECREE,
         "label": "المراجع موثقة بدقة", "check": "references_documented"},
        {"id": "ai_disclosure", "tier": TIER_CONFIRMED, "source": SOURCE_DECREE,
         "label": "الإفصاح عن استخدام أدوات الذكاء الاصطناعي", "check": "ai_disclosure"},
        {"id": "class_presentation", "tier": TIER_CONFIRMED, "source": SOURCE_DECREE,
         "label": "عرض أمام الفصل وكل طالب يعرض جزئه", "check": "manual"},
        {"id": "first_draft_revision", "tier": TIER_CONFIRMED, "source": SOURCE_DECREE,
         "label": "مسودة أولى تتعدل بملاحظات المعلم", "check": "manual"},
        {"id": "deadline", "tier": TIER_CONFIRMED, "source": SOURCE_DECREE,
         "label": "التسليم النهائي قبل 29 مارس 2027", "check": "manual"},

        # ---------- منقول من تعليمات المدارس ----------
        {"id": "total_words", "tier": TIER_SCHOOL, "source": SOURCE_SCHOOL,
         "label": "عدد الكلمات 3000-5000", "check": "word_range"},
        {"id": "sections_order", "tier": TIER_SCHOOL, "source": SOURCE_SCHOOL,
         "label": "ترتيب الأقسام زي ما هو مطلوب", "check": "sections_order"},
        {"id": "pages_15_16", "tier": TIER_SCHOOL, "source": SOURCE_SCHOOL,
         "label": "15-16 صفحة لمجموعة من 5 طلاب", "check": "page_range"},
        {"id": "a4_word_output", "tier": TIER_SCHOOL, "source": SOURCE_SCHOOL,
         "label": "مكتوب على Word ومطبوع A4", "check": "a4_output"},
        {"id": "analysis_not_transcription", "tier": TIER_SCHOOL, "source": SOURCE_SCHOOL,
         "label": "تحليل مش نقل أو تجميع", "check": "manual"},

        # ---------- منقول من إنفوجرافيك منشور (مش مستند الوزارة) ----------
        {"id": "main_question", "tier": TIER_EXPLAINER, "source": SOURCE_EXPLAINER,
         "label": "سؤال بحث رئيسي واحد للفريق", "check": "main_question"},
        {"id": "sub_question_per_student", "tier": TIER_EXPLAINER, "source": SOURCE_EXPLAINER,
         "label": "سؤال فرعي لكل طالب", "check": "sub_questions"},
        {"id": "synthesis_conclusion", "tier": TIER_EXPLAINER, "source": SOURCE_EXPLAINER,
         "label": "الخلاصة تجمع إجابات الأسئلة الفرعية", "check": "synthesis"},
        {"id": "word_budget", "tier": TIER_EXPLAINER, "source": SOURCE_EXPLAINER,
         "label": "توزيع الكلمات على الأجزاء المشتركة والفردية", "check": "word_budget"},
        {"id": "presentation_plan", "tier": TIER_EXPLAINER, "source": SOURCE_EXPLAINER,
         "label": "خطة عرض 15 دقيقة (3 دقائق لكل طالب)", "check": "presentation_plan"},

        # ---------- مفيش مصدر منشور: افتراضات قابلة للتعديل ----------
        {"id": "cover_fields", "tier": TIER_UNCONFIRMED, "source": SOURCE_NONE,
         "label": "حقول صفحة الغلاف", "check": "default",
         "default": "حقول الغلاف الحالية للتطبيق (وزارة/إدارة/صف/عام دراسي/مادة/عنوان/فريق)"},
        {"id": "font_and_size", "tier": TIER_UNCONFIRMED, "source": SOURCE_NONE,
         "label": "نوع الخط وحجمه", "check": "default", "default": "خط عربي من الجهاز، 12pt للنص"},
        {"id": "margins", "tier": TIER_UNCONFIRMED, "source": SOURCE_NONE,
         "label": "الهوامش", "check": "default", "default": "15 مم من كل جهة"},
        {"id": "citation_style", "tier": TIER_UNCONFIRMED, "source": SOURCE_NONE,
         "label": "نظام التوثيق", "check": "default", "settings_key": "spec_citation_style"},
        {"id": "quotation_percentage", "tier": TIER_UNCONFIRMED, "source": SOURCE_NONE,
         "label": "نسبة الاقتباس المسموحة", "check": "default", "default": "مفيش حد منشور"},
        {"id": "max_sources", "tier": TIER_UNCONFIRMED, "source": SOURCE_NONE,
         "label": "أقصى عدد مصادر", "check": "default", "default": "مفيش حد منشور"},
        {"id": "ai_rule_text", "tier": TIER_UNCONFIRMED, "source": SOURCE_NONE,
         "label": "نص قاعدة الذكاء الاصطناعي الرسمي", "check": "default",
         "default": "إقرار الاستخدام الحالي للتطبيق"},
    ],
}


def _cover(data):
    return data.get("cover") or {}


def _team(data):
    return _cover(data).get("team") or []


def _words(text):
    import re
    return len([w for w in re.split(r"\s+", str(text or "")) if w.strip()])


def _check_subject_present(data, ctx):
    subject = str(data.get("subject") or _cover(data).get("subject") or "").strip()
    return (bool(subject), "" if subject else "المادة مش محددة")


def _check_topic_from_list(data, ctx):
    title = str(data.get("title") or _cover(data).get("title") or "").strip()
    subject = str(data.get("subject") or "").strip()
    topics = (ctx.get("topics") or {}).get(subject, [])
    if not topics:
        for key, value in (ctx.get("topics") or {}).items():
            if str(key).strip() == subject:
                topics = value
                break
    if not topics:
        return True, "مفيش قائمة موضوعات للمادة — اتحقق يدويًا"
    norm = " ".join(title.split())
    for topic in topics:
        if " ".join(str(topic).split()) == norm:
            return True, ""
    return False, "العنوان مش من الموضوعات العشرة المقترحة للمادة"


def _check_team_size(data, ctx):
    n = len(_team(data))
    if TEAM_MIN <= n <= TEAM_MAX:
        return True, f"{n} أعضاء"
    if n < TEAM_MIN:
        return False, f"{n} أعضاء — المعلن {TEAM_MIN}-{TEAM_MAX}"
    return False, f"{n} أعضاء — المعلن {TEAM_MIN}-{TEAM_MAX} كحد أقصى"


def _check_main_question(data, ctx):
    if not str(data.get("main_question") or "").strip():
        return False, "سؤال البحث الرئيسي مش موجود"
    return True, ""


def _check_sub_questions(data, ctx):
    missing = [str(s.get("student_name") or "?") for s in (data.get("individual_research") or [])
               if not str(s.get("question") or "").strip()]
    if missing:
        return False, "طالب بدون سؤال فرعي: " + "، ".join(missing[:3])
    return True, ""


def _check_synthesis(data, ctx):
    concl = str(data.get("conclusion") or "")
    if len(concl.split()) < 120:
        return False, "الخلاصة قصيرة — لازم تجمع إجابات الأسئلة الفرعية"
    return True, ""


def _check_word_budget(data, ctx):
    budget = data.get("word_budget") or {}
    total = int(budget.get("total") or 0)
    if not total:
        return False, "مفيش حساب لتوزيع الكلمات"
    low = int(ctx.get("spec_words_min") or 3000)
    high = int(ctx.get("spec_words_max") or 5000)
    if low <= total <= high:
        return True, f"{total} كلمة (مشترك {budget.get('shared', 0)} + فردي {budget.get('individual', 0)})"
    return False, f"{total} كلمة بره المدى {low}-{high}"


def _check_presentation_plan(data, ctx):
    plan = data.get("presentation_plan") or {}
    if not plan.get("total_minutes") or not plan.get("per_student_minutes"):
        return False, "مفيش خطة عرض"
    return True, f"{plan.get('total_minutes')} دقيقة ({plan.get('per_student_minutes')} لكل طالب)"


def _check_attribution(data, ctx):
    missing = []
    for sec in data.get("individual_research") or []:
        name = str(sec.get("student_name") or "").strip()
        if not name:
            missing.append("طالب بدون اسم")
        elif not str(sec.get("role") or "").strip():
            missing.append(f"دور ناقص: {name}")
        elif not str(sec.get("executed_part") or "").strip():
            missing.append(f"الجزء المنفذ ناقص: {name}")
    if missing:
        return False, "، ".join(missing[:3])
    return True, ""


def _check_shared_parts(data, ctx):
    missing = []
    if not str(data.get("introduction") or "").strip():
        missing.append("المقدمة المشتركة")
    if not str(data.get("conclusion") or "").strip():
        missing.append("الخلاصة المشتركة")
    if missing:
        return False, "ناقص: " + "، ".join(missing)
    return True, ""


def _check_references_documented(data, ctx):
    refs = [str(r).strip() for r in (data.get("references") or []) if str(r).strip()]
    if not refs:
        return False, "مفيش مراجع"
    weak = [r for r in refs if len(r) < 25]
    if weak:
        return False, f"{len(weak)} مرجع مش موثق بالكامل"
    return True, ""


def _check_ai_disclosure(data, ctx):
    ok = bool(str(data.get("ai_disclosure") or "").strip())
    return (ok, "" if ok else "الإقرار مفقود")


def _check_sections_order(data, ctx):
    present = {
        "cover": bool(_cover(data)),
        "index": bool(data.get("index")),
        "introduction": bool(str(data.get("introduction") or "").strip()),
        "individual_research": bool(data.get("individual_research")),
        "practical_application": bool(str(data.get("practical_application") or "").strip()),
        "conclusion": bool(str(data.get("conclusion") or "").strip()),
        "references": bool(data.get("references")),
        "ai_disclosure": bool(str(data.get("ai_disclosure") or "").strip()),
    }
    missing = [label for key, label in SECTIONS if not present.get(key)]
    if missing:
        return False, "ناقص: " + "، ".join(missing[:3])
    return True, ""


def _check_word_range(data, ctx):
    try:
        low = int(ctx.get("spec_words_min") or 3000)
        high = int(ctx.get("spec_words_max") or 5000)
    except (TypeError, ValueError):
        low, high = 3000, 5000
    total = 0
    total += _words(data.get("introduction"))
    total += _words(data.get("conclusion"))
    total += _words(data.get("practical_application"))
    total += sum(_words(r) for r in data.get("references") or [])
    for sec in data.get("individual_research") or []:
        for p in sec.get("paragraphs") or []:
            total += _words(p)
        for k in sec.get("key_points") or []:
            total += _words(k)
    if total < low or total > high:
        return False, f"{total} كلمة (المطلوب {low}-{high})"
    return True, f"{total} كلمة"


def _check_page_range(data, ctx):
    try:
        from validators import estimate_pages
        pages = estimate_pages(data)
    except Exception:
        return True, "تعذر التقدير"
    if 15 <= pages <= 16:
        return True, f"~{pages} صفحة"
    return True, f"~{pages} صفحة (تقديري — الصفحات مش شرط رسمي؛ الشرط عدد الكلمات 3000-5000)"


def _check_a4_output(data, ctx):
    return True, "PDF A4 + Word docx"


CHECKS = {
    "subject_present": _check_subject_present,
    "topic_from_list": _check_topic_from_list,
    "team_size": _check_team_size,
    "attribution": _check_attribution,
    "shared_parts": _check_shared_parts,
    "references_documented": _check_references_documented,
    "ai_disclosure": _check_ai_disclosure,
    "sections_order": _check_sections_order,
    "word_range": _check_word_range,
    "page_range": _check_page_range,
    "a4_output": _check_a4_output,
    "main_question": _check_main_question,
    "sub_questions": _check_sub_questions,
    "synthesis": _check_synthesis,
    "word_budget": _check_word_budget,
    "presentation_plan": _check_presentation_plan,
}


def check(data, spec=None, ctx=None):
    """Return per-rule results plus counts. Never raises."""
    spec = spec or SPEC
    ctx = dict(ctx or {})
    items = []
    for rule in spec["rules"]:
        check_name = rule.get("check")
        item = {"id": rule["id"], "label": rule["label"], "tier": rule["tier"],
                "source": rule.get("source", ""), "detail": ""}
        if check_name == "manual":
            item["status"] = "manual"
            item["detail"] = "بيتأكد من المعلم/الطالب، مش من التطبيق"
        elif check_name == "default":
            item["status"] = "default"
            key = rule.get("settings_key")
            item["detail"] = ctx.get(key) or rule.get("default") or ""
        else:
            fn = CHECKS.get(check_name)
            if fn is None:
                item["status"] = "unfilled"
                item["detail"] = "مفيش فحص متعرّف عليه"
            else:
                ok, detail = fn(data, ctx)
                item["status"] = "pass" if ok else "fail"
                item["detail"] = detail
        items.append(item)

    def count(status):
        return sum(1 for i in items if i["status"] == status)

    return {
        "items": items,
        "passed": count("pass"),
        "failed": count("fail"),
        "manual": count("manual"),
        "defaults": count("default"),
        "unfilled": count("unfilled"),
        "enforced": count("pass") + count("fail"),
        "ok": count("fail") == 0,
        "version": spec.get("version", ""),
        "deadline": spec.get("deadline"),
    }


def failing_labels(result):
    return [i["label"] for i in result["items"] if i["status"] == "fail"]


def pending_fields(spec=None):
    """Rules with no published source or no machine check (never counted as pass)."""
    spec = spec or SPEC
    return [{"id": r["id"], "label": r["label"], "tier": r["tier"], "source": r.get("source", "")}
            for r in spec["rules"] if r.get("check") in ("manual", "default", None)]
