"""ai_providers.py — Multi-provider AI chain (Gemini + Groq + OpenRouter).

قرار واليد الثابت: المشروع كله مجاني — مفيش مفتاح مدفوع ومفيش رصيد. الملف ده مبني
على القيد ده:
- كل الافتراضيات موديلات مجانية.
- بين كل نداء موديل ونداء تاني فاصل زمني، وبيكبر تدريجياً لو المزوّد رد 429،
  وبيحترم Retry-After اللي المزوّد بيبعته.
- 429 مش بيكسّر البحث: بنتحوّل للمزوّد اللي بعده في نفس النداء، ولو الكل رد 429
  بنستنى ونعيد نفس النداء عدد محدود من المرات (مفيش إعادة لا نهائية).
- أي فشل بيتسجّل بكود الـHTTP والموديل وحجم الطلب اللي بعتناه وجسم الرد الخام
  كامل في logs/ai_errors.log، وملخصه بيرجع في رسالة الخطأ نفسها.
"""
import json
import os
import re
import time
import threading
from pathlib import Path

import requests
from dotenv import load_dotenv

load_dotenv()
try:
    _home_env = Path.home() / ".bahthlab.env"
    if _home_env.exists():
        load_dotenv(_home_env)
except Exception:
    pass

try:  # مجلد اللوج من config؛ لو مش متاح بنشتغل من غير ملف لوج
    from config import LOG_DIR
except Exception:  # pragma: no cover
    LOG_DIR = None


ERROR_LOG_NAME = "ai_errors.log"
DEFAULT_CALL_INTERVAL = 6.0    # ثواني بين أي نداءين — كافية لحدود المزوّدين المجانيين
MAX_CALL_INTERVAL = 60.0       # سقف الفاصل لو المزوّد فضل يرد 429
DEFAULT_RATE_ROUNDS = 2        # جولات إعادة النداء لما كل المزوّدين يردوا 429
MAX_WAIT = 60.0                # سقف أي انتظار
BODY_IN_MESSAGE = 2000         # قد إيه من جسم الرد يظهر في رسالة الخطأ
BODY_IN_LOG = 20000            # قد إيه من جسم الرد يتكتب في اللوج (كامل عملياً)


# أخطاء الموديل بتتحوّل لرسالة عربي يقدر الطالب يتصرف على أساسها
ERROR_HINTS = (
    ("429", "الموديل مشغول دلوقتي (حد الاستخدام) — جرّب بعد دقيقة"),
    ("rate limit", "الموديل مشغول دلوقتي (حد الاستخدام) — جرّب بعد دقيقة"),
    ("quota", "خلص رصيد الموديل — راجع حساب المزوّد أو جرّب مزوّد تاني"),
    ("401", "مفتاح الموديل مش صالح — راجع .env"),
    ("403", "المفتاح مش مسموح له بالموديل ده — راجع .env"),
    ("timeout", "الموديل اتأخر في الرد — جرّب تاني"),
    ("timed out", "الموديل اتأخر في الرد — جرّب تاني"),
    ("connection", "مفيش اتصال بالنت — اتأكد من الشبكة وجرّب تاني"),
    ("rate-limited", "الموديل مشغول دلوقتي (حد الاستخدام) — جرّب بعد دقيقة"),
    ("cooldown", "المفاتيح في فترة انتظار — جرّب بعد دقيقة"),
)


def explain_http(provider, model, status):
    """رسالة عربية بتقول المزوّد والموديل وكود الحالة — عشان 404 ما تبقاش لغز."""
    if status in (401, 403):
        return f"{provider}: المفتاح مرفوض (HTTP {status}) — راجع المفتاح في .env"
    if status == 404:
        return (f"{provider}: الموديل «{model}» مش موجود عند المزوّد (HTTP 404) — "
                f"راجع اسم الموديل في .env أو اعرف المتاح بالأمر: python check_models.py")
    if status == 429:
        return f"{provider}: الحصة خلصت أو في ضغط (HTTP 429) — استنى شوية أو بدّل المفتاح"
    return f"{provider}: HTTP {status} (الموديل «{model}» — {model_status_hint(status)})"


def model_status_hint(status):
    if 500 <= status:
        return "خطأ عند المزوّد، جرّب تاني"
    return "راجع الإعدادات"


def friendly_error(message):
    """Translate a provider error into one Arabic line the student can act on.

    أكواد الحالة لازم تتطابق كـ"HTTP 401" — البحث عن "401" في النص كله كان
    بيطابق حجم الطلب (14290 بايت) فيطلّع رسالة غلط خالص.
    """
    text = str(message or "")
    low = text.lower()
    for needle, hint in ERROR_HINTS:
        if needle.isdigit():
            if re.search(rf"HTTP\s*{needle}\b", text):
                return hint
        elif needle in low:
            return hint
    return ""


