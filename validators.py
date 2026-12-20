"""Validation and word-count helpers for BahthLab research documents."""
from __future__ import annotations
import re
from typing import Any

MIN_TOTAL_WORDS = 3000
MAX_TOTAL_WORDS = 5000
WORDS_PER_PAGE = 240


def _words(value: Any) -> int:
    if value is None:
        return 0
    if isinstance(value, dict):
        return sum(_words(v) for v in value.values())
    if isinstance(value, (list, tuple)):
        return sum(_words(v) for v in value)
    if not isinstance(value, str):
        return 0
    return len(re.findall(r"\S+", value))


def count_total_words(data: dict) -> int:
    """Count authored research content, excluding metadata and presentation labels."""
    if not isinstance(data, dict):
        return 0
    total = sum(_words(data.get(k)) for k in
                ("introduction", "conclusion", "practical_application", "references"))
    for section in data.get("individual_research") or []:
        if isinstance(section, dict):
            total += _words(section.get("paragraphs")) + _words(section.get("key_points"))
    return total


def estimate_pages(data: dict, words_per_page: int = WORDS_PER_PAGE) -> int:
    if words_per_page < 1:
        raise ValueError("words_per_page must be positive")
    words = count_total_words(data)
    return max(1, (words + words_per_page - 1) // words_per_page)


def validate_research(data: dict):
    _empty_stats = {"word_count": 0, "total_words": 0, "words": 0,
                    "estimated_pages": 0, "pages": 0,
                    "team_count": 0, "students": 0, "team": 0,
                    "references_count": 0, "references": 0, "refs": 0}
    issues = []
    if not isinstance(data, dict):
        return False, ["بيانات البحث غير صالحة"], dict(_empty_stats)
    title = str(data.get("title") or "").strip()
    if not title:
        issues.append("عنوان البحث مفقود")
    team = (data.get("cover") or {}).get("team") or []
    if not team:
        issues.append("أسماء فريق البحث مفقودة")
    for field, label in (("introduction", "المقدمة"), ("conclusion", "الخلاصة"),
                         ("practical_application", "التطبيق العملي")):
        if not str(data.get(field) or "").strip():
            issues.append(f"{label} مفقود")
    refs = data.get("references") or []
    if not refs:
        issues.append("قائمة المراجع فارغة")
    count = count_total_words(data)
    pages = estimate_pages(data)
    if count < MIN_TOTAL_WORDS:
        issues.append(f"عدد الكلمات {count} أقل من الحد الأدنى {MIN_TOTAL_WORDS} (ناقص {MIN_TOTAL_WORDS - count} كلمة)")
    if count > MAX_TOTAL_WORDS:
        issues.append(f"عدد الكلمات {count} أكبر من الحد الأقصى {MAX_TOTAL_WORDS} (زيادة {count - MAX_TOTAL_WORDS} كلمة)")
    stats = {
        "word_count": count, "total_words": count, "words": count,
        "estimated_pages": pages, "pages": pages,
        "team_count": len(team), "students": len(team), "team": len(team),
        "references_count": len(refs), "references": len(refs), "refs": len(refs),
        "student_count": len(team),
        "practical_words": len(str(data.get("practical_application") or "").split()),
    }
    return not issues, issues, stats
