"""source_check.py — التحقق من المراجع قبل عرض البحث.

يفحص قابلية الوصول إلى URL/DOI فقط. نجاح HTTP لا يثبت أن محتوى المصدر يدعم الادعاء.
"""
import re
from concurrent.futures import ThreadPoolExecutor

import requests

DOI_RE = re.compile(r"10\.\d{4,9}/[-._;()/:A-Za-z0-9]+")
URL_RE = re.compile(r"https?://[^\s\"'<>]+")
YEAR_RE = re.compile(r"\((?:19|20)\d{2}[a-z]?\)")

TIMEOUT = 6.0
# 403/429/5xx = الموقع بيرفض الفحص الآلي أو تعبان دلوقتي، مش إن المرجع ميت.
BLOCKED_CODES = {401, 403, 405, 406, 429}
UA = "BahthLab/1.0 (reference verification; local app)"


def extract_locator(ref):
    """Return (kind, value) where kind is 'url', 'doi' or None."""
    text = str(ref or "")
    m = URL_RE.search(text)
    if m:
        return "url", m.group(0).rstrip(".,;)»]")
    m = DOI_RE.search(text)
    if m:
        return "doi", m.group(0).rstrip(".,;)»]")
    return None, None


def check_one(ref, timeout=TIMEOUT):
    kind, value = extract_locator(ref)
    if not kind:
        return {"ref": ref, "status": "no_locator", "reason": "مفيش رابط أو DOI للتحقق"}
    url = value if kind == "url" else "https://doi.org/" + value
    try:
        resp = requests.get(url, timeout=timeout, allow_redirects=True, stream=True,
                            headers={"User-Agent": UA})
        code = resp.status_code
        try:
            resp.close()
        except Exception:
            pass
        if code < 400:
            status = "verified"
        elif code in BLOCKED_CODES or code >= 500:
            status = "blocked"
        else:
            status = "unverified"
        return {"ref": ref, "status": status, "http": code,
                "final_url": getattr(resp, "url", url),
                "content_verified": False, "verification_scope": "url_reachability_only"}
    except requests.RequestException as exc:
        return {"ref": ref, "status": "error", "reason": str(exc)[:140]}


def check_references(refs, timeout=TIMEOUT, max_workers=4, enabled=True):
    """Check every reference in parallel. Never raises."""
    refs = [str(r).strip() for r in (refs or []) if str(r).strip()]
    if not enabled:
        return {"mode": "off", "verified": [], "no_locator": refs, "dropped": [],
                "errored": [], "blocked": [], "details": [], "errors": 0,
                "content_verified": 0}
    if not refs:
        return {"mode": "empty", "verified": [], "no_locator": [], "dropped": [],
                "errored": [], "blocked": [], "details": [], "errors": 0}

    with ThreadPoolExecutor(max_workers=min(max_workers, len(refs))) as pool:
        details = list(pool.map(lambda r: check_one(r, timeout=timeout), refs))

    verified = [d["ref"] for d in details if d["status"] == "verified"]
    no_locator = [d["ref"] for d in details if d["status"] == "no_locator"]
    dropped = [d for d in details if d["status"] == "unverified"]
    blocked = [d for d in details if d["status"] == "blocked"]

    errored = [d for d in details if d["status"] == "error"]
    # every single check failed to even get a response → the phone is offline,
    # not the references being wrong. Keep them, but say so out loud.
    mode = "offline" if errored and len(errored) == len(details) else "checked"
    return {
        "mode": mode,
        "verified": verified,
        "no_locator": no_locator,
        "dropped": dropped,
        "errored": [d["ref"] for d in errored],
        "blocked": [d["ref"] for d in blocked],
        "details": details,
        "errors": len(errored),
    }


def apa_shape_issues(refs):
    """Light APA-7 sanity check: year in parentheses, not too short."""
    issues = []
    for ref in refs or []:
        text = str(ref).strip()
        if len(text) < 25:
            issues.append(text[:60])
        elif not YEAR_RE.search(text):
            issues.append(text[:60])
    return issues


def dedupe(refs):
    seen, out = set(), []
    for ref in refs or []:
        key = re.sub(r"\s+", " ", str(ref)).strip().casefold()
        if key and key not in seen:
            seen.add(key)
            out.append(str(ref).strip())
    return out