# ---------------------------------------------------------------------------
# أخطاء المزوّدين: نوع واضح بيشيل التفاصيل بدل ما تتبلع
# ---------------------------------------------------------------------------
class ProviderError(RuntimeError):
    """فشل من مزوّد — ومعاه كود الـHTTP والموديل وحجم الطلب وجسم الرد الخام."""

    def __init__(self, message, provider="", model="", status=None, body="",
                 payload_bytes=None, retry_after=None, rate_limited=False,
                 unreachable=False):
        super().__init__(message)
        self.provider = provider
        self.model = model
        self.status = status
        self.body = body or ""
        self.payload_bytes = payload_bytes
        self.retry_after = retry_after
        self.rate_limited = bool(rate_limited)
        self.unreachable = bool(unreachable)


class ProviderRateLimited(ProviderError):
    """المزوّد رد 429 — بنحوّل للمزوّد اللي بعده بدل ما البحث كله يفشل."""

    def __init__(self, message, **kwargs):
        kwargs["rate_limited"] = True
        super().__init__(message, **kwargs)


class ProviderUnreachable(ProviderError):
    """مشكلة شبكة/تأخير — نفس المعالجة: مزوّد تاني، وبعدين إعادة محدودة."""

    def __init__(self, message, **kwargs):
        kwargs["unreachable"] = True
        super().__init__(message, **kwargs)


class QuotaExhausted(ProviderRateLimited):
    """كل المزوّدين ردوا 429 (أو الشبكة وقعت معاهم) بعد كل الجولات.

    مش فشل نهائي: البحث بيتحفظ عند آخر قسم خلص، ويستأنف لوحده لما الحصة ترجع.
    الحالة المحفوظة بتتحط في .state عن طريق المحرك.
    """

    def __init__(self, message, retry_after=None, providers=None, state=None):
        super().__init__(message, provider=",".join(providers or []),
                         retry_after=retry_after)
        self.providers = list(providers or [])
        self.state = state


# ---------------------------------------------------------------------------
# الفاصل بين النداءات (pacer)
# ---------------------------------------------------------------------------
class _Pacer:
    """بيفرض فاصل بين أي نداءين، وبيكبّر الفاصل لو المزوّد رد 429."""

    def __init__(self, interval):
        try:
            self.base = max(0.0, float(interval))
        except (TypeError, ValueError):
            self.base = 0.0
        self.interval = self.base
        self.next_at = 0.0
        self._lock = threading.Lock()

    def wait(self):
        with self._lock:
            now = time.monotonic()
            target = self.next_at if self.next_at > now else now
            self.next_at = target + self.interval
        if target > now:
            time.sleep(target - now)

    def penalize(self, seconds, reset_tokens=None):
        """429: الفاصل بيتضاعف (بحد أقصى)، والنداء الجاي بيستنى اللي المزوّد قاله."""
        grown = self.interval * 2 if self.interval else self.base
        self.interval = min(MAX_CALL_INTERVAL, max(self.base, grown))
        try:
            asked = float(seconds or 0)
        except (TypeError, ValueError):
            asked = 0.0
        if reset_tokens:
            try:
                asked = max(asked, float(reset_tokens))
            except (TypeError, ValueError):
                pass
        wait = min(MAX_WAIT, max(asked, self.interval))
        self.next_at = max(self.next_at, time.monotonic() + wait)
        return wait

    def success(self):
        """بعد نداء ناجح الفاصل بيرجع بالراحة لنصه لحد الأساس."""
        self.interval = max(self.base, self.interval / 2)


# ---------------------------------------------------------------------------
# أدوات مساعدة
# ---------------------------------------------------------------------------
def payload_size(body):
    """حجم الـpayload اللي بعتناه فعلاً بالبايت."""
    try:
        return len(json.dumps(body, ensure_ascii=False).encode("utf-8"))
    except Exception:
        return -1


def _resp_text(resp):
    try:
        return resp.text or ""
    except Exception:
        return ""


def rate_headers(resp):
    """هيدرز الحصة اللي المزوّد بيرجعها — بتقول فاضل كام بالظبط."""
    keep = {}
    try:
        for key, value in (resp.headers or {}).items():
            low = str(key).lower()
            if low.startswith("x-ratelimit") or low in ("retry-after", "retry-after-ms"):
                keep[low] = str(value)
    except Exception:
        pass
    return keep


