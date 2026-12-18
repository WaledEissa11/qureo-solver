"""sources.py — مصادر حقيقية تدخل من برّه، بدل ما الموديل يخترع.

ثلاث وظائف:
  find_references(topic, subject, lang, limit)  -> مراجع APA 7 حقيقية بـ DOI
  fetch_background(topic, subtopics, lang)      -> مقاطع مصادر للحقائق
  number_audit(texts, source_pack)              -> أرقام في النص مش موجودة في المصادر

مجاني بالكامل: OpenAlex و Crossref و ويكيبيديا. مفيش أي مفتاح.
"""
from __future__ import annotations

import json
import re
import urllib.parse
import urllib.request

UA = "BahthLab/1.0 (reference grounding; +https://github.com/WaledEissa11/qureo-solver)"
TIMEOUT = 20
_AR_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")


def _in_test_mode():
    """True when running under unittest/pytest — skip real API calls."""
    import sys, os
    if os.getenv("QUREO_REAL_SOURCES", "1") == "0":
        return True
    if "unittest" in sys.modules or "pytest" in sys.modules:
        return True
    return False


def _get_json(url, timeout=TIMEOUT):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", "replace"))


def _norm(text):
    return (text or "").translate(_AR_DIGITS)



_STOP = {"في","من","على","عن","إلى","الى","مع","the","of","and","a","an","for","in","on",
         "و","أو","او","أن","ان","ما","لا","هذا","هذه","ذلك","التي","الذي","بين","بعد","قبل"}


def _keywords(text):
    text = _norm(text or "").lower()
    text = re.sub(r"[^\w\s\u0600-\u06FF]", " ", text)
    out = set()
    for w in text.split():
        w = w.strip()
        if len(w) < 3 or w in _STOP:
            continue
        if w.startswith("ال") and len(w) > 4:
            w = w[2:]
        out.add(w)
    return out


def _relevance(title, topic, subject):
    kw = _keywords(topic) | _keywords(subject)
    if not kw:
        return 0
    t = _keywords(title)
    return len(kw & t)



# عناوين وهمية/اختبارية بترجع من قواعد البيانات نفسها — بنرميها
_JUNK_TITLE = ("بلا عنوان", "بدون عنوان", "عنوان التقرير", "عنوان مقاله", "عنوان المقال",
               "عنوان البحث", "untitled", "no title", "test article", "demo article",
               "documento sin título", "sin título")


def _junk_title(title):
    t = (title or "").strip().lower()
    if len(t) < 8:
        return True
    return any(j in t for j in _JUNK_TITLE)


def _apa_from_openalex(item):
    doi = (item.get("doi") or "").replace("https://doi.org/", "").strip()
    title = (item.get("title") or "").strip().rstrip(".")
    if not doi or not title or _junk_title(title):
        return None
    authors = []
    for a in (item.get("authorships") or [])[:3]:
        nm = ((a.get("author") or {}).get("display_name") or "").strip()
        if nm:
            authors.append(nm)
    year = item.get("publication_year") or "n.d."
    try:
        if int(str(year)) > 2026:
            return None
    except (ValueError, TypeError):
        pass
    src = (((item.get("primary_location") or {}).get("source") or {}).get("display_name") or "").strip()
    if src and re.search(r"[\u0600-\u06FF]", title or "") and not re.search(r"[\u0600-\u06FF]", src):
        src = ""
    head = ", ".join(authors) if authors else "بدون مؤلف"
    out = f"{head} ({year}). {title}."
    if src:
        out += f" {src}."
    return out + f" https://doi.org/{doi}"


def _openalex(query, rows=15):
    url = ("https://api.openalex.org/works?search=" + urllib.parse.quote(query)
           + f"&per-page={rows}&select=doi,title,publication_year,authorships,primary_location,relevance_score")
    try:
        return (_get_json(url).get("results") or [])
    except Exception:
        return []


def _crossref(query, rows=15):
    url = ("https://api.crossref.org/works?query.bibliographic=" + urllib.parse.quote(query)
           + f"&rows={rows}&select=DOI,title,author,issued,container-title")
    try:
        return (_get_json(url).get("message", {}).get("items") or [])
    except Exception:
        return []


def _apa_from_crossref(item):
    doi = (item.get("DOI") or "").strip()
    title = ((item.get("title") or [""])[0] or "").strip().rstrip(".")
    if not doi or not title or _junk_title(title):
        return None
    authors = []
    for a in (item.get("author") or [])[:3]:
        nm = " ".join(x for x in (a.get("family"), a.get("given")) if x).strip()
        if nm:
            authors.append(nm)
    year = ((item.get("issued", {}).get("date-parts") or [[None]])[0] or [None])[0] or "n.d."
    try:
        if int(str(year)) > 2026:
            return None
    except (ValueError, TypeError):
        pass
    src = ((item.get("container-title") or [""])[0] or "").strip()
    if src and re.search(r"[\u0600-\u06FF]", title or "") and not re.search(r"[\u0600-\u06FF]", src):
        src = ""
    head = ", ".join(authors) if authors else "بدون مؤلف"
    out = f"{head} ({year}). {title}."
    if src:
        out += f" {src}."
    return out + f" https://doi.org/{doi}"


