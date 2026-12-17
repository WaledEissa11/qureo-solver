"""Transparent editorial heuristics. These flag patterns, not AI authorship."""
import re
import unicodedata

BANNED = ("من الجدير بالذكر", "لا شك أن", "لا يخفى على أحد", "تجدر الإشارة إلى أن",
          "في ختام هذا البحث", "خلاصة القول", "مما لا شك فيه", "سنتناول في هذا البحث")
TEXT_FIELDS = ("introduction", "conclusion", "practical_application")


def _texts(data):
    if isinstance(data, str):
        return [data]
    if isinstance(data, dict):
        out = [str(data.get(k) or "") for k in TEXT_FIELDS]
        for sec in data.get("individual_research") or []:
            if isinstance(sec, dict):
                out.extend(str(x) for x in (sec.get("paragraphs") or []))
                out.extend(str(x) for x in (sec.get("key_points") or []))
        return out
    return []


def find_ai_patterns(data):
    issues = []
    for text in _texts(data):
        for phrase in BANNED:
            if phrase in text:
                issues.append({"kind": "banned_phrase", "phrase": phrase, "text": text})
        if re.search(r"(?:^|\n)\s*[-*•]\s+", text):
            issues.append({"kind": "bullet_in_prose", "text": text})
        sentences = [s.strip() for s in re.split(r"(?<=[.!؟])\s+", text) if s.strip()]
        openers = {}
        for sentence in sentences:
            words = sentence.split()
            if len(words) >= 3:
                opener = " ".join(words[:2])
                openers.setdefault(opener, []).append(sentence)
        for opener, matches in openers.items():
            if len(matches) > 1:
                for sentence in matches[1:]:
                    issues.append({"kind": "repeated_opener", "opener": opener, "sentence": sentence, "text": text})
    return issues


def offending_sentences(data, issues):
    return list(dict.fromkeys(i.get("sentence") or i.get("phrase") for i in issues
                              if i.get("sentence") or i.get("phrase")))


def _norm(value):
    value = unicodedata.normalize("NFKC", str(value or ""))
    value = "".join(ch for ch in value if unicodedata.category(ch) != "Mn")
    return re.sub(r"\s+", " ", value).strip()


def _replace_normalized(text, old, new):
    if old in text:
        return text.replace(old, new)
    # Build a normalized-character map so spacing/diacritic variants can be
    # replaced without changing unrelated surrounding text.
    norm_chars, spans = [], []
    for index, char in enumerate(text):
        folded = unicodedata.normalize("NFKC", char)
        folded = "".join(c for c in folded if unicodedata.category(c) != "Mn")
        for c in folded:
            if c.isspace():
                if norm_chars and norm_chars[-1] != " ":
                    norm_chars.append(" "); spans.append((index, index + 1))
            else:
                norm_chars.append(c); spans.append((index, index + 1))
    haystack = "".join(norm_chars).strip()
    needle = _norm(old)
    pos = haystack.find(needle)
    if pos < 0 or not needle:
        return text
    begin = spans[pos][0]
    finish = spans[pos + len(needle) - 1][1]
    return text[:begin] + new + text[finish:]


def _rewrite(value, mapping, count):
    if isinstance(value, str):
        for old, new in mapping.items():
            updated = _replace_normalized(value, str(old), str(new))
            if updated != value:
                count[0] += 1
                value = updated
        return value
    if isinstance(value, list):
        return [_rewrite(v, mapping, count) for v in value]
    if isinstance(value, dict):
        return {k: _rewrite(v, mapping, count) for k, v in value.items()}
    return value


def apply_rewrites(data, mapping):
    if not isinstance(data, dict) or not isinstance(mapping, dict):
        return 0
    count = [0]
    updated = _rewrite(data, mapping, count)
    data.clear(); data.update(updated)
    return count[0]


def summarise(issues):
    counts = {}
    for issue in issues or []:
        kind = issue.get("kind", "other")
        counts[kind] = counts.get(kind, 0) + 1
    return counts