def _parse_wait_value(raw):
    """Retry-After ممكن يكون ثواني، أو '1s'/'250ms' في هيدرز تانية."""
    text = str(raw or "").strip().lower()
    if not text:
        return None
    mult = 1.0
    if text.endswith("ms"):
        text, mult = text[:-2], 0.001
    elif text.endswith("s"):
        text = text[:-1]
    try:
        return max(1.0, min(MAX_WAIT, float(text) * mult))
    except (TypeError, ValueError):
        return None


def retry_after(resp, default=None):
    """امتى نرجع للمزوّد — من هيدرز المزوّد نفسه لو بيقولها."""
    headers = getattr(resp, "headers", None) or {}
    for name in ("Retry-After", "retry-after", "retry-after-ms",
                 "x-ratelimit-reset-requests", "x-ratelimit-reset-tokens"):
        try:
            raw = headers.get(name)
        except Exception:
            raw = None
        if raw:
            parsed = _parse_wait_value(raw)
            if parsed is not None:
                return parsed
    return default


def vendor_message(resp):
    """رسالة المزوّد نفسه من جسم الرد — عشان 400 ما تبقاش «رد غير مفهوم»."""
    try:
        data = resp.json()
    except Exception:
        return ""
    if not isinstance(data, dict):
        return ""
    err = data.get("error")
    if isinstance(err, dict):
        bits = [str(err.get("message") or "").strip()]
        for key in ("type", "code"):
            if err.get(key):
                bits.append(f"{key}={err[key]}")
        if err.get("failed_generation"):
            bits.append("failed_generation=" + str(err["failed_generation"])[:600])
        return " — ".join([b for b in bits if b])
    if isinstance(err, str):
        return err
    if data.get("message"):
        return str(data["message"])
    return ""


_SECRET_PATTERNS = (
    (re.compile(r'(?i)([?&](?:key|api_key|apikey|token|access_token|refresh_token|secret|password)=)[^&\\s\\"\\\']+'), r'\\1***'),
    (re.compile(r'''(?i)([\\\"']?(?:api[_-]?key|access[_-]?token|refresh[_-]?token|token|secret|password)[\\\"']?\\s*[:=]\\s*[\\\"']?)[^\\\"'\\s,}&]+'''), r'\\1***'),
    (re.compile(r'(?i)(authorization\\s*:\\s*bearer\\s+|bearer\\s+)[A-Za-z0-9._~+/-]+=*'), r'\\1***'),
    (re.compile(r'AIza[0-9A-Za-z_\\-]{20,}'), '***'),
    (re.compile(r'\\b(?:sk|gsk)[-_][A-Za-z0-9_\\-]{16,}\\b'), '***'),
    (re.compile(r'\\b\\d{7,12}:[A-Za-z0-9_-]{30,}\\b'), '***'),
)


def redact(value):
    """Remove common API keys, bearer credentials, and bot tokens from log text."""
    if not isinstance(value, str):
        return value
    for pattern, replacement in _SECRET_PATTERNS:
        value = pattern.sub(replacement, value)
    return value

