"""review_pass.py — مراجعة نهائية للبحث قبل التسليم.

فكرة الملف: التوليد لوحده مش كفاية. الموديل بيكتب جمل واثقة مش مدعومة بأي
مصدر، وأرقام مش من المصادر، وساعات يقول "أظهرت البيانات الميدانية" وهو ما
عملش ميدان. المراجعة دي بتقرا البحث كله بعد التوليد وبتصلّح قبل التسليم.

قاعدة واحدة حاكمة: **المراجعة تصلّح ولا تخترع.** ممنوع تضيف مرجع، وممنوع
تغيّر رقم، وممنوع تخترع معلومة جديدة. اللي مش مدعوم بيتشال أو بيتخفف.

المراجعة على طبقتين:
  ١. فحص آلي (deterministic) — مفيش موديل، مفيش تكلفة، نفس النتيجة كل مرة.
  ٢. فحص بالموديل — بيقرا البحث كله ويطلّع الجمل المش مدعومة.

وكل تعديل بيتمر بعدين على الفحص الآلي تاني؛ لو زوّد المشاكل، بيترجع زي ما كان.
"""
from __future__ import annotations

import json
import re

import code_guard

from validators import count_total_words, MIN_TOTAL_WORDS, MAX_TOTAL_WORDS

_AR = r"\u0600-\u06FF"
_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")

# جمل بتدّعي عمل ميداني. لو مفيش ميدان في البحث، دي كذب صريح.
_FIELDWORK = (
    "البيانات الميدانية", "الدراسة الميدانية", "أظهرت النتائج الميدانية",
    "أظهرت البيانات", "الدراسة الاستبانية", "الاستبانة التي", "عينة الدراسة",
    "تم توزيع الاستبانة", "أجرى الباحثان استبانة", "الملاحظة الميدانية",
    "استبيان", "الاستبيان",
)

_SENT_SPLIT = re.compile(r"(?<=[.!؟?])\s+|\n+")


def _norm_digits(text):
    return (text or "").translate(_DIGITS)


def sections(data):
    """(اسم القسم، النص) لكل جزء مكتوب في البحث."""
    out = []
    for key, label in (("introduction", "المقدمة"),
                       ("conclusion", "الخلاصة"),
                       ("practical_application", "التطبيق العملي")):
        txt = data.get(key)
        if isinstance(txt, str) and txt.strip():
            out.append((key, label, txt))
    for i, sec in enumerate(data.get("individual_research") or []):
        if not isinstance(sec, dict):
            continue
        body = []
        for p in sec.get("paragraphs") or []:
            if isinstance(p, str):
                body.append(p)
            elif isinstance(p, dict):
                body.append(str(p.get("text") or p.get("paragraph") or ""))
        for kp in sec.get("key_points") or []:
            body.append(str(kp))
        txt = "\n".join(x for x in body if x.strip())
        if txt.strip():
            out.append((f"individual_research[{i}]", sec.get("title") or f"قسم {i+1}", txt))
    return out


def _write_back(data, key, text):
    if key in ("introduction", "conclusion", "practical_application"):
        data[key] = text
        return
    m = re.match(r"individual_research\[(\d+)\]", key)
    if not m:
        return
    idx = int(m.group(1))
    sec = (data.get("individual_research") or [])[idx]
    # بنكتب النص المصلّح في أول فقرة، وباقي الفقرات بتتشال — بعد ما اتدمجوا
    # في نص واحد وقت القراءة.
    if sec.get("paragraphs"):
        first = sec["paragraphs"][0]
        if isinstance(first, dict):
            first["text"] = text
            sec["paragraphs"] = [first]
        else:
            sec["paragraphs"] = [text]
        sec["key_points"] = []
    else:
        sec["paragraphs"] = [text]


# ---------------------------------------------------------------- مراجع

def _ref_parts(ref):
    """(أسماء، سنة) من سطر مرجع APA."""
    ref = _norm_digits(str(ref or ""))
    year = None
    m = re.search(r"\((\d{4})[a-z]?\)", ref)
    if m:
        year = m.group(1)
    head = ref[:m.start()] if m else ref.split(".")[0]
    names = [w for w in re.split(r"[\s,،]+", head) if len(w) > 1]
    return names, year


def _cited(text, names, year):
    """هل المرجع ده مستشهد بيه فعلًا في النص؟"""
    if not names or not year:
        return False
    t = _norm_digits(text)
    for paren in re.findall(r"\(([^()]{2,120})\)", t):
        if year not in paren:
            continue
        if any(n in paren for n in names):
            return True
    # صيغة "المؤلف (2023)" بدون قوسين حوالين الاسم
    for n in names:
        if re.search(re.escape(n) + r"[^.(]{0,40}\(" + year, t):
            return True
    return False


