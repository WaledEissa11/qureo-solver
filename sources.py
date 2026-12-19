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


# قواعد البيانات بترجع حروف عربية بصيغ فارسية/ملتصقة وحركات، فالمطابقة بتفشل
# من غير تطبيع. ی/ي و ک/ك و ة/ه هي أكتر حاجة بتكسر البحث.
_AR_FOLD = str.maketrans({
    "\u0623": "\u0627", "\u0625": "\u0627", "\u0622": "\u0627", "\u0671": "\u0627",
    "\u06CC": "\u064A", "\u0649": "\u064A", "\u0626": "\u064A",
    "\u0624": "\u0648", "\u06A9": "\u0643", "\u06AA": "\u0643",
    "\u0629": "\u0647", "\u06C0": "\u0647", "\u06C0": "\u0647",
})
_DIACRITICS = re.compile(r"[\u0610-\u061A\u064B-\u065F\u0670\u06D6-\u06ED\u0640]")


# ---------------- طبقة الشبكة: تهدئة + إعادة محاولة + كاش ----------------
# OpenAlex وCrossref بيرجّعوا 429 لو ضربتهم بسرعة. النداء العادي (بلا مفتاح)
# لـ OpenAlex عنده ميزانية يومية مشتركة للـ IP كله، وبتخلص. لما بيحصل ده
# القديم كان بيرجّع قائمة فاضية في صمت — يعني بحث من غير مراجع حقيقية
# والنموذج يخترعها. دلوقتي بنفصل بين "مفيش نتائج" و"المصدر رفض".

import os
import time

_CACHE = {}
_LAST_CALL = {}
# OpenAlex بيسمح بمفتاح مجاني (openalex.org/settings/api) — لو موجود بنستخدمه.
OPENALEX_KEY = os.getenv("OPENALEX_API_KEY", "").strip()
# Crossref بيطلب إيميل في الـ User-Agent عشان تدخل الـ polite pool.
MAILTO = os.getenv("BAHTHLAB_MAILTO", "").strip() or "bahthlab@example.com"

_MIN_GAP = {"openalex": 1.0, "crossref": 0.4, "wikipedia": 0.3}
_RETRY_WAITS = (2, 6)

# مصدر رفض مرة في الجلسة دي مش بنضرب عليه تاني — 26 ثانية انتظار لكل
# موضوع بتخلي التوليد يعلّق بدل ما يكمل بمصدر تاني.
_DEAD = {}


class SourceError(Exception):
    """فشل من المصدر نفسه (429/شبكة) — مش 'مفيش نتائج'."""


def _throttle(host):
    gap = _MIN_GAP.get(host, 1.0)
    prev = _LAST_CALL.get(host, 0.0)
    wait = gap - (time.time() - prev)
    if wait > 0:
        time.sleep(wait)
    _LAST_CALL[host] = time.time()