def log_failure(provider, model, status, size, body, extra=None):
    """كل فشل بيتكتب في logs/ai_errors.log بجسم الرد الخام كامل."""
    if not LOG_DIR:
        return None
    try:
        path = Path(LOG_DIR) / ERROR_LOG_NAME
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            if path.exists() and path.stat().st_size > 5_000_000:
                path.replace(path.with_suffix(".log.1"))
        except OSError:
            pass
        record = {
            "ts": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "provider": provider,
            "model": model,
            "status": status,
            "payload_bytes": size,
            "body": redact((body or "")[:BODY_IN_LOG]),
            "body_length": len(body or ""),
        }
        for k, v in (extra or {}).items():
            record[k] = redact(v) if isinstance(v, str) else v
        fd = os.open(str(path), os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        try:
            os.chmod(path, 0o600)
            with os.fdopen(fd, "a", encoding="utf-8") as fh:
                fd = None
                fh.write(json.dumps(record, ensure_ascii=False) + "\n")
        finally:
            if fd is not None:
                os.close(fd)
        return str(path)
    except Exception:
        return None


def failure_message(provider, model, resp, size, body, head=None):
    """رسالة خطأ واحدة فيها كل اللي محتاجينه للتشخيص."""
    status = getattr(resp, "status_code", None)
    parts = [head or explain_http(provider, model, status)]
    parts.append(f"الموديل: {model}")
    parts.append(f"حجم الطلب اللي بعتناه: {size} بايت")
    said = vendor_message(resp)
    if said:
        parts.append(f"رسالة المزوّد: {said}")
    headers = rate_headers(resp)
    if headers:
        parts.append("هيدرز الحصة: " + ", ".join(f"{k}={headers[k]}" for k in sorted(headers)))
    text = body if body is not None else _resp_text(resp)
    parts.append(f"جسم الرد الخام ({len(text)} حرف): {text[:BODY_IN_MESSAGE]}")
    return " | ".join(parts)


def _clean_json(txt):
    txt = (txt or "").strip()
    if txt.startswith("```"):
        txt = re.sub(r"^```(?:json)?\s*", "", txt)
        txt = re.sub(r"\s*```$", "", txt)
    s, e = txt.find("{"), txt.rfind("}")
    if s != -1 and e > s:
        txt = txt[s:e+1]
    return txt


def strip_trailing_commas(txt):
    """بيشيل الفاصلة الزايدة قبل ] أو } من غير ما يلمس اللي جوه النصوص."""
    out = []
    in_string = False
    escaped = False
    total = len(txt)
    i = 0
    while i < total:
        ch = txt[i]
        if in_string:
            out.append(ch)
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_string = False
            i += 1
            continue
        if ch == '"':
            in_string = True
            out.append(ch)
            i += 1
            continue
        if ch == ",":
            j = i + 1
            while j < total and txt[j] in " \t\r\n":
                j += 1
            if j < total and txt[j] in "]}":
                i += 1  # الفاصلة الزايدة بتترمي
                continue
        out.append(ch)
        i += 1
    return "".join(out)


def parse_model_json(provider, model, txt, retry_fn=None):
    """JSON الموديل: بنصلّح الفاصلة الزايدة، ولو لسه مكسور بنقول الموضع بالظبط.
    لو الرد فاضي تماماً و retry_fn موجودة، بنعيد النداء مرة واحدة بسقف أعلى."""
    if not (txt or "").strip() and retry_fn is not None:
        return retry_fn()
    cleaned = _clean_json(txt)
    """JSON الموديل: بنصلّح الفاصلة الزايدة، ولو لسه مكسور بنقول الموضع بالظبط."""
    cleaned = _clean_json(txt)
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError as exc:
        repaired = strip_trailing_commas(cleaned)
        if repaired != cleaned:
            try:
                return json.loads(repaired)
            except json.JSONDecodeError:
                cleaned = repaired
        pos = getattr(exc, "pos", 0) or 0
        window = cleaned[max(0, pos - 80): pos + 80]
        log_failure(provider, model, None, None, cleaned,
                    {"kind": "json", "error": str(exc), "pos": pos})
        raise RuntimeError(
            f"{provider}: رد الموديل «{model}» مش JSON صالح — {exc} | "
            f"حوالين الموضع: ...{window}... | طول الرد: {len(cleaned)} حرف")


# ---------------------------------------------------------------------------
# المزوّدين
# ---------------------------------------------------------------------------
class BaseProvider:
    name = "base"
    pacer = None
    timeout = 60  # افتراضي

    def available(self):
        return False

    def call_json(self, prompt, max_tokens=8192, required_keys=None):
        raise NotImplementedError

    # -- أدوات مشتركة -------------------------------------------------------
    def _pace(self):
        if self.pacer is not None:
            self.pacer.wait()

    def _succeeded(self):
        if self.pacer is not None:
            self.pacer.success()

    def _fail(self, resp, size, head=None, body=None):
        text = body if body is not None else _resp_text(resp)
        status = getattr(resp, "status_code", None)
        message = failure_message(self.name, self.model, resp, size, text, head=head)
        log_failure(self.name, self.model, status, size, text,
                    {"url": getattr(resp, "url", ""), "headers": rate_headers(resp)})
        wait = retry_after(resp)
        reset_tokens = None
        try:
            _rt = (resp.headers or {}).get("x-ratelimit-reset-tokens")
            if _rt:
                reset_tokens = _parse_wait_value(_rt)
        except Exception:
            pass
        if status == 429 and self.pacer is not None:
            self.pacer.penalize(wait, reset_tokens=reset_tokens)
        cls = ProviderRateLimited if status == 429 else ProviderError
        raise cls(message, provider=self.name, model=self.model, status=status,
                  body=text, payload_bytes=size, retry_after=wait)

    def _read_json(self, resp, size):
        text = _resp_text(resp)
        try:
            return resp.json()
        except Exception as exc:
            self._fail(resp, size,
                       head=f"{self.name}: رد المزوّد مش JSON صالح (HTTP "
                            f"{getattr(resp, 'status_code', '?')}) — {exc}",
                       body=text)

    def _content(self, data, resp, size):
        try:
            content = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError):
            self._fail(resp, size,
                       head=f"{self.name}: الرد مفيهوش choices[0].message.content "
                            f"(HTTP {getattr(resp, 'status_code', '?')})")
        return content or ""

    def _post(self, url, headers, body, size):
        """نداء واحد للشبكة — مشكلة الشبكة بتتحوّل لخطأ مفهوم مع السبب."""
        try:
            self._pace()
            return requests.post(url, headers=headers, json=body, timeout=self.timeout)
        except requests.RequestException as exc:
            message = (f"{self.name}: تعذر الوصول للمزوّد ({type(exc).__name__}: "
                       f"{str(exc)[:300]}) | الموديل: {self.model} | "
                       f"حجم الطلب اللي بعتناه: {size} بايت")
            log_failure(self.name, self.model, None, size, "",
                        {"kind": "network", "error": str(exc), "url": url})
            raise ProviderUnreachable(message, provider=self.name, model=self.model,
                                      payload_bytes=size)


