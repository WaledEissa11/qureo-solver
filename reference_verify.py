# -*- coding: utf-8 -*-
"""reference_verify.py — المرجع لازم يتفتح فعلاً والصفحة تكون هي المصدر.

المشكلة اللي بيحلها: الفحص القديم كان بيسأل «الرابط بيردّ 200؟» وخلاص. صفحة
تسجيل دخول، أو صفحة 404 بترجع 200، أو الصفحة الرئيسية للموقع — كلها كانت
بتعدّي «متحقق». فالطالب يسلّم بحث مراجعه ميتة أو عناوينها مش مطابقة للروابط.

دلوقتي: HEAD الأول (أرخص طريقة نعرف بيها الرابط حي)، وبعده GET اللي بيجيب
المحتوى، مع متابعة التحويلات وبمدة قصيرة. وبعد كده بنطابق الكلمات المعبّرة في
العنوان اللي في المرجع مع عنوان الصفحة أو أول جزء من نصها. اللي مبيتطابقش
بيتشال من القايمة، ومبنخترعش مرجع بداله.

كل رابط بيتجاب مرة واحدة بس في الجولة الواحدة (كاش)، ومفيش إعادة محاولة على
نفس الرابط، والنداءات متباعدة شوية عن نفس الهوست.
"""
from __future__ import annotations

import re
import time
import urllib.parse

import requests

import sources as _sources
from source_check import DOI_RE, YEAR_RE, _is_public_http_url, dedupe, extract_locator

TIMEOUT = 6.0
MAX_BYTES = 400_000
UA = "Mozilla/5.0 (compatible; BahthLab/1.0; +https://github.com/WaledEissa11/qureo-solver)"

MIN_REFERENCES = 3
TOPUP_LIMIT = 8
MIN_MATCH = 0.6
MIN_MATCH_WORDS = 2
MIN_PAGE_TEXT = 120
MIN_GAP = 0.5

# علامات إن الصفحة مش صفحة مصدر: دخول، تحقق، 404 متخفي، صفحة رئيسية فاضية.
_BAD_TITLE_MARKERS = (
    "sign in", "signin", "log in", "login", "تسجيل الدخول", "دخول",
    "captcha", "just a moment", "access denied", "forbidden",
    "page not found", "not found", "404", "غير موجود", "الصفحة غير موجودة",
    "enable javascript", "enable cookies", "subscribe to continue",
    "are you a robot", "تحقق من أنك إنسان", "خطأ",
)

_TITLE_RE = re.compile(r"(?is)<title[^>]*>(.*?)</title>")
_DROP_BLOCKS_RE = re.compile(r"(?is)<(script|style|noscript|svg|head)\b.*?</\1>")
_TAG_RE = re.compile(r"(?s)<[^>]+>")
_ENTITY_RE = re.compile(r"&[a-zA-Z#0-9]{2,8};")

_LAST_HIT = {}
_CACHE = {}


def reset_cache():
    """كاش الروابط بيتفضّى في أول كل بحث، عشان الرابط يتجاب مرة واحدة بس."""
    _CACHE.clear()


# ------------------------------------------------------------------ الشبكة


def _head(url, timeout=TIMEOUT):
    return requests.head(url, timeout=timeout, allow_redirects=True,
                         headers={"User-Agent": UA, "Accept": "text/html,*/*"})


def _get(url, timeout=TIMEOUT):
    return requests.get(url, timeout=timeout, allow_redirects=True, stream=True,
                        headers={"User-Agent": UA, "Accept": "text/html,*/*"})


def _polite_wait(url):
    """مفيش دقّ على نفس الهوست: مسافة صغيرة بين كل طلبين."""
    try:
        from urllib.parse import urlsplit
        host = (urlsplit(url).hostname or "").lower()
    except Exception:
        host = ""
    if not host:
        return
    prev = _LAST_HIT.get(host)
    if prev is not None:
        wait = MIN_GAP - (time.time() - prev)
        if wait > 0:
            time.sleep(wait)
    _LAST_HIT[host] = time.time()


def _body_of(resp):
    """(content_type, text) من الرد، بحد أقصى MAX_BYTES."""
    headers = getattr(resp, "headers", None) or {}
    try:
        ctype = str(headers.get("Content-Type") or headers.get("content-type") or "").lower()
    except Exception:
        ctype = ""
    raw = getattr(resp, "content", None)
    if raw is None:
        try:
            raw = resp.read(MAX_BYTES)
        except Exception:
            raw = b""
    if isinstance(raw, bytes):
        raw = raw[:MAX_BYTES]
        text = raw.decode("utf-8", "replace")
    else:
        text = str(raw or "")[:MAX_BYTES]
    return ctype, text


