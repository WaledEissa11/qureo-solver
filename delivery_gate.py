# -*- coding: utf-8 -*-
"""delivery_gate.py — بوابة قبل التسليم: مفيش ورقة توصل لطالب غير وهي عدّاة.

البوابة بتقرا الـPDF المرسوم نفسه (مش نص المصدر)، وكل فحص دالة لوحده.
أي فحص بيرمي استثناء = فشل، مش نجاح. والفشل بيروح للأدمن بس: الطالب مش
بيشوف غير انتظار عادي.
"""
import io
import os
import re
import threading
import time
import unicodedata

MIN_PAGE_CHARS = 5

# كلمات الكود اللي بندور عليها
CODE_WORDS = ("def", "for", "while", "if", "return", "import", "print",
              "class", "elif", "else", "lambda", "from")

_EMPTY_BRACKETS = re.compile(r"\(\s*\)|\[\s*\]|（\s*）|\)\s*\(|\(\s*أو\s*\)")
_OPERATOR_TAIL = re.compile(r"(?:[=+\-*/]|(?<!:):)\s*$")
_OPERATOR_RUN = re.compile(
    r"(?:^|\s)(?:[<>=+\-*/%:!&|]{1,3})(?:\s+[<>=+\-*/%:!|]{1,3}){2,}(?:\s|$)")
_REF_LINE = re.compile(r"^\s*(\d{1,2})\s*[.)\-]\s+\S")
_REF_NUM_ONLY = re.compile(r"^\s*\.?\d{1,2}\s*\.?\s*$")
_DOI_RE = re.compile(r"https?://doi\.org/\S+")
_CLAIM_RE = re.compile(r"(\d+)\s*من\s*(\d+)")
_WORD_CLAIM = re.compile(r"عدد\s+الكلمات\s*[:：]?\s*(\d{1,5})")
_PAGE_NUM = re.compile(r"^\s*\d{1,3}\s*$")
_REF_HEADING = ("المراجع", "المصادر", "References")


def _norm(text):
    """تطبيع عربي: الاستخراج بيرجّع صور العرض (ﺍﻟﻤﻘﺪﻣﺔ) مش الحروف الأصلية."""
    s = unicodedata.normalize("NFKC", str(text or ""))
    return re.sub(r"[\u0610-\u061A\u064B-\u065F\u0670]", "", s)


def pypdf_ready():
    """هل المكتبة اللي البوابة بتقرا بيها الـPDF منصّبة؟

    دي الحاجة الوحيدة اللي بتخلي البوابة تقف. الورقة اللي الـPDF بتاعها
    بيتقرا وبيطلع فيه عيب بتفضل ممنوعة زي ما هي.
    """
    try:
        import pypdf  # noqa: F401
        return True
    except Exception:
        return False


GATE_OFF_NOTICE = (
    "⚠️ بوابة التسليم متوقفة — pypdf مش منصّب على الخدمة.\n"
    "يعني الأوراق بتخرج للطلاب من غير فحص قبل التسليم.\n"
    "الحل: pip install pypdf (وهي في requirements.txt، فغالبًا البيلد قديم)."
)
GATE_OFF_STATE = "gate_off_announced.txt"
GATE_OFF_WINDOW = 12 * 3600


def _state_dir():
    base = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
    try:
        os.makedirs(base, exist_ok=True)
        return base
    except Exception:
        return None


def announce_if_off(send=None, window=GATE_OFF_WINDOW):
    """لو البوابة مش شغالة: سطر واضح في اللوج، ورسالة واحدة لصاحب الموقع.

    لو pypdf موجود مفيش أي حاجة بتطبع وبتترجع False. الرسالة مش بتتكرر
    أكتر من مرة كل `window` ثانية، عشان الريستارت المتكرر ما يبقاش سبام.
    """
    if pypdf_ready():
        return False
    print("BAHTHLAB gate: OFF — pypdf مش منصّب، الأوراق بتخرج من غير فحص",
          flush=True)
    if send is None:
        return False
    path = None
    d = _state_dir()
    if d:
        path = os.path.join(d, GATE_OFF_STATE)
    now = time.time()
    if path:
        try:
            if os.path.exists(path) and now - os.path.getmtime(path) < window:
                return False
        except Exception:
            pass
    try:
        send(GATE_OFF_NOTICE)
    except Exception:
        pass
    if path:
        try:
            with open(path, "w", encoding="utf-8") as f:
                f.write(str(int(now)))
        except Exception:
            pass
    return True


