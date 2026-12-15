"""validators.py — Ministry compliance validator (with practical application)."""
import re

MIN_TOTAL_WORDS = 3000
MAX_TOTAL_WORDS = 5000
MIN_STUDENT_WORDS = 450
MIN_PRACTICAL_WORDS = 150
MIN_REFERENCES = 3
MIN_STUDENTS = 2
MAX_STUDENTS = 5
MIN_SLIDES = 5
EXPECTED_PAGES_MIN = 15
EXPECTED_PAGES_MAX = 16


def _words(text):
    if not text:
        return 0
    return len([w for w in re.split(r"\s+", str(text)) if w.strip()])


def count_total_words(data):
    total = 0
    total += _words(data.get("introduction", ""))
    total += _words(data.get("conclusion", ""))
    total += _words(data.get("practical_application", ""))
    total += sum(_words(r) for r in data.get("references", []))
    for sec in data.get("individual_research", []) or []:
        for p in sec.get("paragraphs", []) or []:
            total += _words(p)
        for k in sec.get("key_points", []) or []:
            total += _words(k)
    return total


def estimate_pages(data, words_per_page=300):
    total = count_total_words(data)
    fixed = 7
    body_pages = max(0, (total / words_per_page) - (fixed / 2))
    return round(fixed + body_pages)


def validate_research(data):
    issues = []
    stats = {
        "total_words": 0, "student_count": 0, "per_student": [],
        "references": 0, "slides": 0, "estimated_pages": 0,
        "practical_words": 0
    }

    if not isinstance(data, dict):
        return False, ["الناتج ليس JSON صالح"], stats

    team = (data.get("cover") or {}).get("team") or []
    stats["student_count"] = len(team)
    if not (MIN_STUDENTS <= len(team) <= MAX_STUDENTS):
        issues.append(f"عدد الطلاب ({len(team)}) خارج النطاق ({MIN_STUDENTS}-{MAX_STUDENTS})")

    indiv = data.get("individual_research") or []
    if len(indiv) != len(team):
        issues.append(f"عدد الأبحاث الفردية ({len(indiv)}) ≠ عدد الطلاب ({len(team)})")

    total = count_total_words(data)
    stats["total_words"] = total
    if total < MIN_TOTAL_WORDS:
        issues.append(f"إجمالي الكلمات ({total}) أقل من {MIN_TOTAL_WORDS}")
    elif total > MAX_TOTAL_WORDS:
        issues.append(f"إجمالي الكلمات ({total}) أكبر من {MAX_TOTAL_WORDS}")

    for i, sec in enumerate(indiv):
        sw = sum(_words(p) for p in sec.get("paragraphs", []) or [])
        sw += sum(_words(k) for k in sec.get("key_points", []) or [])
        stats["per_student"].append(sw)
        if sw < MIN_STUDENT_WORDS:
            issues.append(f"البحث الفردي #{i+1} ({sec.get('student_name','')}) كلماته ({sw}) < {MIN_STUDENT_WORDS}")

    practical = data.get("practical_application") or ""
    pw = _words(practical)
    stats["practical_words"] = pw
    if pw < MIN_PRACTICAL_WORDS:
        issues.append(f"التطبيق العملي ({pw} كلمة) أقل من {MIN_PRACTICAL_WORDS}")

    refs = data.get("references") or []
    stats["references"] = len(refs)
    if len(refs) < MIN_REFERENCES:
        issues.append(f"عدد المراجع ({len(refs)}) < {MIN_REFERENCES}")

    slides = data.get("slides") or []
    stats["slides"] = len(slides)
    if len(slides) < MIN_SLIDES:
        issues.append(f"عدد الشرائح ({len(slides)}) < {MIN_SLIDES}")

    if not (data.get("ai_disclosure") or "").strip():
        issues.append("إقرار استخدام الذكاء الاصطناعي مفقود")
    if not (data.get("introduction") or "").strip():
        issues.append("المقدمة المشتركة مفقودة")
    if not (data.get("conclusion") or "").strip():
        issues.append("الخلاصة المشتركة مفقودة")

    est = estimate_pages(data)
    stats["estimated_pages"] = est
    if est < EXPECTED_PAGES_MIN:
        issues.append(f"الصفحات التقديرية ({est}) أقل من {EXPECTED_PAGES_MIN}")

    return len(issues) == 0, issues, stats