CROSSREF_WORKS = "https://api.crossref.org/works/"


def _crossref_metadata(doi, timeout=None, cache=None):
    """بيانات الـDOI من السجل الرسمي (Crossref): العنوان والسنة.

    ده أهم من صفحة الناشر: صفحات كتير (زي دوريات بنك المعرفة) بترفض الفحص
    الآلي بـ403/429 أو بتقطع الاتصال، مع إن الـDOI نفسه مسجّل وموجود. السجل
    الرسمي بيردّ، فبنستخدمه كدليل أول للـDOI.
    """
    cache = _CACHE if cache is None else cache
    key = "crossref:" + doi
    if key in cache:
        return cache[key]
    url = CROSSREF_WORKS + urllib.parse.quote(doi, safe="/")
    result = {"status": "error"}
    try:
        _polite_wait(url)
        resp = requests.get(url, timeout=timeout or TIMEOUT,
                            headers={"User-Agent": UA, "Accept": "application/json"})
        if resp.status_code == 404:
            result = {"status": "not_found"}
        elif resp.status_code == 200:
            msg = (resp.json() or {}).get("message") or {}
            title = msg.get("title") or []
            if isinstance(title, list):
                title = title[0] if title else ""
            parts = ((msg.get("issued") or {}).get("date-parts") or [[None]])[0]
            year = str(parts[0]) if parts and parts[0] else ""
            result = {"status": "ok", "title": str(title or ""), "year": year}
    except Exception:
        result = {"status": "error"}
    cache[key] = result
    return result


def _fetch(url, cache=None, timeout=None):
    """بيرجّع نتيجة جلب الرابط، ومن الكاش لو اتجاب قبل كده في نفس الجولة."""
    cache = _CACHE if cache is None else cache
    if url in cache:
        return cache[url]
    result = _fetch_uncached(url, timeout=timeout)
    cache[url] = result
    return result


def _fetch_uncached(url, timeout=None):
    try:
        if not _is_public_http_url(url):
            return {"status": "blocked", "reason": "رابط محلي أو مش عام"}
    except requests.RequestException as exc:
        return {"status": "error", "reason": str(exc)[:120]}

    _polite_wait(url)

    # HEAD الأول: بيقول لنا الرابط حي ولا لأ من غير ما ننزّل صفحة.
    head_error = None
    try:
        head = _head(url, timeout=timeout or TIMEOUT)
        code = int(getattr(head, "status_code", 0) or 0)
        if code >= 400 and code not in (403, 405, 501):
            return {"status": "unverified", "http": code,
                    "reason": "الرابط بيرجّع %d" % code}
    except requests.RequestException as exc:
        head_error = exc

    # GET: هو اللي بيجيب المحتوى اللي بنطابق عليه العنوان.
    try:
        resp = _get(url, timeout=timeout or TIMEOUT)
    except requests.RequestException as exc:
        if head_error is not None:
            return {"status": "error", "reason": str(exc)[:120]}
        return {"status": "unverified",
                "reason": "الرابط مش بيفتح (%s)" % type(exc).__name__}

    code = int(getattr(resp, "status_code", 0) or 0)
    if code < 200 or code >= 300:
        # 403/429/5xx = الموقع بيرفض الفحص نفسه، والباقي = الرابط غلط.
        status = ("blocked" if (code in (401, 403, 405, 406, 429) or code >= 500)
                  else "unverified")
        return {"status": status, "http": code,
                "reason": "الرابط بيرجّع %d" % code}

    ctype, text = _body_of(resp)
    return {"status": "fetched", "http": code, "content_type": ctype,
            "final_url": str(getattr(resp, "url", url) or url), "html": text}


# ------------------------------------------------------------------ المطابقة


def _clean_text(html):
    text = _DROP_BLOCKS_RE.sub(" ", html or "")
    text = _TAG_RE.sub(" ", text)
    text = _ENTITY_RE.sub(" ", text)
    return " ".join(text.split())


def _page_parts(html):
    """(عنوان الصفحة، نصها). العنوان لوحده مش كفاية، والنص لوحده فيه قوايم."""
    title = ""
    match = _TITLE_RE.search(html or "")
    if match:
        title = _clean_text(match.group(1))
    return title, _clean_text(html)


