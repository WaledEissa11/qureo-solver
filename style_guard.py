"""style_guard.py — كشف الأنماط اللي بتخلي النص يبان آلي، وإعادة صياغة مستهدفة.

مفيش أي اعتماد خارجي: تقسيم جمل، تكرار، عبارات جاهزة، نقاط في وسط النثر.
"""
import re

# عبارات جاهزة بقت بصمة للنص الآلي — بتتكشف وتتشال في إعادة الصياغة
BANNED_PHRASES = (
    "في ختام هذا البحث", "في ختام البحث", "من الجدير بالذكر", "لا يخفى على أحد",
    "سنتناول في هذا البحث", "يتناول هذا البحث", "يهدف هذا البحث إلى",
    "تجدر الإشارة إلى أن", "من نافلة القول", "في عصر التكنولوجيا", "في ظل التطور التكنولوجي المتسارع",
    "لا شك أن", "مما لا شك فيه", "كما نعلم جميعا", "كما نعلم جميعاً", "على سبيل المثال لا الحصر",
    "وهكذا نرى", "وفي النهاية يمكن القول", "خلاصة القول", "وعليه فإن",
)

SENTENCE_SPLIT = re.compile(r"(?<=[.!؟?؛])\s+|\n+")
BULLET_IN_PROSE = re.compile(r"^\s*(?:[-•*]|\d+[.)])\s+")
WORD = re.compile(r"[^\W\d_]+", re.UNICODE)


_DIAC = re.compile(r"[\u0610-\u061A\u064B-\u065F\u0670\u06D6-\u06ED]")


def _norm_with_map(text):
    """Normalize whitespace/diacritics and keep a map back to original offsets."""
    out, idx = [], []
    for i, ch in enumerate(str(text or "")):
        if _DIAC.match(ch) or ch == "\u0640":
            continue
        if ch.isspace():
            if out and out[-1] == " ":
                continue
            out.append(" ")
            idx.append(i)
            continue
        out.append(ch)
        idx.append(i)
    return "".join(out), idx


def locate(text, needle):
    """Find needle in text ignoring spacing and Arabic diacritics."""
    hay, idx = _norm_with_map(text)
    needle_norm, _ = _norm_with_map(needle)
    if not needle_norm or not hay:
        return None
    pos = hay.find(needle_norm)
    if pos < 0:
        return None
    return idx[pos], idx[pos + len(needle_norm) - 1] + 1


def replace_once(text, old, new):
    """Replace one occurrence, tolerating different spacing/diacritics."""
    span = locate(text, old)
    if span is None:
        return text, False
    start, end = span
    return text[:start] + str(new) + text[end:], True


def split_sentences(text):
    parts = [p.strip() for p in SENTENCE_SPLIT.split(str(text or ""))]
    return [p for p in parts if p]


def _norm(s):
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s]", " ", str(s or ""))).strip().lower()


def _opener(sentence, words=2):
    toks = WORD.findall(sentence)
    return " ".join(toks[:words])


def _tokens(s):
    return set(WORD.findall(_norm(s)))


def _jaccard(a, b):
    if not a or not b:
        return 0.0
    return len(a & b) / float(len(a | b))


PROSE_FIELDS = ("introduction", "conclusion", "practical_application")


def iter_prose(data):
    """Yield (label, text) for every prose block in a generated project."""
    for field in PROSE_FIELDS:
        text = data.get(field) or ""
        if text.strip():
            yield field, text
    for i, sec in enumerate(data.get("individual_research") or [], 1):
        for j, para in enumerate(sec.get("paragraphs") or [], 1):
            if str(para).strip():
                yield f"individual_research[{i}].paragraphs[{j}]", para


def find_ai_patterns(data):
    """Return a list of {where, kind, detail} for AI-shaped writing."""
    issues = []
    all_sentences = []
    for where, text in iter_prose(data):
        for sent in split_sentences(text):
            all_sentences.append((where, sent))
        for line in str(text).splitlines():
            if BULLET_IN_PROSE.match(line):
                issues.append({"where": where, "kind": "bullet_in_prose",
                               "detail": line.strip()[:80]})
                break

    lowered = [(w, s, s.casefold()) for w, s in all_sentences]
    for phrase in BANNED_PHRASES:
        for where, sent, low in lowered:
            if phrase in low:
                issues.append({"where": where, "kind": "banned_phrase", "detail": phrase})
                break

    openers = {}
    for where, sent in all_sentences:
        key = _opener(sent)
        if len(key.split()) < 2:
            continue
        openers.setdefault(key, []).append((where, sent))
    for key, hits in openers.items():
        if len(hits) > 1:
            issues.append({"where": hits[0][0], "kind": "repeated_opener",
                           "detail": f"{key} ({len(hits)}x)"})

    seen = []
    for where, sent in all_sentences:
        toks = _tokens(sent)
        if len(toks) < 4:
            continue
        for prev_toks, prev_where, prev_sent in seen:
            if _jaccard(toks, prev_toks) >= 0.8:
                issues.append({"where": where, "kind": "duplicate_sentence",
                               "detail": sent[:70]})
                break
        seen.append((toks, where, sent))

    return issues


def offending_sentences(data, issues, limit=12):
    """The sentences an editor should rewrite, de-duplicated."""
    wanted = [i["detail"] for i in issues
              if i["kind"] in ("banned_phrase", "duplicate_sentence", "bullet_in_prose")]
    # openers reused across the paper: keep the first, rewrite the copies
    repeated_openers = {}
    for where, text in iter_prose(data):
        for sent in split_sentences(text):
            key = _opener(sent)
            if len(key.split()) >= 2:
                repeated_openers.setdefault(key, []).append(sent)
    stale = set()
    for key, sents in repeated_openers.items():
        for sent in sents[1:]:
            stale.add(sent)

    out = []
    for where, text in iter_prose(data):
        for sent in split_sentences(text):
            low = sent.casefold()
            if (any(p in low for p in BANNED_PHRASES)
                    or sent in stale
                    or any(w and w in sent for w in wanted)):
                if sent not in out:
                    out.append(sent)
    return out[:limit]


def apply_rewrites(data, mapping):
    """Put rewritten sentences back where they came from."""
    if not mapping:
        return 0
    changed = 0
    for field in PROSE_FIELDS:
        text = data.get(field)
        if not text:
            continue
        new_text = str(text)
        for old, new in mapping.items():
            if old and new:
                new_text, did = replace_once(new_text, old, new)
                changed += 1 if did else 0
        data[field] = new_text
    for sec in data.get("individual_research") or []:
        paras = sec.get("paragraphs") or []
        for idx, para in enumerate(paras):
            new_para = str(para)
            for old, new in mapping.items():
                if old and new:
                    new_para, did = replace_once(new_para, old, new)
                    changed += 1 if did else 0
            paras[idx] = new_para
        sec["paragraphs"] = paras
    return changed


def summarise(issues):
    kinds = {}
    for issue in issues:
        kinds[issue["kind"]] = kinds.get(issue["kind"], 0) + 1
    return kinds