def page_texts(pdf_bytes):
    """نص كل صفحة من الـPDF المرسوم."""
    from pypdf import PdfReader
    reader = PdfReader(io.BytesIO(pdf_bytes))
    return [_norm(p.extract_text() or "") for p in reader.pages]


def _words(text):
    return len([w for w in re.split(r"\s+", str(text or "")) if w.strip()])


def _visible_chars(text):
    return len(re.sub(r"[\s\d]", "", str(text or "")))


def _ref_score(text):
    """كم دليل مرجعي في الصفحة: روابط DOI أو سطور مرقّمة."""
    return len(_DOI_RE.findall(text)) + \
        len([ln for ln in str(text).splitlines() if _REF_LINE.match(ln)])


def _ref_pages(pages):
    """صفحات قسم المراجع.

    مش أي صفحة فيها كلمة «المصادر»: كلمة زي «جمع المصادر» بتظهر في المتن
    وبتخلي الفحص يعدّ الصفحة الغلط. الصفحة الصح هي اللي عليها عنوان مراجع
    وفيه فيها روابط DOI أو سطور مرقّمة.
    """
    best, best_score = None, 0
    for i, t in enumerate(pages, 1):
        if not any(h in t for h in _REF_HEADING):
            continue
        score = _ref_score(t)
        if score > best_score:
            best, best_score = i, score
    if best:
        out = [best]
        # مراجع مكمّلة في الصفحة اللي بعدها (من غير عنوان جديد)
        j = best + 1
        while j <= len(pages) and not any(h in pages[j - 1] for h in ("المقدمة", "الخلاصة", "التطبيق العملي")):
            if _ref_score(pages[j - 1]) or _DOI_RE.search(pages[j - 1]):
                out.append(j)
                j += 1
                continue
            break
        return out
    # مفيش دليل مرجعي: بنرجّع صفحة العنوان لو موجودة، عشان الفحص يقول «فاضي»
    for i, t in enumerate(pages, 1):
        if i > 1 and any(h in t for h in _REF_HEADING):
            return [i]
    return []


# ---------------------------------------------------------------- الفحوص


def check_pages_have_text(pages, data=None):
    """1) كل صفحة فيها نص. مفيش صفحة فاضية أو شبه فاضية."""
    out = []
    for i, t in enumerate(pages, 1):
        if _visible_chars(t) < MIN_PAGE_CHARS:
            out.append({"check": "blank_page", "page": i,
                        "detail": "الصفحة فيها %d حرف بس" % _visible_chars(t)})
    return out


def check_empty_brackets(pages, data=None):
    """2) مفيش قوسين فاضيين على الصفحة: () أو ( ) أو ) (."""
    out = []
    for i, t in enumerate(pages, 1):
        for m in _EMPTY_BRACKETS.finditer(t):
            out.append({"check": "empty_brackets", "page": i,
                        "detail": "قوسين فاضيين: %r" % m.group(0)})
    return out


_MATH_TAIL = re.compile(r"[=+\-*/]\s*$")


