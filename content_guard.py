"""content_guard.py — يكشف الميتا-نص: نص يتكلم عن نفسه بدل الموضوع."""
import re

META_PATTERNS = [
    (r"يسعى\s+(?:هذا\s+)?البحث\s+إلى\s+تقديم", "search_describes"),
    (r"تهدف\s+هذه\s+(?:المقدمة|الدراسة|الخلاصة)\s+إلى", "intro_describes"),
    (r"في\s+هذه\s+الفقرة\s+(?:يسعى|نوضح|نتناول|سنوضح)", "paragraph_meta"),
    (r"في\s+ختام\s+هذه\s+(?:المقدمة|الدراسة|الخلاصة)", "conclusion_meta"),
    (r"من\s+المتوقع\s+أن\s+(?:تكشف|تظهر|يكون|تتوصل|تسفر)", "future_tense"),
    (r"تتضمن\s+خطوات\s+التنفيذ", "steps_describe"),
    (r"في\s+هذا\s+القسم\s+(?:يتم|سنوضح|نوضح|سنتناول)", "section_meta"),
    (r"بعد\s+جمع\s+البيانات،?\s+(?:خضع|سيخضع)", "past_or_future"),
    (r"يشمل\s+هذا\s+القسم", "section_content"),
    (r"تُعد\s+هذه\s+(?:المقدمة|الدراسة)\s+من\s+أهم", "importance_describe"),
    (r"يُبرز\s+النص\s+في\s+البداية", "text_describe"),
    (r"يُظهر\s+هذا\s+الاستعراض", "review_meta"),
    (r"يُعطي\s+القارئ\s+فهم", "reader_meta"),
    (r"يُسهم\s+هذا\s+التفصيل", "detail_meta"),
    (r"يُسلّط\s+الضوء\s+على\s+أهمية", "highlight_importance"),
    (r"يهدف\s+هذا\s+القسم\s+إلى", "section_purpose"),
]


def find_meta_issues(text):
    if not text:
        return []
    text = str(text)
    out = []
    for pat, kind in META_PATTERNS:
        for m in re.finditer(pat, text):
            out.append({"kind": kind, "match": m.group(0)[:80]})
    return out


def scan_document(master):
    fields = {}
    if not isinstance(master, dict):
        return fields
    for k in ("introduction", "conclusion", "practical_application"):
        v = master.get(k)
        if v:
            issues = find_meta_issues(v)
            if issues:
                fields[k] = issues
    for i, sec in enumerate(master.get("individual_research") or []):
        if isinstance(sec, dict):
            for j, p in enumerate(sec.get("paragraphs") or []):
                issues = find_meta_issues(p)
                if issues:
                    fields[f"individual[{i}].paragraphs[{j}]"] = issues
            for j, p in enumerate(sec.get("key_points") or []):
                issues = find_meta_issues(p)
                if issues:
                    fields[f"individual[{i}].key_points[{j}]"] = issues
    return fields