# كل ResearchEngine بيعمل مزوّدين جداد. لو الـcooldown محلي لكل واحد، مفتاح
# اترفض في مهمة هيتجرّب تاني من الأول في مهمة موازية. فبيبقى مشترك.
_SHARED_KEY_COOLDOWN = {}


class GeminiProvider(BaseProvider):
    name = "gemini"

    def __init__(self):
        keys = []
        main = (os.getenv("GEMINI_API_KEY") or "").strip()
        if main:
            keys.append(main)
        many = (os.getenv("GEMINI_API_KEYS") or "").strip()
        if many:
            for k in many.split(","):
                k = k.strip()
                if k and k not in keys:
                    keys.append(k)
        for suffix in ("_2", "_3", "_4", "_5", "_6"):
            extra = (os.getenv("GEMINI_API_KEY" + suffix) or "").strip()
            if extra and extra not in keys:
                keys.append(extra)
        self.api_keys = keys
        self.api_key = keys[0] if keys else None
        self._key_cooldown = _SHARED_KEY_COOLDOWN
        self.model = os.getenv("GEMINI_MODEL", "gemini-3.5-flash")
        self.timeout = int(os.getenv("GEMINI_TIMEOUT", "90"))
        self.max_retries = 2

    def available(self):
        return bool(self.api_keys)

    def _active_keys(self):
        now = time.monotonic()
        return [k for k in self.api_keys if self._key_cooldown.get(k, 0) <= now]

    def _cooldown_from_429(self, resp):
        wait_s = retry_after(resp) or 0.0
        try:
            body_text = _resp_text(resp)
            m = re.search(r'"retryDelay"\s*:\s*"(\d+(?:\.\d+)?)s"', body_text)
            if m:
                wait_s = max(float(wait_s), float(m.group(1)))
        except Exception:
            pass
        return float(wait_s or 0.0)

    def call_json(self, prompt, max_tokens=8192, required_keys=None):
        keys = self._active_keys()
        if not keys and self.api_keys:
            # كل المفاتيح في فترة انتظار: نستنى أقرب واحد يخلص بدل ما نفشل
            # فورًا — الفشل الفوري معناه إن البحث يوقف والمفتاح كان هيفيق
            # بعد ثانية. الانتظار مسقوف بـMAX_WAIT.
            now = time.monotonic()
            soonest = min((self._key_cooldown.get(k, 0) for k in self.api_keys),
                          default=0)
            wait_s = min(MAX_WAIT, max(0.0, soonest - now))
            if wait_s > 0:
                time.sleep(wait_s)
                keys = self._active_keys()
        if not keys:
            raise ProviderRateLimited(
                f"gemini: all {len(self.api_keys)} keys are in cooldown",
                provider=self.name, model=self.model,
            )
        url = (f"https://generativelanguage.googleapis.com/v1beta/models/"
               f"{self.model}:generateContent")
        payload = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {
                "response_mime_type": "application/json",
                "maxOutputTokens": max_tokens,
                "thinkingConfig": {"thinkingBudget": 0}
            }
        }
        size = payload_size(payload)
        last_429 = None
        for key in keys:
            headers = {"Content-Type": "application/json", "x-goog-api-key": key}
            attempt = 0
            r = None
            while True:
                attempt += 1
                r = self._post(url, headers, payload, size)
                if r.status_code == 400 and "thinkingConfig" in payload["generationConfig"]:
                    payload["generationConfig"].pop("thinkingConfig", None)
                    size = payload_size(payload)
                    r = self._post(url, headers, payload, size)
                if r.status_code >= 500 and attempt < self.max_retries:
                    time.sleep(min(MAX_WAIT, 2 ** attempt))
                    continue
                break
            if r.status_code in (401, 403):
                self._key_cooldown[key] = time.monotonic() + 3600.0
                log_failure(self.name, self.model, r.status_code, size, _resp_text(r),
                            {"kind": "key_rejected", "key_tail": key[-6:]})
                continue
            if r.status_code == 429:
                wait_s = self._cooldown_from_429(r)
                if wait_s >= 15.0:
                    self._key_cooldown[key] = time.monotonic() + min(wait_s, 3600.0)
                log_failure(self.name, self.model, 429, size, _resp_text(r),
                            {"kind": "rate_limited", "key_tail": key[-6:], "wait_s": wait_s,
                             "headers": rate_headers(r)})
                if self.pacer is not None:
                    # المزوّد طلب تهدئة: الفاصل لازم يكبر، وإلا هنفضل نضرب
                    # على نفس الباب بنفس السرعة لحد ما الحصة تخلص.
                    self.pacer.penalize(wait_s)
                last_429 = (r, size, key)
                continue
            if r.status_code >= 400:
                self._fail(r, size)
            data = self._read_json(r, size)
            try:
                cand = (data.get("candidates") or [])[0]
            except IndexError:
                self._fail(r, size, head="gemini: no candidates")
            if cand.get("finishReason") == "MAX_TOKENS" and max_tokens < 16384:
                return self.call_json(prompt, 16384, required_keys)
            try:
                txt = cand["content"]["parts"][0]["text"]
            except (KeyError, IndexError, TypeError):
                self._fail(r, size, head="gemini: no text in response")
            parsed = parse_model_json(self.name, self.model, txt)
            if required_keys:
                missing = [k for k in required_keys if k not in parsed]
                if missing:
                    raise ValueError(f"Missing: {missing}")
            self._succeeded()
            return parsed
        if last_429:
            r, size, key = last_429
            wait_s = self._cooldown_from_429(r)
            raise ProviderRateLimited(
                f"gemini: all {len(self.api_keys)} keys rate-limited",
                provider=self.name, model=self.model,
                status=429, body=_resp_text(r), payload_bytes=size,
                retry_after=wait_s or None,
            )
        raise ProviderRateLimited(
            f"gemini: all {len(self.api_keys)} keys rejected",
            provider=self.name, model=self.model,
        )


