"""Deterministic formatting fixes; never rewrite ordinary prose."""
import re

import code_guard

_NUMBERED = re.compile(r"^(\s*)([0-9٠-٩۰-۹]+)([.)、])\s+(.+?)\s*$")


def _digit(value):
    return int(value.translate(str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")))


def fix_list_numbering(text):
    """يصلّح ترقيم القوايم: يوحّد الأرقام ويشيل رقم اتلزق بجملة ختامية."""
    if not isinstance(text, str) or not text:
        return text, 0
    lines = text.splitlines()
    numbered = []
    for i, line in enumerate(lines):
        match = _NUMBERED.match(line)
        if match:
            numbered.append((i, match))
    if len(numbered) < 2:
        return text, 0

    valid, closing = [], []
    for pos, (idx, match) in enumerate(numbered):
        body = match.group(4)
        # جملة ختامية بتبدأ برقم مش عنصر في القايمة
        if pos and (len(body.split()) > 10 or re.search(r"[،؛]", body)):
            closing.append((idx, match))
            continue
        valid.append((idx, match, _digit(match.group(2))))

    if len(valid) < 2:
        return text, 0

    changed = 0
    for idx, match in closing:
        lines[idx] = match.group(4)
        changed += 1
    for new_no, (idx, match, old_no) in enumerate(valid, 1):
        if old_no != new_no or match.group(2) != str(new_no):
            lines[idx] = f"{match.group(1)}{new_no}{match.group(3)} {match.group(4)}"
            changed += 1
    return "\n".join(lines), changed


def fix_paper_lists(data):
    if not isinstance(data, dict):
        return 0
    changes = 0
    def fix(value):
        nonlocal changes
        if isinstance(value, str):
            updated, n = fix_list_numbering(value); changes += n
            return updated
        if isinstance(value, list):
            return [fix(v) for v in value]
        if isinstance(value, dict):
            return {k: fix(v) for k, v in value.items()}
        return value
    for key in ("introduction", "conclusion", "practical_application", "individual_research"):
        if key in data:
            data[key] = fix(data[key])
    return changes


# ============ حذف الكلمات الإنجليزية الدخيلة ============
_ALLOWED_LATIN = {
    "DOI", "URL", "API", "PDF", "HTML", "JSON", "XML", "HTTP", "HTTPS",
    "AI", "ML", "NLP", "SQL", "CSS", "LLM", "GPT", "3D", "4D", "5G",
    "ChatGPT", "LanguageTool", "OpenAI", "Google", "Microsoft", "Apple",
    "Amazon", "Meta", "Twitter", "Facebook", "Instagram", "YouTube",
    "Wikipedia", "LinkedIn", "TikTok", "Gemini", "Claude", "WhatsApp",
    "UNESCO", "WHO", "UNICEF", "NATO", "EU", "UN", "UNDP", "UNHCR",
    "ILO", "IMF", "WTO", "FAO", "ALECSO",
    "JSTOR", "Scopus", "CrossRef", "OpenAlex", "PubMed", "ArXiv",
    "IEEE", "ACM", "Springer", "Elsevier",
    "COVID-19", "COVID", "DNA", "RNA", "HIV", "AIDS", "SARS", "PCR",
    "GDP", "GNP", "CPI", "HDI", "FDI", "ISO", "USD", "EGP", "EUR", "GBP",
    "U.S.", "U.K.", "U.N.", "Dr.", "Mr.", "Mrs.", "Prof.",
    "Excel", "PowerPoint", "OneDrive", "Word", "Windows", "macOS", "Linux",
    # أسماء دوال رياضية بتفضل زي ما هي في نص عادي
    "sin", "cos", "tan", "cot", "sec", "csc", "log", "ln", "lim",
    "max", "min", "det", "mod", "gcd",
}

_LATIN_TOKEN = re.compile(r"\b[A-Za-z][A-Za-z0-9._\-]*\b")


def _strip_stray_english(text):
    if not isinstance(text, str) or not text:
        return text, 0
    protected = []
    def _protect(match):
        idx = len(protected)
        protected.append(match.group(0))
        return "\uE000" + str(idx) + "\uE001"
    work = re.sub(r"https?://[^\s]+", _protect, text)
    work = re.sub(r"10\.\d{4,9}/\S+", _protect, work)
    removed = 0
    def _replace(match):
        nonlocal removed
        token = match.group(0)
        if token in _ALLOWED_LATIN:
            return token
        # حرف واحد مش «كلمة إنجليزية دخيلة»: ده متغير في معادلة (x, y) أو
        # أول حرف في اسم. قبل كده كان الحروف الكبيرة بس هي اللي بتتحفظ،
        # فمتغيرات المعادلات كانت بتتمسح والـPDF يطلع $$( ,) = $$.
        if len(token) == 1 and token.isalpha():
            return token
        removed += 1
        return ""
    result = _LATIN_TOKEN.sub(_replace, work)
    for idx, orig in enumerate(protected):
        result = result.replace("\uE000" + str(idx) + "\uE001", orig)
    result = re.sub(r"\s{2,}", " ", result)
    result = re.sub(r"\s+([،.؛:])", r"\1", result)
    return result.strip(), removed


def _strip_prose_only(text):
    """زي _strip_stray_english بس سطور الكود بتعدّي زي ما هي.

    أسماء الدوال والمتغيرات في الكود إنجليزي، وكانت بتتمسح كلها.
    """
    removed = [0]

    def _clean(chunk):
        cleaned, n = _strip_stray_english(chunk)
        removed[0] += n
        return cleaned

    return code_guard.map_prose(text, _clean), removed[0]


def fix_stray_english(data):
    if not isinstance(data, dict):
        return 0
    changes = 0
    def walk(value):
        nonlocal changes
        if isinstance(value, str):
            cleaned, n = _strip_prose_only(value)
            changes += n
            return cleaned
        if isinstance(value, list):
            return [walk(v) for v in value]
        if isinstance(value, dict):
            return {k: walk(v) for k, v in value.items()}
        return value
    for key in ("introduction", "conclusion", "practical_application", "individual_research"):
        if key in data:
            data[key] = walk(data[key])
    return changes

# ============ Fix #4: neutralize result claims ============
_AR_DIGITS_MAP = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
_PERCENT_RE = re.compile(r"(\d+(?:[.,]\d+)?)\s*[%٪]")
_ILA_PCT_RE = re.compile(r"\s+إلى\s+(\d+(?:[.,]\d+)?)\s*[%٪]")
_RESULT_VERB_RE = re.compile(r"(?:أظهرت|أظهر|ارتفعت|ارتفع|تحسنت|تحسن|تبينت|تبين|بلغت|بلغ|سجلت|سجل|وصلت|وصل|انخفضت|انخفض|زادت|زاد|قلت|قل|أثبتت|أثبت|كشفت|كشف|أكدت|أكد|أشارت|أشار)")
_SUBJECT_RE = re.compile(r"(?:طلاب|طالب|طلبة|عينة|مستجيبين|مستجيب|منهم|المشاركون|المبحوثين|المبحوثون|الأفراد|الأشخاص)")

_VERB_TO_PREDICTION = {
    "أظهرت": "يُتوقع أن تُظهر", "أظهر": "يُتوقع أن يُظهر",
    "ارتفعت": "يُتوقع أن ترتفع", "ارتفع": "يُتوقع أن يرتفع",
    "تحسنت": "يُتوقع أن تتحسن", "تحسن": "يُتوقع أن يتحسن",
    "تبينت": "يُتوقع أن يتبين", "تبين": "يُتوقع أن يتبين",
    "بلغت": "يُتوقع أن تبلغ", "بلغ": "يُتوقع أن يبلغ",
    "سجلت": "يُتوقع أن تسجل", "سجل": "يُتوقع أن يسجل",
    "وصلت": "يُتوقع أن تصل", "وصل": "يُتوقع أن يصل",
    "انخفضت": "يُتوقع أن تنخفض", "انخفض": "يُتوقع أن ينخفض",
    "زادت": "يُتوقع أن تزيد", "زاد": "يُتوقع أن يزيد",
    "قلت": "يُتوقع أن تقل", "قل": "يُتوقع أن يقل",
    "أثبتت": "يُتوقع أن يتبين", "أثبت": "يُتوقع أن يتبين",
    "كشفت": "يُتوقع أن تكشف", "كشف": "يُتوقع أن يكشف",
    "أكدت": "يُتوقع أن يؤكد", "أكد": "يُتوقع أن يؤكد",
    "أشارت": "يُتوقع أن تشير", "أشار": "يُتوقع أن يشير",
}

def _pct_to_word(match):
    try:
        raw = match.group(1).translate(_AR_DIGITS_MAP)
        val = float(raw.replace(",", "."))
        if val >= 50: return "نسبة كبيرة"
        elif val >= 25: return "نسبة معتبرة"
        elif val > 0: return "نسبة قليلة"
        return "نسبة"
    except (ValueError, TypeError):
        return "نسبة"

def _replace_percentages(text):
    text = _ILA_PCT_RE.sub(" بشكل ملحوظ", text)
    return _PERCENT_RE.sub(_pct_to_word, text)

def _transform_result_sentence(sentence):
    s = _replace_percentages(sentence)
    m = _RESULT_VERB_RE.search(s)
    if m:
        old_verb = m.group(0)
        new_verb = _VERB_TO_PREDICTION.get(old_verb, old_verb)
        s = s[:m.start()] + new_verb + s[m.end():]
    return s

def neutralize_result_claims(text):
    if not isinstance(text, str) or not text:
        return text, 0
    parts = re.split(r"(?<=[.!؟])(\s+)", text)
    out, changes = [], 0
    for i in range(0, len(parts), 2):
        sent = parts[i]
        sep = parts[i + 1] if i + 1 < len(parts) else ""
        has_pct = bool(_PERCENT_RE.search(sent))
        has_verb = bool(_RESULT_VERB_RE.search(sent))
        has_subj = bool(_SUBJECT_RE.search(sent))
        if has_pct and has_verb and has_subj:
            sent = _transform_result_sentence(sent)
            changes += 1
        out.append(sent)
        if sep: out.append(sep)
    return "".join(out), changes

def neutralize_result_claims_in_doc(data):
    if not isinstance(data, dict): return 0
    changes = 0
    def walk(value):
        nonlocal changes
        if isinstance(value, str):
            # سطور الكود مبيتحوّلش: الكود مش جملة بادعاء نتيجة.
            total = [0]

            def _clean(chunk):
                cleaned, n = neutralize_result_claims(chunk)
                total[0] += n
                return cleaned

            out = code_guard.map_prose(value, _clean)
            changes += total[0]
            return out
        if isinstance(value, list): return [walk(v) for v in value]
        if isinstance(value, dict): return {k: walk(v) for k, v in value.items()}
        return value
    for key in ("introduction", "conclusion", "practical_application", "individual_research"):
        if key in data: data[key] = walk(data[key])
    return changes