def cited_title(ref):
    """العنوان اللي في المرجع نفسه (APA: المؤلف (السنة). العنوان. المصدر)."""
    text = str(ref or "").strip()
    text = re.sub(r"https?://\S+", " ", text)
    text = re.sub(r"10\.\d{4,9}/\S+", " ", text)
    match = YEAR_RE.search(text)
    rest = text[match.end():] if match else text
    rest = rest.strip(" .،:؛-")
    if not rest:
        return ""
    part = re.split(r"(?<=[.!?؟])\s|\s*[.؟!]\s*", rest)[0]
    return (part or rest).strip(" .،:؛-")


def _title_words(text):
    try:
        return _sources._keywords(text)
    except Exception:
        return {w for w in re.split(r"\W+", (text or "").lower()) if len(w) >= 3}


def _title_key(ref):
    """بصمة عنوان المرجع: نفس الكلمات بغض النظر عن الترتيب."""
    return " ".join(sorted(_title_words(cited_title(ref) or ref)))


def _looks_like_wrong_page(title, text):
    low_title = " ".join((title or "").lower().split())
    for marker in _BAD_TITLE_MARKERS:
        if marker in low_title:
            return True
    if len(text or "") < 400:
        low_text = " ".join((text or "").lower().split())
        for marker in _BAD_TITLE_MARKERS:
            if marker in low_text:
                return True
    return False


def _matches(ref, page_title, page_text):
    """(True/False، السبب). المطابقة على كلمات العنوان المعبّرة."""
    words = _title_words(cited_title(ref) or ref)
    if not words:
        return False, "مفيش عنوان أطابقه"
    haystack = " ".join(_sources._norm((page_title or "") + " " + (page_text or "")[:6000]).lower().split())
    hits = [w for w in words if w in haystack]
    ratio = len(hits) / float(len(words))
    if len(words) >= 3 and ratio >= 0.99:
        return True, "عنوان الصفحة فيه عنوان المرجع"
    # عنوان من كلمة واحدة معبّرة: مطابقتها كفاية
    if len(hits) >= min(MIN_MATCH_WORDS, len(words)) and ratio >= MIN_MATCH:
        return True, "الصفحة فيها %d من %d كلمات من العنوان" % (len(hits), len(words))
    return False, "الصفحة فيها %d بس من %d كلمات من العنوان" % (len(hits), len(words))


def _pdf_matches(ref, raw_text):
    """PDF: بنطابق كلمات العنوان على البايتات نفسها (أفضل جهد)."""
    words = _title_words(cited_title(ref) or ref)
    if not words:
        return False
    blob = " ".join(_sources._norm(raw_text or "").lower().split())
    hits = [w for w in words if w in blob]
    return len(hits) >= MIN_MATCH_WORDS and len(hits) / float(len(words)) >= MIN_MATCH


def check_ref(ref, cache=None, timeout=None):
    """نتيجة مرجع واحد: verified / unverified / blocked / error / no_locator."""
    kind, value = extract_locator(ref)
    if not kind:
        return {"ref": ref, "status": "no_locator", "reason": "مفيش رابط أو DOI للتحقق"}

    # الـDOI ممكن ييجي لوحده أو جوه رابط doi.org — الاتنين نتحقق منهم من السجل
    _m = DOI_RE.search(value or "")
    doi = _m.group(0).rstrip(".,;)»]") if _m else None
    if doi:
        meta = _crossref_metadata(doi, timeout=timeout, cache=cache)
        if meta.get("status") == "not_found":
            return {"ref": ref, "status": "unverified",
                    "reason": "الـDOI مش موجود في سجل Crossref"}
        if meta.get("status") == "ok" and meta.get("title"):
            ok, why = _matches(ref, meta["title"], meta["title"])
            if ok:
                return {"ref": ref, "status": "verified", "content_verified": True,
                        "final_url": "https://doi.org/" + doi,
                        "reason": "الـDOI مسجّل والعنوان مطابق (%s)" % why}
            return {"ref": ref, "status": "unverified",
                    "reason": "الـDOI مسجّل بس بيروح لعنوان تاني: %s"
                              % meta["title"][:60]}

    url = value if kind == "url" else "https://doi.org/" + value
    got = _fetch(url, cache, timeout=timeout)

    if got["status"] == "blocked":
        return {"ref": ref, "status": "blocked", "reason": got["reason"]}
    if got["status"] == "error":
        return {"ref": ref, "status": "error", "reason": got["reason"]}
    if got["status"] == "unverified":
        return {"ref": ref, "status": "unverified", "http": got.get("http"),
                "reason": got["reason"]}

    html = got.get("html") or ""
    ctype = got.get("content_type") or ""
    if "pdf" in ctype:
        if _pdf_matches(ref, html):
            return {"ref": ref, "status": "verified", "http": got.get("http"),
                    "final_url": got.get("final_url"), "content_verified": True,
                    "reason": "ملف PDF وفيه كلمات العنوان"}
        return {"ref": ref, "status": "unverified", "http": got.get("http"),
                "reason": "ملف PDF ومش لاقي فيه عنوان المرجع"}

    page_title, page_text = _page_parts(html)
    if len(page_text) < MIN_PAGE_TEXT:
        return {"ref": ref, "status": "unverified", "http": got.get("http"),
                "reason": "الصفحة فاضية أو مش صفحة مصدر"}
    if _looks_like_wrong_page(page_title, page_text):
        return {"ref": ref, "status": "unverified", "http": got.get("http"),
                "reason": "صفحة دخول أو صفحة خطأ، مش صفحة المصدر"}

    ok, why = _matches(ref, page_title, page_text)
    if ok:
        return {"ref": ref, "status": "verified", "http": got.get("http"),
                "final_url": got.get("final_url"), "content_verified": True,
                "reason": why}
    return {"ref": ref, "status": "unverified", "http": got.get("http"), "reason": why}