class GroqProvider(BaseProvider):
    name = "groq"

    def __init__(self):
        keys = []
        main = (os.getenv("GROQ_API_KEY") or "").strip()
        if main:
            keys.append(main)
        many = (os.getenv("GROQ_API_KEYS") or "").strip()
        if many:
            for k in many.split(","):
                k = k.strip()
                if k and k not in keys:
                    keys.append(k)
        for suffix in ("_2", "_3", "_4", "_5", "_6"):
            extra = (os.getenv("GROQ_API_KEY" + suffix) or "").strip()
            if extra and extra not in keys:
                keys.append(extra)
        self.api_keys = keys
        self.api_key = keys[0] if keys else None
        self._key_cooldown = _SHARED_KEY_COOLDOWN
        self.model = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")
        self.url = "https://api.groq.com/openai/v1/chat/completions"
        self.timeout = 60
        self.reasoning_effort = os.getenv("GROQ_REASONING_EFFORT", "low").strip().lower()
        if self.reasoning_effort not in ("low", "medium", "high"):
            raise ValueError("GROQ_REASONING_EFFORT must be low, medium, or high")

    def available(self):
        return bool(self.api_keys)

    def _active_keys(self):
        now = time.monotonic()
        return [k for k in self.api_keys if self._key_cooldown.get(k, 0) <= now]

    def _log_usage(self, data):
        try:
            usage = data.get("usage") or {}
            details = usage.get("completion_tokens_details") or {}
            record = {
                "ts": time.strftime("%Y-%m-%dT%H:%M:%S"),
                "provider": self.name,
                "model": self.model,
                "prompt_tokens": usage.get("prompt_tokens"),
                "completion_tokens": usage.get("completion_tokens"),
                "reasoning_tokens": details.get("reasoning_tokens"),
                "total_tokens": usage.get("total_tokens"),
            }
            log_dir = Path(LOG_DIR) if LOG_DIR else Path("logs")
            log_dir.mkdir(parents=True, exist_ok=True)
            with open(log_dir / "ai_usage.log", "a", encoding="utf-8") as fh:
                fh.write(json.dumps(record, ensure_ascii=False) + "\n")
        except Exception:
            pass

    def _cooldown_from_429(self, resp):
        wait_s = retry_after(resp) or 0.0
        try:
            rt = (resp.headers or {}).get("x-ratelimit-reset-tokens")
            if rt:
                parsed = _parse_wait_value(rt)
                if parsed:
                    wait_s = max(float(wait_s), float(parsed))
        except Exception:
            pass
        return float(wait_s or 0.0)

    def call_json(self, prompt, max_tokens=8192, required_keys=None):
        keys = self._active_keys()
        if not keys and self.api_keys:
            # كل المفاتيح في فترة انتظار: نستنى أقرب واحد يخلص بدل ما نفشل
            # فورًا — الفشل الفوري معناه إن البحث يوقف والمفتاح كان هيفيق
            # بعد ثانية. الانتظار مسقوف بـMAX_WAIT.
            now = time.monotonic()
            soonest = min((self._key_cooldown.get(k, 0) for k in self.api_keys),
                          default=0)
            wait_s = min(MAX_WAIT, max(0.0, soonest - now))
            if wait_s > 0:
                time.sleep(wait_s)
                keys = self._active_keys()
        if not keys:
            raise ProviderRateLimited(
                f"groq: all {len(self.api_keys)} keys are in cooldown",
                provider=self.name, model=self.model,
            )
        last_429 = None
        for key in keys:
            headers = {
                "Authorization": f"Bearer {key}",
                "Content-Type": "application/json"
            }
            body = {
                "model": self.model,
                "messages": [
                    {
                        "role": "user",
                        "content": (
                            "You output ONLY valid JSON. "
                            "No markdown, no explanations.\n\n"
                            + prompt
                        )
                    }
                ],
                "temperature": 0.3,
                "max_tokens": max_tokens,
                "reasoning_effort": self.reasoning_effort,
                "response_format": {"type": "json_object"}
            }
            size = payload_size(body)
            r = self._post(self.url, headers, body, size)
            if r.status_code == 400 and "json_validate_failed" in vendor_message(r).lower():
                body.pop("response_format", None)
                size = payload_size(body)
                r = self._post(self.url, headers, body, size)
            if r.status_code in (401, 403):
                self._key_cooldown[key] = time.monotonic() + 3600.0
                log_failure(self.name, self.model, r.status_code, size, _resp_text(r),
                            {"kind": "key_rejected", "key_tail": key[-6:]})
                continue
            if r.status_code == 429:
                wait_s = self._cooldown_from_429(r)
                if wait_s >= 15.0:
                    self._key_cooldown[key] = time.monotonic() + min(wait_s, 3600.0)
                log_failure(self.name, self.model, 429, size, _resp_text(r),
                            {"kind": "rate_limited", "key_tail": key[-6:], "wait_s": wait_s,
                             "headers": dict(getattr(r, "headers", {}) or {})})
                if self.pacer is not None:
                    # المزوّد طلب تهدئة: الفاصل لازم يكبر، وإلا هنفضل نضرب
                    # على نفس الباب بنفس السرعة لحد ما الحصة تخلص.
                    self.pacer.penalize(wait_s)
                last_429 = (r, size, key)
                continue
            if r.status_code >= 400:
                self._fail(r, size)
            data = self._read_json(r, size)
            self._log_usage(data)
            txt = self._content(data, r, size)
            parsed = parse_model_json(self.name, self.model, txt)
            if required_keys:
                missing = [k for k in required_keys if k not in parsed]
                if missing:
                    raise ValueError(f"Missing: {missing}")
            self._succeeded()
            return parsed
        if last_429:
            r, size, key = last_429
            wait_s = self._cooldown_from_429(r)
            raise ProviderRateLimited(
                f"groq: all {len(self.api_keys)} keys rate-limited",
                provider=self.name, model=self.model,
                status=429, body=_resp_text(r), payload_bytes=size,
                retry_after=wait_s or None,
            )
        raise ProviderRateLimited(
            f"groq: all {len(self.api_keys)} keys rejected",
            provider=self.name, model=self.model,
        )