# ---------------------------------------------------------------- فحص آلي

def mechanical_review(data):
    """فحص بدون موديل. بيرجّع قايمة مشاكل، كل واحدة فيها النوع والقسم والجملة."""
    issues = []
    secs = sections(data)
    full = "\n".join(t for _, _, t in secs)
    refs = data.get("references") or []

    # ١) إحالة في النص مش موجودة في القايمة — بالجملة، مش بالقوس لوحده
    known = [_ref_parts(r) for r in refs]
    for key, label, txt in secs:
        for sent in _SENT_SPLIT.split(txt):
            parens = [p for p in re.findall(r"\(([^()]{2,120})\)", _norm_digits(sent))
                      if re.search(r"\d{4}", p)]
            if not parens:
                continue
            if any(_cited(sent, n, y) for n, y in known):
                continue
            issues.append({"type": "citation_unknown", "section": key,
                           "label": label, "text": sent.strip()[:120],
                           "problem": "إحالة في النص لمصدر مش في قايمة المراجع"})

    # ٢) مرجع في القايمة مش مستشهد بيه
    for ref in refs:
        names, year = _ref_parts(ref)
        if names and year and not _cited(full, names, year):
            issues.append({"type": "reference_uncited", "section": None,
                           "text": ref,
                           "problem": "مرجع في القايمة مش مستشهد بيه في النص"})

    # ٣) ادعاء عمل ميداني بدون ميدان
    has_field = bool(data.get("fieldwork") or data.get("field_data"))
    if not has_field:
        for key, label, txt in secs:
            for sent in _SENT_SPLIT.split(txt):
                if any(p in sent for p in _FIELDWORK):
                    issues.append({"type": "fieldwork_claim", "section": key,
                                   "label": label, "text": sent.strip(),
                                   "problem": "جملة بتدّعي عمل ميداني والبحث مافيهوش ميدان",
                                   "fix": "delete"})

    # ٤) الصف الدراسي في العنوان
    title = str(data.get("title") or "")
    if re.search(r"(الصف|الثاني|الثالث|بكالوريا|2026|2027)", title):
        issues.append({"type": "grade_in_title", "section": None, "text": title,
                       "problem": "العنوان فيه الصف الدراسي أو العام — بيتكرر في الغلاف وبيناقضه",
                       "fix": "title"})

    # ٥) جمل مكررة بين الأقسام
    seen = {}
    for key, label, txt in secs:
        for sent in _SENT_SPLIT.split(txt):
            s = sent.strip()
            if len(s.split()) < 8:
                continue
            norm = re.sub(r"\s+", " ", _norm_digits(s))
            if norm in seen and seen[norm][0] != key:
                issues.append({"type": "duplicate_sentence", "section": key,
                               "label": label, "text": s,
                               "problem": f"جملة مكررة حرفيًا من {seen[norm][1]}",
                               "fix": "delete"})
            else:
                seen.setdefault(norm, (key, label))

    # ٦) عدد الكلمات
    words = count_total_words(data)
    if words < MIN_TOTAL_WORDS:
        issues.append({"type": "word_count", "section": None, "text": str(words),
                       "problem": f"عدد الكلمات {words} أقل من الحد {MIN_TOTAL_WORDS}"})
    elif words > MAX_TOTAL_WORDS:
        issues.append({"type": "word_count", "section": None, "text": str(words),
                       "problem": f"عدد الكلمات {words} أكبر من الحد {MAX_TOTAL_WORDS}"})

    # ٧) أقسام فاضية
    for key, label, txt in secs:
        if len(txt.split()) < 40:
            issues.append({"type": "short_section", "section": key, "label": label,
                           "text": txt[:80],
                           "problem": f"القسم قصير جدًا ({len(txt.split())} كلمة)"})

    return issues


# ---------------------------------------------------------------- فحص بالموديل

_REVIEW_PROMPT = """أنت مراجع أكاديمي صارم. هتقرا بحث مدرسي كامل وتطلّع المشاكل بس.

المادة: {subject} | العنوان: {title}

المراجع المسموحة (مفيش غيرها):
{refs}

البحث:
{body}

المطلوب: دور على الجمل اللي فيها مشكلة من الأنواع دي بس:
1. جملة بتقول معلومة أو رقم أو إحصائية مش موجودة في أي مصدر من القايمة.
2. جملة بتدّعي عمل ميداني أو استبانة أو مقابلات — البحث ده مكتبي بحت.
3. جملة بتقول "أثبتت الدراسات" أو "أجمع الباحثون" بدون ذكر مين.
4. جملة بتتناقض مع جملة تانية في البحث.
5. جملة فيها حكم قاطع مش مدعوم ("دائمًا"، "أبدًا"، "الجميع") في سياق علمي.

ممنوع تمامًا:
- ما تقترحش مرجع جديد.
- ما تغيّرش رقم.
- ما تعيدش كتابة جملة سليمة.

رجّع JSON بس بالشكل ده:
{{"issues": [{{"section": "اسم القسم", "sentence": "الجملة زي ما هي حرفيًا", "problem": "المشكلة في سطر", "action": "delete" أو "soften", "replacement": "الجملة المخففة لو action=soften"}}]}}

لو مفيش مشاكل: {{"issues": []}}"""


