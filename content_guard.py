"""content_guard.py — يكشف الميتا-نص: نص يتكلم عن نفسه بدل الموضوع."""
import re

import code_guard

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


# ---- فحص المراجع المكذوبة ----
import re as _re_ref

_FAKE_REF_PATTERNS = [
    r"المؤلف\s*[,،]\s*\d{4}",
    r"^\s*[-–—.,\s]+$",
    r"\b12345\b",
    r"\b67890\b",
    r"10\.\d{4,}\.[0-9]{6,}",   # doi بدون slash (مش DOI صحيح)
    r"10\.\d{4,}\.\d{4,}",       # نمط خاطئ
]


# التطبيق مش بيعمل تجربة ولا استبيان؛ أي رقم أو نسبة في «التطبيق العملي»
# بيبقى مُختلق. الأنماط دي بتمسك الادعاءات دي.
_FABRICATED_PATTERNS = [
    r"\d+(?:\.\d+)?\s*%",
    r"(?:عينة|استبيان|استبانة|استطلاع|مقابلات?)[^.،]{0,30}?\d+",
    r"\d+\s*(?:طالب|طالبة|شاب|شابة|فرد|مبحوث|مشارك|مستجيب)",
    r"(?:أظهرت|كشفت|أوضحت|بينت)\s+(?:النتائج|الدراسة|التحليل)[^.،]{0,40}?\d",
]


def find_fabricated_claims(text):
    """أرقام ونسب بتدّعي إنها نتائج تجربة حقيقية."""
    out = []
    s = str(text or "")
    for pat in _FABRICATED_PATTERNS:
        for m in re.finditer(pat, s):
            out.append(m.group(0)[:80])
    return out


def strip_fabricated_sentences(text):
    """يشيل الجمل اللي فيها ادعاء نتائج، ويرجّع (النص النضيف، عدد المحذوف).

    بيشتغل سطر سطر: القسم اللي جاي فيه خطوات مرقمة أو نقاط أو صفوف جدول لازم
    يفضل محتفظ بشكله. قبل كده كان بيلزق كل حاجة في فقرة واحدة، والقسم اللي
    فيه 10 خطوات كان بيطلع كتلة نص واحدة بشرطات.
    """
    removed = 0
    out = []
    for line in str(text or "").splitlines():
        if not line.strip():
            out.append("")
            continue
        if code_guard.is_code_line(line):
            # الكود مش جملة: مفيش تفكيك ولا حذف جوه سطر كود.
            out.append(line)
            continue
        parts = [x for x in re.split(r"(?<=[.!؟])\s+", line) if x.strip()]
        kept = [x for x in parts if not find_fabricated_claims(x)]
        removed += len(parts) - len(kept)
        if kept:
            out.append(" ".join(kept))
    cleaned = []
    for line in out:
        if line == "" and (not cleaned or cleaned[-1] == ""):
            continue
        cleaned.append(line)
    while cleaned and cleaned[-1] == "":
        cleaned.pop()
    return "\n".join(cleaned).strip(), removed


def check_fake_references(master):
    """يرجّع قائمة بالمشاكل في المراجع (DOIs مكذوبة، اسم مؤلف placeholder، إلخ)."""
    issues = []
    if not isinstance(master, dict):
        return issues
    refs = master.get("references") or []
    for i, r in enumerate(refs):
        s = str(r).strip()
        if not s:
            issues.append({"idx": i, "reason": "reference empty"})
            continue
        if "المؤلف" in s and _re_ref.search(r"المؤلف\s*[,،]\s*\d{4}", s):
            issues.append({"idx": i, "reason": "placeholder author (المؤلف)"})
        if _re_ref.search(r"10\.\d{4,}/(?:12345|67890)\b", s):
            issues.append({"idx": i, "reason": "sequential fake DOI"})
        has_doi = _re_ref.search(r"10\.\d{4,}/", s)
        bare_doi = _re_ref.search(r"10\.\d{4,}\b", s)
        if bare_doi and not has_doi:
            issues.append({"idx": i, "reason": "malformed DOI (no slash)"})
        # مرجع أقل من 30 حرف (بدون مؤلف/عنوان)
        if len(s) < 30:
            issues.append({"idx": i, "reason": "reference too short"})
    # كمان: وجود (المؤلف، XXXX) في النص
    for field in ("introduction", "conclusion", "practical_application"):
        v = str(master.get(field) or "")
        if _re_ref.search(r"المؤلف\s*[,،]\s*\d{4}", v):
            issues.append({"field": field, "reason": "placeholder citation (المؤلف) in text"})
    for i, sec in enumerate(master.get("individual_research") or []):
        for p_ in (sec.get("paragraphs") or []):
            if _re_ref.search(r"المؤلف\s*[,،]\s*\d{4}", str(p_)):
                issues.append({"field": f"individual[{i}].paragraph", "reason": "placeholder citation (المؤلف)"})
    return issues