def check_operator_line_endings(pages, data=None):
    """3) مفيش سطر بينتهي بعلامة حساب، ومفيش نقطتين آخر حاجة في الصفحة.

    سطر كود بينتهي بنقطتين عادي (def f(x):) فبنتخطاه. والنقطتين في نص عربي
    طبيعية لما بعدها كلام؛ المشكلة لما تكون آخر حاجة على الصفحة، لأن ده معناه
    إن اللي بعدها اتشال.
    """
    import code_guard
    out = []
    for i, t in enumerate(pages, 1):
        lines = [ln.strip() for ln in t.splitlines() if ln.strip()]
        for j, s in enumerate(lines):
            if not s or _PAGE_NUM.match(s):
                continue
            if s.startswith("|") or set(s) <= set("|_-— "):
                continue  # صفوف الجداول
            if code_guard.is_code_line(s):
                continue  # سطر كود بنقطتين في آخره طبيعي
            if _MATH_TAIL.search(s) and len(s) < 160:
                out.append({"check": "operator_line_end", "page": i,
                            "detail": "سطر بينتهي بـ%r: %s" % (s[-1], s[-40:])})
                continue
            rest = [x for x in lines[j + 1:] if not _PAGE_NUM.match(x)]
            if s.endswith(":") and not rest:
                out.append({"check": "dangling_colon", "page": i,
                            "detail": "نقطتين آخر حاجة في الصفحة: %s" % s[-40:]})
    return out


def _code_lines(text):
    out = []
    for line in str(text or "").splitlines():
        s = line.strip()
        if re.match(r"^(?:def|class|for|while|if|elif|else|return|import|from|"
                    r"print|try|except|with|lambda|pass|break|continue|assert)\b", s):
            out.append(s)
        elif line[:1].isspace() and re.search(r"[=()\[\]:]", s) and re.search(r"[A-Za-z]", s):
            out.append(s)
    return out


def _unbalanced(line):
    for o, c in (("(", ")"), ("[", "]"), ("{", "}")):
        if line.count(o) != line.count(c):
            return True
    for q in ('"', "'"):
        if line.count(q) % 2:
            return True
    return False


def _punctuation_only(line):
    s = line.strip()
    if not s or s.startswith("|") or set(s) <= set("|_-—. "):
        return False
    return not re.search(r"\w", s)


def _mangled(line):
    s = line.strip()
    # صفوف الجدول اللي الطالب يملأها مش كود بايظ
    if s.startswith("|") or set(s) <= set("|_-—. "):
        return False
    tokens = line.split()
    if len(tokens) < 5:
        return False
    odd = sum(1 for t in tokens if len(t) == 1 or not re.search(r"\w", t))
    return odd / float(len(tokens)) >= 0.6


def check_code_blocks(pages, data=None):
    """4) الكود بيتقري كود: كلمات برمجية، أقواس متوازنة، مفيش رموز مبعثرة."""
    out = []
    all_text = "\n".join(pages)
    claims_code = ("الكود التالي" in all_text) or ("```" in all_text) \
        or any(k + " " in all_text for k in ("def", "print"))
    for i, text in enumerate(pages, 1):
        for line in text.splitlines():
            s = line.strip()
            if not s:
                continue
            if _punctuation_only(s) or _mangled(s) or _OPERATOR_RUN.search(s):
                out.append({"check": "code_mangled", "page": i,
                            "detail": "سطر مش كود: %s" % s[:60]})
                continue
            if re.match(r"^(?:def|class|for|while|if|elif|return|print|import)\b", s):
                if _unbalanced(s):
                    out.append({"check": "code_unbalanced", "page": i,
                                "detail": "أقواس/علامات مش متوازنة: %s" % s[:60]})
    if claims_code and not any(_code_lines(t) for t in pages):
        out.append({"check": "code_missing", "page": 0,
                    "detail": "الورقة بتتكلم عن كود ومفيش سطر كود في الصفحات"})
    return out


def check_references(pages, data=None):
    """5) قسم المراجع مش فاضي، وعدده = اللي الورقة بتقوله."""
    out = []
    ref_pages = _ref_pages(pages)
    count = 0
    for i in ref_pages:
        text = pages[i - 1]
        counts = (
            len([ln for ln in text.splitlines() if _REF_LINE.match(ln)]),
            len([ln for ln in text.splitlines() if _REF_NUM_ONLY.match(ln)]),
            len(_DOI_RE.findall(text)),
        )
        count = max(count, max(counts)) if len(ref_pages) == 1 else count + max(counts)
    expected = len((data or {}).get("references") or [])
    if not expected:
        for text in pages:
            m = _CLAIM_RE.search(text)
            if m:
                expected = int(m.group(2))
                break
    if count == 0:
        out.append({"check": "references_empty", "page": ref_pages[0] if ref_pages else 0,
                    "detail": "قسم المراجع فاضي"})
    elif expected and count != expected:
        out.append({"check": "reference_count", "page": ref_pages[0] if ref_pages else 0,
                    "detail": "الورقة بتقول %d مرجع والصفحة فيها %d" % (expected, count)})
    return out