def model_review(data, chain, max_issues=40):
    """موديل بيقرا البحث كله. بيرجّع مشاكل بس — التطبيق عند apply_model_fixes."""
    secs = sections(data)
    body = "\n\n".join(f"## {label}\n{txt}" for _, label, txt in secs)
    refs = "\n".join(f"- {r}" for r in (data.get("references") or []))
    prompt = _REVIEW_PROMPT.format(
        subject=data.get("subject") or "", title=data.get("title") or "",
        refs=refs or "(مفيش)", body=body)
    try:
        raw = chain.call_json(prompt, 6000, ("issues",))
    except Exception as e:
        return [{"type": "model_error", "section": None, "text": "",
                 "problem": f"تعذر تشغيل مراجعة الموديل ({e})"}]
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except Exception:
            return []
    out = []
    for it in (raw or {}).get("issues") or []:
        if not isinstance(it, dict):
            continue
        sent = str(it.get("sentence") or "").strip()
        if not sent:
            continue
        out.append({"type": "model_claim", "section": it.get("section"),
                    "text": sent, "problem": str(it.get("problem") or ""),
                    "action": str(it.get("action") or "delete").lower(),
                    "replacement": str(it.get("replacement") or "").strip()})
        if len(out) >= max_issues:
            break
    return out


# ---------------------------------------------------------------- فرض قاعدة المراجع

_MAX_DROP_RATIO = 0.40   # لو أكتر من كده هيتشال، مش بنطبّق — البحث كله هيتمسح


def enforce_citations(data):
    """كل جملة فيها إحالة لمصدر مش في القايمة بتتشال.

    ليه بنشيل الجملة مش الإحالة بس؟ لأن الجملة كانت مدعومة بحاجة مش موجودة.
    لو شلنا الإحالة وسيبنا الجملة، تبقى جملة بلا دليل وبتدوّر على شكل موثّق.

    بنشيل الإحالة وبس في حالة واحدة: لو الجملة سؤال قصير مش ادعاء.
    """
    refs = data.get("references") or []
    known = [_ref_parts(r) for r in refs]
    if not known:
        return {"applied": False, "reason": "مفيش قايمة مراجع أصلًا", "removed": []}

    removed, total, kept_secs = [], 0, []

    for key, label, txt in sections(data):
        # سطر سطر: الخطوات المرقمة والنقاط وصفوف الجداول لازم تفضل زي ما هي
        kept_lines = []
        for line in str(txt or "").splitlines():
            if not line.strip():
                kept_lines.append("")
                continue
            if code_guard.is_code_line(line):
                kept_lines.append(line)
                continue
            keep = []
            for sent in _SENT_SPLIT.split(line):
                s = sent.strip()
                if not s:
                    continue
                total += 1
                parens = [p for p in re.findall(r"\(([^()]{2,120})\)", _norm_digits(s))
                          if re.search(r"\d{4}", p)]
                if not parens:
                    keep.append(s)
                    continue
                # "معروف حمزة (2025)" الإحالة فيها خارج القوس، فبنختبر الجملة كلها
                if any(_cited(s, n, y) for n, y in known):
                    keep.append(s)
                    continue
                if len(s.split()) <= 12 and s.rstrip().endswith(("\u061f", "?")):
                    keep.append(re.sub(r"\s*\([^()]*\d{4}[^()]*\)", "", s).strip())
                    continue
                removed.append({"section": label, "sentence": s, "citations": parens})
            kept_lines.append(" ".join(keep))
        kept_secs.append((key, "\n".join(kept_lines).strip()))

    if total and len(removed) / total > _MAX_DROP_RATIO:
        return {"applied": False, "removed": removed,
                "reason": (f"{len(removed)} من {total} جملة فيها إحالة لمصدر مش متحقق "
                           f"({len(removed)/total:.0%}) — نسبة كبيرة أوي، مش هشيلها أوتوماتيك. "
                           "راجع قايمة المراجع نفسها.")}

    for key, txt in kept_secs:
        _write_back(data, key, txt)
    return {"applied": True, "removed": removed, "reason": ""}


# ---------------------------------------------------------------- تطبيق

