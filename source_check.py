"""source_check.py — verify reference URL reachability without following unsafe redirects."""
import ipaddress
import re
import socket
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urljoin, urlsplit

import requests

DOI_RE = re.compile(r"10\.\d{4,9}/[-._;()/:A-Za-z0-9]+")
URL_RE = re.compile(r"""https?://[^\s"'<>]+""", re.IGNORECASE)
YEAR_RE = re.compile(r"\((?:19|20)\d{2}[a-z]?\)")

TIMEOUT = 6.0
MAX_REDIRECTS = 4
REDIRECT_CODES = {301, 302, 303, 307, 308}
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


def _is_public_http_url(url):
    """Reject non-web schemes, credentials, local names, and private/reserved IPs."""
    try:
        parsed = urlsplit(str(url))
        if parsed.scheme.lower() not in ("http", "https"):
            return False
        if not parsed.hostname or parsed.username or parsed.password:
            return False
        if parsed.port not in (None, 80, 443):
            return False
        host = parsed.hostname.rstrip(".").lower()
        if host == "localhost" or host.endswith((".localhost", ".local", ".internal")):
            return False
        try:
            addresses = [ipaddress.ip_address(host)]
        except ValueError:
            if "." not in host:
                return False
            try:
                addresses = [
                    ipaddress.ip_address(item[4][0])
                    for item in socket.getaddrinfo(
                        host,
                        parsed.port or (443 if parsed.scheme == "https" else 80),
                        type=socket.SOCK_STREAM,
                    )
                ]
            except OSError as exc:
                # DNS failure is an availability error, not a security verdict.
                # check_one converts this requests exception to status="error".
                raise requests.ConnectionError(
                    f"DNS resolution failed for {host}: {exc}"
                ) from exc
            except ValueError:
                return False
        return bool(addresses) and all(ip.is_global for ip in addresses)
    except (TypeError, ValueError):
        return False


def check_one(ref, timeout=TIMEOUT):
    kind, value = extract_locator(ref)
    if not kind:
        return {"ref": ref, "status": "no_locator", "reason": "مفيش رابط أو DOI للتحقق"}

    current_url = value if kind == "url" else "https://doi.org/" + value
    try:
        for hop in range(MAX_REDIRECTS + 1):
            if not _is_public_http_url(current_url):
                return {
                    "ref": ref,
                    "status": "blocked",
                    "reason": "تم رفض رابط محلي أو عنوان غير عام أثناء التحقق",
                }
            resp = requests.get(
                current_url,
                timeout=timeout,
                allow_redirects=False,
                stream=True,
                headers={"User-Agent": UA},
            )
            code = resp.status_code
            location = (getattr(resp, "headers", {}) or {}).get("Location")
            final_url = getattr(resp, "url", current_url)
            try:
                resp.close()
            except Exception:
                pass

            if code in REDIRECT_CODES:
                if not location:
                    return {
                        "ref": ref,
                        "status": "unverified",
                        "http": code,
                        "reason": "تحويل HTTP بدون عنوان وجهة",
                    }
                if hop >= MAX_REDIRECTS:
                    return {
                        "ref": ref,
                        "status": "blocked",
                        "http": code,
                        "reason": "تجاوز الحد الأقصى للتحويلات",
                    }
                current_url = urljoin(current_url, location)
                continue

            if code < 400:
                status = "verified"
            elif code in BLOCKED_CODES or code >= 500:
                status = "blocked"
            else:
                status = "unverified"
            return {
                "ref": ref,
                "status": status,
                "http": code,
                "final_url": final_url,
                "content_verified": False,
                "verification_scope": "url_reachability_only",
            }

        return {"ref": ref, "status": "blocked", "reason": "تجاوز الحد الأقصى للتحويلات"}
    except requests.RequestException as exc:
        return {"ref": ref, "status": "error", "reason": str(exc)[:140]}


def check_references(refs, timeout=TIMEOUT, max_workers=4, enabled=True):
    """Check every reference in parallel. Never raises."""
    refs = [str(r).strip() for r in (refs or []) if str(r).strip()]
    if not enabled:
        return {
            "mode": "off",
            "verified": [],
            "no_locator": refs,
            "dropped": [],
            "errored": [],
            "blocked": [],
            "details": [],
            "errors": 0,
            "content_verified": 0,
        }
    if not refs:
        return {
            "mode": "empty",
            "verified": [],
            "no_locator": [],
            "dropped": [],
            "errored": [],
            "blocked": [],
            "details": [],
            "errors": 0,
        }

    workers = max(1, min(int(max_workers), len(refs), 4))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        details = list(pool.map(lambda r: check_one(r, timeout=timeout), refs))

    verified = [d["ref"] for d in details if d["status"] == "verified"]
    no_locator = [d["ref"] for d in details if d["status"] == "no_locator"]
    dropped = [d for d in details if d["status"] == "unverified"]
    blocked = [d for d in details if d["status"] == "blocked"]
    errored = [d for d in details if d["status"] == "error"]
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