def check_word_count(pages, data=None):
    """6) عدد الكلمات المعلن هو عدد متن البحث، مش المتن + المراجع.

    الطرفين لازم يعدّوا نفس الحاجة: المتن المرسوم مستثنى منه صفحات المراجع،
    فكلام المراجع بيتشال من الرقم المعلن قبل المقارنة. من غير كده ورقة
    سليمة مراجعها كتير بتتوقف وهي ملهاش عيب.
    """
    out = []
    body_pages = [t for i, t in enumerate(pages, 1) if i not in _ref_pages(pages)]
    body = 0
    for t in body_pages:
        body += _words("\n".join(ln for ln in t.splitlines() if not _PAGE_NUM.match(ln.strip())))
    # الرقم المطبوع بيتقرا بالعافية من الفهرس (أرقام صفحات) أكتر من السطر نفسه،
    # فأي «عدد» أقل من 100 كلمة مش ادّعاء أصلاً.
    reported = sum(int(n) for n in _WORD_CLAIM.findall("\n".join(body_pages))
                   if int(n) >= 100)
    data_total = 0
    ref_words = 0
    try:
        import validators
        if data:
            data_total = validators.count_total_words(data)
            # نفس الدالة اللي count_total_words بتعدّ بيها المراجع
            ref_words = validators._words((data or {}).get("references") or [])
    except Exception:
        data_total, ref_words = 0, 0
    claims = []
    if reported:
        # المطبوع في الورقة: عدد كلمات المتن، من غير مراجع أصلاً
        claims.append(reported)
    if data_total:
        # والحساب الداخلي: بيعدّ المراجع، فبنشيلها عشان المقارنة تبقى عادلة
        claims.append(max(0, data_total - ref_words))
    for claimed in claims:
        # المتن المرسوم لازم يغطي اللي الورقة بتقوله (بهامش 10%)
        if body and claimed > body * 1.10:
            out.append({"check": "word_count_inflated", "page": 0,
                        "detail": "الورقة بتقول %d كلمة والمتن المرسوم %d" % (claimed, body)})
            break
    return out


CHECKS = (check_pages_have_text, check_empty_brackets, check_operator_line_endings,
          check_code_blocks, check_references, check_word_count)


def gate(pdf_bytes, data=None, paper_id=""):
    """(نجحت؟، قايمة الفشل). أي استثناء = فشل.

    استثناء واحد: البوابة نفسها مش قادرة تشتغل لأن pypdf مش منصّب — ساعتها
    الورقة بتعدي، و`announce_if_off` هي اللي بتقول لصاحب الموقع مرة واحدة.
    ورقة الـPDF بتاعها بيتقرا وبيطلع فيه عيب بتفضل ممنوعة.
    """
    if not pypdf_ready():
        return True, []
    try:
        pages = page_texts(pdf_bytes)
    except Exception as e:
        return False, [{"check": "gate_crash", "page": 0,
                        "detail": "مش قادر أقرا الـPDF (%s)" % type(e).__name__}]
    if not pages:
        return False, [{"check": "gate_crash", "page": 0, "detail": "مفيش صفحات"}]
    failures = []
    for check in CHECKS:
        try:
            failures.extend(check(pages, data))
        except Exception as e:
            failures.append({"check": "check_crash:" + check.__name__, "page": 0,
                             "detail": type(e).__name__})
    return (not failures), failures