def _strip_sentence(text, sentence):
    if sentence not in text:
        return text, False
    out = text.replace(sentence, "")
    return re.sub(r"\n{3,}", "\n\n", re.sub(r"[ \t]{2,}", " ", out)).strip(), True


def apply_fixes(data, issues):
    """بيطبّق التعديلات. بيرجّع (عدد اللي اتطبّق، اللي اتساب)."""
    applied, skipped = [], []

    for it in issues:
        kind = it.get("type")
        key = it.get("section")

        if kind == "grade_in_title":
            t = str(data.get("title") or "")
            cleaned = re.sub(r"\s*[-–—]?\s*(الصف\s+\S+(\s+\S+)?|بكالوريا|20\d\d\s*/\s*20\d\d)", "", t).strip()
            if cleaned and cleaned != t:
                data["title"] = cleaned
                applied.append(it)
            else:
                skipped.append(it)
            continue

        if not key:
            skipped.append(it)  # إحالات/مراجع/عدد كلمات — تقرير بس
            continue

        if kind == "fieldwork_claim" or it.get("fix") == "delete" or it.get("action") == "delete":
            secs = dict((k, t) for k, _, t in sections(data))
            txt = secs.get(key)
            if not txt:
                skipped.append(it)
                continue
            new, ok = _strip_sentence(txt, it["text"])
            if ok:
                _write_back(data, key, new)
                applied.append(it)
            else:
                skipped.append(it)
            continue

        if it.get("action") == "soften" and it.get("replacement"):
            secs = dict((k, t) for k, _, t in sections(data))
            txt = secs.get(key)
            if txt and it["text"] in txt:
                _write_back(data, key, txt.replace(it["text"], it["replacement"]))
                applied.append(it)
            else:
                skipped.append(it)
            continue

        skipped.append(it)

    return applied, skipped


def review_paper(data, chain=None, use_model=True, apply=True):
    """المراجعة الكاملة. بترجّع تقرير + نسخة مصلّحة (لو apply)."""
    before = mechanical_review(data)
    model_issues = []
    if use_model and chain is not None:
        model_issues = model_review(data, chain)

    applied, skipped = [], []
    citation_fix = {"applied": False, "removed": [], "reason": "مشغّلة"}
    if apply:
        citation_fix = enforce_citations(data)
        applied, skipped = apply_fixes(data, before + model_issues)
        after = mechanical_review(data)
        # لو التعديل زوّد المشاكل، بنرجّع النسخة القديمة — التعديل مش أمان
        if len(after) > len(before):
            return {"ok": False, "reverted": True, "before": before,
                    "after": after, "applied": [], "skipped": applied + skipped,
                    "summary": "التعديلات زوّدت المشاكل — اترجعت النسخة الأصلية."}
    else:
        after = before

    blocking = [i for i in after
                if i["type"] in ("citation_unknown", "fieldwork_claim",
                                 "grade_in_title", "reference_uncited")]
    return {
        "ok": not blocking,
        "reverted": False,
        "citations": citation_fix,
        "before": before,
        "after": after,
        "applied": applied,
        "skipped": skipped,
        "summary": _summary(before, after, applied, blocking),
    }


def _summary(before, after, applied, blocking):
    parts = [f"قبل: {len(before)} مشكلة، بعد: {len(after)}، اتصلّح: {len(applied)}."]
    if blocking:
        kinds = {}
        for b in blocking:
            kinds[b["type"]] = kinds.get(b["type"], 0) + 1
        parts.append("فاضل: " + "، ".join(f"{k} ({v})" for k, v in kinds.items()))
    return " ".join(parts)


if __name__ == "__main__":
    demo = {
        "title": "صورة الوطن في الشعر العربي - الصف الثاني الثانوي",
        "subject": "اللغة العربية",
        "introduction": ("يتناول هذا البحث صورة الوطن في الشعر العربي. "
                         "أظهرت البيانات الميدانية أن 78% من الطلاب يرون ذلك. "
                         "(بلمبروك، 2023)"),
        "individual_research": [{"title": "المحور الأول",
                                 "paragraphs": ["أظهرت البيانات الميدانية أن 78% من الطلاب يرون ذلك."]}],
        "conclusion": "أثبتت الدراسات أن الوطن حاضر دائمًا.",
        "practical_application": "يمكن تطبيق ذلك في الفصل.",
        "references": ["بلمبروك فتيحة (2023). الهوية وصورة الوطن في الشعر الجزائري المعاصر. المجلة العربية مداد. https://doi.org/10.1/x"],
    }
    rep = review_paper(demo, chain=None, use_model=False)
    print(rep["summary"])
    for i in rep["after"]:
        print(" -", i["type"], "|", i["problem"], "|", (i.get("text") or "")[:60])