def _get_json(url, timeout=TIMEOUT, host="openalex"):
    """GET مع تهدئة وإعادة محاولة. بيرفع SourceError لو المصدر رفض فعلًا."""
    if url in _CACHE:
        return _CACHE[url]
    if _DEAD.get(host):
        raise SourceError(f"{host} مرفوض في الجلسة دي: {_DEAD[host]}")
    last = None
    for attempt in range(len(_RETRY_WAITS) + 1):
        _throttle(host)
        req = urllib.request.Request(
            url, headers={"User-Agent": UA, "Accept": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = json.loads(resp.read().decode("utf-8", "replace"))
            _CACHE[url] = data
            return data
        except urllib.error.HTTPError as e:
            last = e
            # 429/403/5xx = المصدر رفض؛ نستنى ونحاول تاني
            if e.code in (403, 429, 500, 502, 503, 504) and attempt < len(_RETRY_WAITS):
                time.sleep(_RETRY_WAITS[attempt])
                continue
            if e.code in (401, 403, 429):
                _DEAD[host] = f"HTTP {e.code}"
            raise SourceError(f"HTTP {e.code} من {host}") from e
        except Exception as e:  # شبكة/مهلة
            last = e
            if attempt < len(_RETRY_WAITS):
                time.sleep(_RETRY_WAITS[attempt])
                continue
            raise SourceError(f"{type(e).__name__} من {host}") from e
    raise SourceError(str(last))


def _norm(text):
    """توحيد الأرقام والحروف والحركات قبل أي مطابقة."""
    text = (text or "").translate(_AR_DIGITS)
    text = _DIACRITICS.sub("", text)
    return text.translate(_AR_FOLD)



_STOP = {"في","من","على","عن","إلى","الى","مع","the","of","and","a","an","for","in","on",
         "و","أو","او","أن","ان","ما","لا","هذا","هذه","ذلك","التي","الذي","بين","بعد","قبل"}


# كلمات بتتكرر في كل عنوان أكاديمي عربي ومش بتحدد موضوع: "دور"، "أثر"، "دراسة".
# لو سيبناها، أي عنوان فيه "دور ... في مصر" بيتطابق مع أي موضوع عن مصر.
_TITLE_BOILER = {"دور", "اثر", "دراسه", "تحليل", "مقارنه", "تقييم", "واقع", "ملامح",
                 "مظاهر", "اشكاليه", "تطوير", "توظيف", "نحو", "حول", "خلال", "ضوء",
                 "منظور", "قراءه", "اضاءات", "معالم", "تجليات", "ابعاد", "مستقبل",
                 "استخدام", "تاثير", "فاعليه", "اسهام", "رؤيه",
                 "فرص", "تحديات", "معوقات", "متطلبات", "اساليب", "برنامج", "تصور"}


_STOP_FOLDED = None


def _stopwords():
    """_STOP متعرّفة قبل _norm، فبنطبق التطبيع عليها مرة واحدة هنا."""
    global _STOP_FOLDED
    if _STOP_FOLDED is None:
        _STOP_FOLDED = {_norm(w) for w in _STOP}
    return _STOP_FOLDED


# حروف الجر والعطف بتلزق بالكلمة في العناوين العربية: "الشعر والنثر"،
# "الفرص والتحديات". من غير ما نفكّها، "والنثر" مش هيتطابق مع "النثر" أبدًا،
# والكلمة النادرة اللي بتحدد الموضوع بتضيع. بنفكّ "وال/بال/كال/فال/لل/ال" بس —
# مش أي "و" — عشان "وطن" ما تبقاش "طن".
_PREFIXES = ("وال", "بال", "كال", "فال", "لل", "ال")


def _canon(w):
    for _ in range(2):
        for p in _PREFIXES:
            if w.startswith(p) and len(w) - len(p) >= 3:
                w = w[len(p):]
                break
        else:
            # "وصورة" = و + صورة. بنفكّ الواو لو الباقي ٤ حروف على الأقل،
            # عشان "وطن" ما تبقاش "طن".
            if w.startswith("و") and len(w) - 1 >= 4:
                w = w[1:]
                continue
            break
    return w


def _keywords(text):
    text = _norm(text or "").lower()
    text = re.sub(r"[^\w\s\u0600-\u06FF]", " ", text)
    out = set()
    for w in text.split():
        w = _canon(w.strip())
        if len(w) < 3 or w in _stopwords():
            continue
        out.add(w)
    return out


def _relevance(title, topic, subject):
    kw = _keywords(topic) | _keywords(subject)
    if not kw:
        return 0
    t = _keywords(title)
    return len(kw & t)


def _topic_terms(topic, subject=""):
    """كلمات الموضوع الحقيقية — بعد شيل حشو العناوين. دي اللي بنقيس بيها."""
    terms = _keywords(topic) - _TITLE_BOILER
    return terms or _keywords(topic)


def _coverage(title, topic, subject=""):
    """كام من كلمات الموضوع الحقيقية ظهرت في العنوان: (نسبة، عدد).

    relevance_score بتاع OpenAlex رقم نسبي مش جودة — عنوان تاني خالص بياخد 30.
    النسبة دي هي اللي بتفرّق بين مصدر عن الموضوع ومصدر ملوش علاقة.
    """
    terms = _topic_terms(topic, subject)
    if not terms:
        return 0.0, 0
    hit = terms & _keywords(title)
    return len(hit) / len(terms), len(hit)


# أقل قبول: كلمتين حقيقيتين على الأقل، ويغطّوا 45% من كلمات الموضوع.
_MIN_HIT = 2
_MIN_COV = 0.45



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


def _openalex(query, rows=20):
    """OpenAlex. بيرفع SourceError لو المصدر رفض (ميزانية/مفتاح)."""
    url = ("https://api.openalex.org/works?search=" + urllib.parse.quote(query)
           + f"&per-page={rows}&select=doi,title,publication_year,authorships,primary_location,relevance_score")
    if OPENALEX_KEY:
        url += "&api_key=" + urllib.parse.quote(OPENALEX_KEY)
    data = _get_json(url, host="openalex")
    return data.get("results") or []


def _crossref(query, rows=20):
    """Crossref. مش بيحتاج مفتاح، وبيرفض لو ضربته بسرعة — بنستنى ونعيد."""
    url = ("https://api.crossref.org/works?query.bibliographic=" + urllib.parse.quote(query)
           + f"&rows={rows}&select=DOI,title,author,issued,container-title"
           + "&mailto=" + urllib.parse.quote(MAILTO))
    data = _get_json(url, host="crossref")
    return (data.get("message") or {}).get("items") or []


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
    """صيغ استعلام من الأقوى للأضعف.

    OpenAlex بيعمل مطابقة على كل الكلمات، فالموضوع الطويل بيرجع صفر أو نتيجة
    واحدة. المشكلة إن حذف كلمة واحدة مش كفاية: "دور مصر في دعم حركات التحرر
    العربي" لازم يوصل لـ"دعم حركات التحرر" (حذف ٣ كلمات) عشان يلاقي حاجة.

    فبنولّد كل النوافذ المتجاورة (٣ كلمات وأكتر) ونرتّبها بعدد كلمات الموضوع
    الحقيقية اللي فيها. النافذة اللي فيها كلمات حقيقية أكتر بتتقدّم.
    """
    words = [w for w in (topic or "").split() if w.strip()]
    terms = _topic_terms(topic, subject)
    cand = {}

    def add(q):
        q = " ".join(q).strip()
        if len(q.split()) >= 2 and q not in cand:
            cand[q] = len(_keywords(q) & terms)

    add(words)
    if subject:
        add(words[:3] + [subject])

    n = len(words)
    for size in range(min(5, n - 1), 2, -1):
        for i in range(0, n - size + 1):
            add(words[i:i + size])

    # حذف كلمة واحدة لسه مفيد لما الموضوع قصير
    if n <= 3:
        for i in range(n):
            add(words[:i] + words[i + 1:])

    ranked = sorted(cand.items(), key=lambda kv: (-kv[1], -len(kv[0].split())))
    return [q for q, _ in ranked[:8]]


def _idf_weights(titles, terms):
    """وزن كل كلمة موضوع بحسب ندرتها في العناوين اللي رجعت.

    "شعر" بتظهر في نص عناوين الشعر، فوزنها قليل. "وطن" بتظهر في القليل،
    فوزنها عالي. من غير الوزن ده، عنوان عن "الصورة الأدبية في النثر" بيعدّي
    على موضوع "صورة الوطن في الشعر والنثر" وهو مالوش علاقة بالوطن.
    """
    if not titles:
        return {t: 1.0 for t in terms}
    n = len(titles)
    w = {}
    for t in terms:
        df = sum(1 for title in titles if t in _keywords(title))
        w[t] = max(0.05, (n - df + 0.5) / (n + 0.5))
    return w


def find_references_ex(topic, subject="", lang="العربية", limit=5):
    """مراجع حقيقية بـ DOI، مرتّبة بصلتها الفعلية بالموضوع.

    status:
      ok          — لقينا مراجع متحقق منها
      no_match    — المصادر ردّت، بس مفيش حاجة على الموضوع ده
      unavailable — كل المصادر رفضت (ميزانية/شبكة) — مش نفس "مفيش نتائج"
    """
    if _in_test_mode():
        return {"refs": [], "status": "unavailable", "reason": "test mode",
                "providers": {}}

    cands, seen = [], set()
    providers = {"crossref": "not tried", "openalex": "not tried"}
    errors = []

    def collect(items, builder, name):
        for item in items:
            ref = builder(item)
            if not ref:
                continue
            key = ref.split("doi.org/")[-1].lower()
            if key in seen:
                continue
            raw_title = item.get("title")
            if isinstance(raw_title, list):
                raw_title = raw_title[0] if raw_title else ""
            title = (raw_title or "").strip()
            if not title:
                continue
            seen.add(key)
            cands.append({"ref": ref, "title": title, "src": name,
                          "score": float(item.get("relevance_score") or 0)})

    variants = _query_variants(topic, subject)

    # Crossref الأول: بلا مفتاح وبلا ميزانية يومية.
    for q in variants:
        try:
            collect(_crossref(q), _apa_from_crossref, "crossref")
            providers["crossref"] = "ok"
        except SourceError as e:
            providers["crossref"] = "rejected"
            errors.append(str(e))
            break
        if len(cands) >= limit * 8:
            break

    # OpenAlex بعده: ترتيبه أدق، بس محتاج مفتاح أو ميزانية متاحة.
    if len(cands) < limit * 8:
        for q in variants[:5]:
            try:
                collect(_openalex(q), _apa_from_openalex, "openalex")
                providers["openalex"] = "ok"
            except SourceError as e:
                providers["openalex"] = "rejected"
                errors.append(str(e))
                break

    if not cands:
        if providers["crossref"] == "rejected" and providers["openalex"] == "rejected":
            return {"refs": [], "status": "unavailable",
                    "reason": "؛ ".join(errors[:2]) or "كل المصادر رفضت",
                    "providers": providers}
        return {"refs": [], "status": "no_match",
                "reason": "مفيش مصادر على الموضوع ده في Crossref/OpenAlex",
                "providers": providers}

    terms = _topic_terms(topic, subject)
    weights = _idf_weights([c["title"] for c in cands], terms)
    total = sum(weights.values()) or 1.0

    # درجتين. الأولى: العنوان بيغطي ٣ كلمات على الأقل من الموضوع — دي المصادر
    # اللي على نفس الموضوع بالظبط. التانية: كلمتين — قريبة بس ممكن تكون عن
    # حاجة تانية. بنملأ بالأولى الأول، وبعدين التانية بالترتيب، عشان البحث
    # محتاج ٥-٦ مراجع مش ٢. اللي تحت الاتنين دول مابيدخلش خالص.
    strict_need = min(3, len(terms)) if terms else _MIN_HIT

    scored = []
    for c in cands:
        hit = terms & _keywords(c["title"])
        if len(hit) < _MIN_HIT:
            continue
        cov = sum(weights[t] for t in hit) / total
        if cov < _MIN_COV:
            continue
        scored.append({"ref": c["ref"], "title": c["title"], "cov": cov,
                       "hit": len(hit), "src": c["src"], "score": c["score"]})

    key = lambda x: (-x["cov"], -x["hit"], -x["score"])
    kept = (sorted([x for x in scored if x["hit"] >= strict_need], key=key)
            + sorted([x for x in scored if x["hit"] < strict_need], key=key))

    if not kept:
        return {"refs": [], "status": "no_match",
                "reason": "المصادر رجعت نتايج بس مفيش حاجة على الموضوع ده",
                "providers": providers, "found": len(cands)}

    kept.sort(key=lambda x: (-x["cov"], -x["hit"], -x["score"]))
    # نفس الورقة بتيجي من ناشرين بـ DOI مختلف — العنوان المطبّع بيمسكها
    out, titles = [], set()
    for x in kept:
        tkey = " ".join(sorted(_keywords(x["title"])))
        if tkey in titles:
            continue
        titles.add(tkey)
        out.append(x["ref"])
        if len(out) >= limit:
            break
    return {"refs": out, "status": "ok",
            "reason": "", "providers": providers, "found": len(kept)}


def find_references(topic, subject="", lang="العربية", limit=5, min_score=None):
    """مراجع حقيقية بـ DOI، مفلترة على صلة فعلية بالموضوع."""
    return find_references_ex(topic, subject=subject, lang=lang, limit=limit)["refs"]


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
            data = _get_json(api + "?" + urllib.parse.urlencode(params), host="wikipedia")
        except Exception:
            data = {}
        pages = ((data.get("query") or {}).get("pages") or {})
        if not pages or all(p.get("missing") is not None or k == "-1" for k, p in pages.items()):
            # مفيش مقال بالاسم ده — دوّر عليه
            try:
                s = _get_json(api + "?" + urllib.parse.urlencode(
                    {"action": "query", "format": "json", "list": "search",
                     "srsearch": term, "srlimit": "1", "utf8": "1"}), host="wikipedia")
                hits = ((s.get("query") or {}).get("search") or [])
                if hits:
                    params["titles"] = hits[0]["title"]
                    data = _get_json(api + "?" + urllib.parse.urlencode(params), host="wikipedia")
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