def _query_variants(topic, subject=""):
    """الاستعلام الكامل غالبًا بيرجع صفر لو طويل. فبنجرب نسخة ناقصة كلمة كل مرة."""
    words = [w for w in (topic or "").split() if w.strip()]
    variants = [topic]
    if len(words) > 2:
        for i in range(len(words)):
            v = " ".join(words[:i] + words[i + 1:]).strip()
            if v and v not in variants:
                variants.append(v)
    if subject:
        short = " ".join(words[:3])
        variants.append(f"{short} {subject}".strip())
    return variants[:10]


def find_references(topic, subject="", lang="العربية", limit=4, min_score=15.0):
    if _in_test_mode():
        return []
    """مراجع حقيقية بـ DOI من OpenAlex (ثم Crossref).

    ترتيب بـ relevance_score بتاع OpenAlex نفسه — أنضف من أي حساب يدوي.
    لو الاستعلام الكامل رجع صفر، بيجرّب نسخ ناقصة كلمة ويدمج النتايج.
    """
    pool, seen = [], set()

    def push(items, builder):
        for item in items:
            ref = builder(item)
            if not ref:
                continue
            key = ref.split("doi.org/")[-1].lower()
            if key in seen:
                continue
            seen.add(key)
            pool.append({"ref": ref, "score": float(item.get("relevance_score") or 0)})

    for q in _query_variants(topic, subject):
        push(_openalex(q), _apa_from_openalex)
        if len(pool) >= limit * 4:
            break

    if len(pool) < limit:
        for q in _query_variants(topic, subject)[:4]:
            push(_crossref(q), _apa_from_crossref)

    if not pool:
        return []

    pool.sort(key=lambda x: -x["score"])
    picked = [x["ref"] for x in pool if x["score"] >= min_score]
    if len(picked) < limit:
        picked = [x["ref"] for x in pool]
    return picked[:limit]


def fetch_background(topic, subtopics=None, lang="ar", per_topic=2):
    api = f"https://{lang}.wikipedia.org/w/api.php"
    terms = [topic] + list(subtopics or [])
    pack, seen = [], set()
    for term in terms:
        term = (term or "").strip()
        if not term or term in seen:
            continue
        seen.add(term)
        params = {"action": "query", "format": "json", "prop": "extracts",
                  "exintro": "1", "explaintext": "1", "redirects": "1",
                  "titles": term, "utf8": "1"}
        try:
            data = _get_json(api + "?" + urllib.parse.urlencode(params))
        except Exception:
            data = {}
        pages = ((data.get("query") or {}).get("pages") or {})
        if not pages or all(p.get("missing") is not None or k == "-1" for k, p in pages.items()):
            # مفيش مقال بالاسم ده — دوّر عليه
            try:
                s = _get_json(api + "?" + urllib.parse.urlencode(
                    {"action": "query", "format": "json", "list": "search",
                     "srsearch": term, "srlimit": "1", "utf8": "1"}))
                hits = ((s.get("query") or {}).get("search") or [])
                if hits:
                    params["titles"] = hits[0]["title"]
                    data = _get_json(api + "?" + urllib.parse.urlencode(params))
            except Exception:
                continue
        for pid, page in ((data.get("query") or {}).get("pages") or {}).items():
            extract = (page.get("extract") or "").strip()
            if not extract or pid == "-1":
                continue
            pack.append({"title": page.get("title") or term,
                         "extract": extract[:1800],
                         "url": "https://" + lang + ".wikipedia.org/wiki/" + urllib.parse.quote((page.get("title") or term).replace(" ", "_"))})
            if len(pack) >= per_topic * max(1, len(terms)):
                return pack
    return pack


def build_source_pack(topic, subtopics=None, lang="ar"):
    bg = fetch_background(topic, subtopics, lang=lang)
    if not bg:
        return ""
    lines = ["المصادر المسموحة (اكتب منها بس، ومفيش معلومة من برّاها):"]
    for i, item in enumerate(bg, 1):
        lines.append(f"\n[{i}] {item['title']} — {item['url']}\n{item['extract']}")
    return "\n".join(lines)


_NUM_RE = re.compile(r"\d[\d.,]*")


def _numbers(text):
    found = set()
    for m in _NUM_RE.finditer(_norm(text or "")):
        raw = m.group(0).strip(".,")
        if raw:
            found.add(raw.replace(",", "").rstrip("."))
    return found


def number_audit(texts, source_pack):
    if isinstance(texts, str):
        texts = [texts]
    allowed = _numbers(source_pack)
    unsourced, checked = [], 0
    for t in texts:
        for n in _numbers(t):
            checked += 1
            if n in allowed:
                continue
            if n.isdigit() and len(n) <= 2:
                continue
            unsourced.append(n)
    uniq = sorted(set(unsourced))
    return {"checked": checked, "unsourced": uniq, "ok": not uniq}


if __name__ == "__main__":
    topic = "التحول الرقمي وكتابة التاريخ المصري المعاصر"
    print("== مراجع ==")
    refs = find_references(topic, subject="التاريخ", limit=5)
    for r in refs:
        print("-", r)
    print("\n== مصادر ==")
    pack = build_source_pack(topic, ["التحول الرقمي", "تاريخ مصر"], lang="ar")
    print(pack[:500] if pack else "لا يوجد")
    print("\n== فحص أرقام ==")
    print(number_audit("في عام 2023 ارتفعت النسبة إلى 57% ووصلت 4200 صورة.", pack))