class OpenRouterProvider(BaseProvider):
    name = "openrouter"

    def __init__(self):
        self.api_key = os.getenv("OPENROUTER_API_KEY")
        # google/gemini-2.0-flash-exp:free اتشال من OpenRouter، و openai/gpt-4o-mini
        # مدفوع — واليد طالب المشروع كله مجاني. الافتراضي بقى موديل :free متاح
        # فعلاً في /api/v1/models وقت كتابة السطر ده (1M سياق، نص→نص).
        # بدايل مجانية لو ده وقع: google/gemma-4-31b-it:free ،
        # nvidia/nemotron-3-ultra-550b-a55b:free (شوف python check_models.py).
        self.model = os.getenv("OPENROUTER_MODEL", "z-ai/glm-5.3:free")
        self.url = "https://openrouter.ai/api/v1/chat/completions"
        self.timeout = 90

    def available(self):
        return bool(self.api_key)

    def call_json(self, prompt, max_tokens=8192, required_keys=None):
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": "https://bahthlab.local",
            "X-Title": "BahthLab"
        }
        body = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": "You output ONLY valid JSON. No markdown, no explanations."},
                {"role": "user", "content": prompt}
            ],
            "temperature": 0.3,
            "max_tokens": max_tokens
        }
        size = payload_size(body)
        r = self._post(self.url, headers, body, size)
        if r.status_code >= 400:
            self._fail(r, size)
        data = self._read_json(r, size)
        txt = self._content(data, r, size)
        parsed = parse_model_json(self.name, self.model, txt)
        if required_keys:
            missing = [k for k in required_keys if k not in parsed]
            if missing:
                raise ValueError(f"Missing: {missing}")
        self._succeeded()
        return parsed