_CHECK_LABELS = {
    "blank_page": "صفحة فاضية",
    "empty_brackets": "قوسين فاضيين",
    "operator_line_end": "سطر بينتهي بعلامة",
    "dangling_colon": "نقطتين آخر الصفحة",
    "code_mangled": "سطر كود مبعثر",
    "code_unbalanced": "أقواس كود مش متوازنة",
    "code_missing": "الورقة بتتكلم عن كود ومفيش كود",
    "references_empty": "قسم المراجع فاضي",
    "reference_count": "عدد المراجع مش مطابق",
    "word_count_inflated": "عدد الكلمات مش مطابق للمتن",
    "gate_crash": "البوابة مش قادرة تقرا الـPDF",
    "pdf_build_failed": "الورقة نفسها مش بتتبني",
}


def failure_notice(paper_id, failures):
    """رسالة الأدمن: رقم الورقة، الفحص اللي فشل، ورقم الصفحة.

    لازم تكون واضحة من أول سطر إن فيه ورقة اتوقفت وطالب مستني.
    """
    first = failures[0] if failures else {}
    lines = [
        "⛔ ورقة اتوقفت — محتاجة قرارك دلوقتي",
        "الطالب مستني، والملف مبعتش. رقم الورقة: %s" % (paper_id or "بدون رقم"),
        "أول مشكلة: %s — صفحة %s" % (
            _CHECK_LABELS.get(first.get("check"), first.get("check") or "-"),
            first.get("page") or "-"),
    ]
    if len(failures) > 1:
        lines.append("و %d مشكلة كمان:" % (len(failures) - 1))
    for f in failures[:8]:
        lines.append("• %s — صفحة %s — %s" % (
            _CHECK_LABELS.get(f.get("check"), f.get("check")),
            f.get("page") or "-", str(f.get("detail") or "")[:70]))
    lines.append("الورقة اتبنت بس متنزلتش للطالب. راجعها من السجل.")
    return "\n".join(lines)


_NOTIFIED = {}
_NOTIFIED_LOCK = threading.Lock()
_NOTIFIED_MAX = 500


def _reason_key(failures):
    """سبب المنع: أسماء الفحوص اللي وقعت، من غير التكرار."""
    return tuple(sorted({str(f.get("check") or "?") for f in (failures or [])}))


def _claim_notice(paper_id, failures):
    """أول مرة للورقة بالسبب ده بس. الدوس المتكرر مش بيعمل رسايل."""
    key = (str(paper_id or ""), _reason_key(failures))
    with _NOTIFIED_LOCK:
        if key in _NOTIFIED:
            return False
        if len(_NOTIFIED) >= _NOTIFIED_MAX:
            _NOTIFIED.clear()
        _NOTIFIED[key] = 1
    return True


def reset_notices():
    """بس للاختبارات."""
    with _NOTIFIED_LOCK:
        _NOTIFIED.clear()


def gate_or_block(pdf_bytes, data=None, paper_id="", notify=None, once=True):
    """البوابة قبل التسليم: (مسموح؟، الفشل). الفشل بيروح للأدمن بس.

    once=True: رسالة واحدة لكل ورقة لكل سبب منع، مهما اتضغط على التحميل.
    """
    ok, failures = gate(pdf_bytes, data, paper_id)
    if not ok and notify and (not once or _claim_notice(paper_id, failures)):
        try:
            notify(failure_notice(paper_id, failures))
        except Exception:
            pass
    return ok, failures


def gate_result(result, paper_id="", pdf=None):
    """(عدّت؟، الفشل، الـPDF) لنتيجة بحث — بناء الورقة جزء من الفحص.

    نفس الورقة اللي بتوصل للطالب: ministry_pdf، ولو وقعت pdf_builder.
    """
    if pdf is None:
        try:
            from ministry_pdf import build_ministry_pdf_bytes
            pdf = build_ministry_pdf_bytes(result)
        except Exception:
            try:
                from pdf_builder import build_pdf_bytes
                pdf = build_pdf_bytes(result)
            except Exception as e:
                return False, [{"check": "pdf_build_failed", "page": 0,
                                "detail": type(e).__name__}], None
    ok, failures = gate(pdf, result, paper_id)
    return ok, failures, pdf
