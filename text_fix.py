"""Deterministic formatting fixes; never rewrite ordinary prose."""
import re

_NUMBERED = re.compile(r"^(\s*)([0-9٠-٩۰-۹]+)([.)、])\s+(.+?)\s*$")


def _digit(value):
    return int(value.translate(str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")))


def fix_list_numbering(text):
    if not isinstance(text, str) or not text:
        return text, 0
    lines = text.splitlines()
    numbered = []
    for i, line in enumerate(lines):
        match = _NUMBERED.match(line)
        if match:
            numbered.append((i, match, _digit(match.group(2))))
    if len(numbered) < 2:
        return text, 0
    # A closing explanatory sentence that starts with "1." is not a list item.
    valid = []
    for pos, (idx, match, number) in enumerate(numbered):
        body = match.group(4)
        if pos and (len(body.split()) > 10 or re.search(r"[،؛]", body)):
            continue
        valid.append((idx, match, number))
    if len(valid) < 2:
        return text, 0
    values = [x[2] for x in valid]
    if values == list(range(1, len(values) + 1)):
        return text, 0
    changed = 0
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
        if len(token) == 1 and token.isupper():
            return token
        removed += 1
        return ""
    result = _LATIN_TOKEN.sub(_replace, work)
    for idx, orig in enumerate(protected):
        result = result.replace("\uE000" + str(idx) + "\uE001", orig)
    result = re.sub(r"\s{2,}", " ", result)
    result = re.sub(r"\s+([،.؛:])", r"\1", result)
    return result.strip(), removed


def fix_stray_english(data):
    if not isinstance(data, dict):
        return 0
    changes = 0
    def walk(value):
        nonlocal changes
        if isinstance(value, str):
            cleaned, n = _strip_stray_english(value)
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