# ------------------------------------------------------------------ الجولة


def _default_finder(topic, subject, lang, limit):
    """مراجع حقيقية من قواعد بيانات (OpenAlex/Crossref). مفيش اختراع."""
    try:
        return _sources.find_references(topic or "", subject=subject or "",
                                        lang=lang or "العربية", limit=limit)
    except Exception:
        return []


def verify_references(refs, topic="", subject="", lang="العربية", cache=None,
                      finder=None, min_refs=MIN_REFERENCES, topup_limit=TOPUP_LIMIT):
    """بيفحص كل مرجع، بيشيل اللي مش متحقق، وبيكمّل من مصادر حقيقية لحد 3.

    مفيش أي مرجع بيتولد من الموديل هنا: التكميل بيجي من قواعد بيانات بس،
    والمرشح الجديد بيعدي على نفس الفحص. لو مفيش 3 متحققين، بيرجّع اللي
    اتأكد منهم وبس، والنداء بيرجّع العدّاد الحقيقي.
    """
    cache = {} if cache is None else cache
    wanted = dedupe([str(r).strip() for r in (refs or []) if str(r).strip()])
    details = [check_ref(r, cache) for r in wanted]

    verified = [d["ref"] for d in details if d["status"] == "verified"]
    unverified = [d for d in details if d["status"] == "unverified"]
    blocked = [d for d in details if d["status"] == "blocked"]
    errored = [d for d in details if d["status"] == "error"]
    no_locator = [d for d in details if d["status"] == "no_locator"]
    # خطأ شبكة (timeout/انقطاع) مش معناه إن المرجع مش موجود. اللي مش بيتحقق
    # منه بسبب الشبكة بيفضل في الورقة، وبيتسجّل «مش قادر أتحقق» عشان البوابة
    # والأدمن يشوفوه. قبل كده كان blip واحد عند الناشر بيشيل كل المراجع.
    dropped = unverified + blocked + no_locator
    could_not_check = [d["ref"] for d in errored]

    mode = "checked"
    if wanted and len(errored) == len(wanted):
        # مفيش اتصال خالص: مش معنى إن المراجع غلط، فمبنشيلهاش.
        mode = "offline"
    elif not wanted:
        mode = "empty"

    topped_up = []
    # التكميل بيتحسب على اللي هيفضل في الورقة (متحقق + خطأ شبكة)
    if mode == "checked" and len(dedupe(verified + could_not_check)) < min_refs:
        find = finder or _default_finder
        try:
            candidates = find(topic, subject, lang, topup_limit)
        except Exception:
            candidates = []
        seen = set(wanted)
        seen_titles = {_title_key(r) for r in verified}
        for cand in candidates or []:
            if len(verified) >= min_refs:
                break
            cand = str(cand or "").strip()
            if not cand or cand in seen:
                continue
            seen.add(cand)
            key = _title_key(cand)
            if key and key in seen_titles:
                continue  # نفس العنوان موجود بالفعل: مش مرجع جديد
            detail = check_ref(cand, cache)
            details.append(detail)
            if detail["status"] == "verified":
                verified.append(cand)
                topped_up.append(cand)
                if key:
                    seen_titles.add(key)

    return {
        "mode": mode,
        "verified": verified,
        "kept": dedupe(verified + could_not_check),
        "could_not_check": could_not_check,
        "dropped": dropped,
        "unverified": unverified,
        "blocked": blocked,
        "errored": errored,
        "no_locator": no_locator,
        "details": details,
        "candidates": len(wanted),
        "topped_up": topped_up,
        "content_verified": len(verified),
        "errors": len(errored),
    }
