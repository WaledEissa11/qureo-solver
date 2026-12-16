"""ai_providers.py — Multi-provider AI chain (Gemini + Groq + OpenRouter)."""
import os, json, re, time
import requests
from dotenv import load_dotenv
load_dotenv()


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
    """Translate a provider error into one Arabic line the student can act on."""
    low = str(message or "").lower()
    for needle, hint in ERROR_HINTS:
        if needle in low:
            return hint
    return ""


def _retry_after_seconds(resp, default):
    try:
        value = float(resp.headers.get("Retry-After", ""))
        return max(1.0, min(20.0, value))
    except (TypeError, ValueError):
        return default


def _clean_json(txt):
    txt = (txt or "").strip()
    if txt.startswith("```"):
        txt = re.sub(r"^```(?:json)?\s*", "", txt)
        txt = re.sub(r"\s*```$", "", txt)
    s, e = txt.find("{"), txt.rfind("}")
    if s != -1 and e > s:
        txt = txt[s:e+1]
    return txt


class BaseProvider:
    name = "base"
    def available(self): return False
    def call_json(self, prompt, max_tokens=8192, required_keys=None): raise NotImplementedError


class GeminiProvider(BaseProvider):
    name = "gemini"
    def __init__(self):
        self.api_key = os.getenv("GEMINI_API_KEY")
        self.model = os.getenv("GEMINI_MODEL", "gemini-3.5-flash")
        self.timeout = int(os.getenv("GEMINI_TIMEOUT", "90"))
        self.max_retries = 3

    def available(self):
        return bool(self.api_key)

    def call_json(self, prompt, max_tokens=8192, required_keys=None):
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent"
        headers = {"Content-Type": "application/json", "x-goog-api-key": self.api_key}
        payload = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {
                "response_mime_type": "application/json",
                "maxOutputTokens": max_tokens,
                "thinkingConfig": {"thinkingBudget": 0}
            }
        }
        last_err = None
        for attempt in range(1, self.max_retries + 1):
            try:
                r = requests.post(url, headers=headers, json=payload, timeout=self.timeout)
                if r.status_code == 400:
                    payload["generationConfig"].pop("thinkingConfig", None)
                    r = requests.post(url, headers=headers, json=payload, timeout=self.timeout)
                if r.status_code == 429 or r.status_code >= 500:
                    wait = _retry_after_seconds(r, 2 ** attempt)
                    last_err = f"HTTP {r.status_code}"
                    time.sleep(wait)
                    continue
                if r.status_code >= 400:
                    raise RuntimeError(explain_http("gemini", self.model, r.status_code))
                data = r.json()
                cand = data["candidates"][0]
                if cand.get("finishReason") == "MAX_TOKENS" and max_tokens < 16384:
                    return self.call_json(prompt, 16384, required_keys)
                txt = cand["content"]["parts"][0]["text"]
                parsed = json.loads(_clean_json(txt))
                if required_keys:
                    missing = [k for k in required_keys if k not in parsed]
                    if missing:
                        raise ValueError(f"Missing: {missing}")
                return parsed
            except Exception as e:
                last_err = str(e)
                if attempt < self.max_retries:
                    time.sleep(1)
        raise RuntimeError(f"Gemini failed: {last_err}")


class GroqProvider(BaseProvider):
    name = "groq"
    def __init__(self):
        self.api_key = os.getenv("GROQ_API_KEY")
        # llama-3.3-70b-versatile لسه مكتوب في صفحات الدوكيومنتس لكنه مش في
        # /v1/models لمفتاح واليد (رجع 404). الافتراضي بقى من القايمة الحقيقية.
        self.model = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")
        self.url = "https://api.groq.com/openai/v1/chat/completions"
        self.timeout = 60

    def available(self):
        return bool(self.api_key)

    def call_json(self, prompt, max_tokens=8192, required_keys=None):
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }
        body = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": "You output ONLY valid JSON. No markdown, no explanations."},
                {"role": "user", "content": prompt}
            ],
            "temperature": 0.3,
            "max_tokens": max_tokens,
            "response_format": {"type": "json_object"}
        }
        r = requests.post(self.url, headers=headers, json=body, timeout=self.timeout)
        if r.status_code >= 400:
            raise RuntimeError(explain_http(self.name, self.model, r.status_code))
        data = r.json()
        txt = data["choices"][0]["message"]["content"]
        parsed = json.loads(_clean_json(txt))
        if required_keys:
            missing = [k for k in required_keys if k not in parsed]
            if missing:
                raise ValueError(f"Missing: {missing}")
        return parsed


class OpenRouterProvider(BaseProvider):
    name = "openrouter"
    def __init__(self):
        self.api_key = os.getenv("OPENROUTER_API_KEY")
        # google/gemini-2.0-flash-exp:free اتشال من OpenRouter (كان بيرجّع 404).
        # openai/gpt-4o-mini متأكد إنه متاح على OpenRouter وقت كتابة السطر ده.
        self.model = os.getenv("OPENROUTER_MODEL", "openai/gpt-4o-mini")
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
        r = requests.post(self.url, headers=headers, json=body, timeout=self.timeout)
        if r.status_code >= 400:
            raise RuntimeError(explain_http(self.name, self.model, r.status_code))
        data = r.json()
        txt = data["choices"][0]["message"]["content"]
        parsed = json.loads(_clean_json(txt))
        if required_keys:
            missing = [k for k in required_keys if k not in parsed]
            if missing:
                raise ValueError(f"Missing: {missing}")
        return parsed


class AIChain:
    """يجرّب المزودين بالترتيب. لو أي واحد فشل → الثاني."""
    def __init__(self, order=None):
        if order is None:
            order = os.getenv("AI_CHAIN_ORDER", "gemini,groq,openrouter")
        order_list = [x.strip().lower() for x in order.split(",") if x.strip()]
        registry = {
            "gemini": GeminiProvider,
            "groq": GroqProvider,
            "openrouter": OpenRouterProvider,
        }
        self.providers = []
        for name in order_list:
            if name in registry:
                p = registry[name]()
                if p.available():
                    self.providers.append(p)

    def available_providers(self):
        return [p.name for p in self.providers]

    def call_json(self, prompt, max_tokens=8192, required_keys=None):
        if not self.providers:
            raise RuntimeError("No AI providers configured. Add GEMINI_API_KEY, GROQ_API_KEY, or OPENROUTER_API_KEY to .env")
        errors = []
        for p in self.providers:
            try:
                return p.call_json(prompt, max_tokens, required_keys)
            except Exception as e:
                errors.append(f"{p.name}: {str(e)[:150]}")
                continue
        hint = ""
        for err in errors:
            hint = friendly_error(err) or hint
            if hint:
                break
        head = hint or "كل مزوّدي الموديل فشلوا — جرّب تاني بعد شوية"
        raise RuntimeError(head + " || " + " | ".join(errors))