_SHARED_PACER = None


def _get_shared_pacer():
    """Pacer واحد مشترك بين كل الـ AIChain instances — يمنع تزاحم النسخ المتوازية."""
    global _SHARED_PACER
    if _SHARED_PACER is None:
        try:
            interval = float(os.getenv("AI_CALL_MIN_INTERVAL", DEFAULT_CALL_INTERVAL))
        except (TypeError, ValueError):
            interval = DEFAULT_CALL_INTERVAL
        _SHARED_PACER = _Pacer(interval)
    return _SHARED_PACER


class AIChain:
    """يجرّب المزوّدين بالترتيب. لو أي واحد فشل → الثاني.

    ولو كلهم ردوا 429 (أو الشبكة وقعت مع كلهم) بنستنى ونعيد نفس النداء عدد
    محدود من المرات — البحث مايفشلش من أول ضربة حصة.
    """

    def __init__(self, order=None):
        if order is None:
            order = os.getenv("AI_CHAIN_ORDER", "gemini,groq,openrouter")
        order_list = [x.strip().lower() for x in order.split(",") if x.strip()]
        registry = {
            "gemini": GeminiProvider,
            "groq": GroqProvider,
            "openrouter": OpenRouterProvider,
        }
        self._pacer = _get_shared_pacer()
        try:
            self._rate_rounds = max(0, int(os.getenv("AI_RATE_LIMIT_ROUNDS",
                                                     DEFAULT_RATE_ROUNDS)))
        except (TypeError, ValueError):
            self._rate_rounds = DEFAULT_RATE_ROUNDS
        self.providers = []
        for name in order_list:
            if name not in registry:
                continue
            try:
                p = registry[name]()
            except Exception as exc:
                # إعداد غلط في مزوّد واحد (زي GROQ_REASONING_EFFORT) كان
                # بيقتل السلسلة كلها — حتى Gemini السليم.
                log_failure(name, "", None, None, "",
                            {"kind": "init_failed", "error": redact(str(exc))})
                continue
            p.pacer = self._pacer
            if p.available():
                self.providers.append(p)

    def available_providers(self):
        return [p.name for p in self.providers]

    def call_json(self, prompt, max_tokens=8192, required_keys=None):
        if not self.providers:
            raise RuntimeError("No AI providers configured. Add GEMINI_API_KEY, "
                               "GROQ_API_KEY, or OPENROUTER_API_KEY to .env")
        rounds = getattr(self, "_rate_rounds", 0)
        errors = []
        for round_no in range(rounds + 1):
            errors = []
            waiting = []
            for p in self.providers:
                try:
                    return p.call_json(prompt, max_tokens, required_keys)
                except ProviderError as e:
                    errors.append(f"{p.name}: {e}")
                    if e.rate_limited or e.unreachable:
                        waiting.append(e)
                except Exception as e:
                    errors.append(f"{p.name}: {str(e)[:150]}")
            # نعيد نفس النداء بس لو كل المزوّدين فشلوا بسبب مؤقت (429 / شبكة)
            if len(waiting) != len(self.providers) or round_no >= rounds:
                break
            asked = [e.retry_after for e in waiting if e.retry_after]
            backoff = min(MAX_WAIT, 20.0 * (2 ** round_no))
            time.sleep(min(MAX_WAIT, max([backoff] + asked)))
        hint = ""
        for err in errors:
            hint = friendly_error(err) or hint
            if hint:
                break
        head = hint or "كل مزوّدي الموديل فشلوا — جرّب تاني بعد شوية"
        detail = head + " || " + " | ".join(errors)
        # كل المزوّدين ردوا 429/شبكة؟ ده مش فشل نهائي — البحث يستنى ويكمّل
        if waiting and len(waiting) == len(self.providers):
            asked = [e.retry_after for e in waiting if e.retry_after]
            raise QuotaExhausted(detail, retry_after=max(asked) if asked else None,
                                 providers=[p.name for p in self.providers])
        raise RuntimeError(detail)
