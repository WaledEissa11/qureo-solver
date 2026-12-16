"""check_models.py — بيسأل كل مزوّد عن الموديلات المتاحة **لمفتاحك** فعلاً.

مش قايمة مكتوبة بالإيد: القايمة الحقيقية بتيجي من /models بتاع كل مزوّد، لأن
صفحات الدوكيومنتس بتسيب موديلات مقفولة مكتوبة بعد ما تتشال من الـAPI.

    python check_models.py
"""
import os
import sys

import requests
from dotenv import load_dotenv

load_dotenv()

TIMEOUT = 20

PROVIDERS = {
    "gemini": {"key_env": "GEMINI_API_KEY",
               "url": "https://generativelanguage.googleapis.com/v1beta/models",
               "model_env": "GEMINI_MODEL"},
    "groq": {"key_env": "GROQ_API_KEY",
             "url": "https://api.groq.com/openai/v1/models",
             "model_env": "GROQ_MODEL"},
    "openrouter": {"key_env": "OPENROUTER_API_KEY",
                   "url": "https://openrouter.ai/api/v1/models",
                   "model_env": "OPENROUTER_MODEL"},
}

NON_CHAT_HINTS = ("whisper", "tts", "orpheus", "guard", "embed", "moderation", "lyria", "rerank")


def _ids_from(payload):
    ids = []
    for item in payload.get("data") or []:
        if isinstance(item, dict) and item.get("id"):
            ids.append(str(item["id"]))
    for item in payload.get("models") or []:
        if isinstance(item, dict):
            name = item.get("name") or ""
            methods = item.get("supportedGenerationMethods") or []
            if methods and "generateContent" not in methods:
                continue
            ids.append(str(name).replace("models/", ""))
    return ids


def fetch_models(provider, api_key, http_get=None, timeout=TIMEOUT):
    cfg = PROVIDERS[provider]
    get = http_get or requests.get
    headers, params = {}, {}
    if provider == "gemini":
        params["key"] = api_key
    else:
        headers["Authorization"] = f"Bearer {api_key}"
    if provider == "openrouter":
        headers.update({"HTTP-Referer": "https://bahthlab.local", "X-Title": "BahthLab"})
    try:
        resp = get(cfg["url"], headers=headers, params=params, timeout=timeout)
    except requests.RequestException as exc:
        return [], f"تعذر الاتصال: {str(exc)[:120]}"
    if resp.status_code != 200:
        return [], f"HTTP {resp.status_code}: {str(resp.text)[:160]}"
    try:
        payload = resp.json()
    except ValueError:
        return [], "الرد مش JSON"
    return _ids_from(payload), None


def looks_like_chat(model_id):
    return not any(hint in model_id.lower() for hint in NON_CHAT_HINTS)


def is_free(model_id):
    """موديلات OpenRouter المجانية بتيجي بنهاية ":free".

    مجانية Gemini و Groq بتتحدد بالخطة (Free tier) مش بالاسم — بتتشاف من هيدرز
    الحصة اللي المزوّد بيرجعها، وبتتسجّل في logs/ai_errors.log عند أي 429.
    """
    return str(model_id).endswith(":free")


def main():
    found_any = False
    for provider, cfg in PROVIDERS.items():
        api_key = os.getenv(cfg["key_env"])
        if not api_key:
            print(f"\n=== {provider} === مفيش {cfg['key_env']} في .env")
            continue
        found_any = True
        models, error = fetch_models(provider, api_key)
        current = os.getenv(cfg["model_env"], "(الافتراضي في الكود)")
        print(f"\n=== {provider} === الموديل المستخدم دلوقتي: {current}")
        if error:
            print("  " + error)
            continue
        print(f"  الموديلات المتاحة لمفتاحك ({len(models)}):")
        for model_id in models:
            tag = "" if looks_like_chat(model_id) else "  (مش للكتابة)"
            if is_free(model_id):
                tag += "  (مجاني)"
            print(f"   - {model_id}" + tag)
        chat = [m for m in models if looks_like_chat(m)]
        free_chat = [m for m in chat if is_free(m)]
        if provider == "openrouter" and free_chat:
            print(f"  مجاني ومتاح للكتابة: {free_chat[:5]}")
            print("  حدود المجاني على OpenRouter: 20 طلب/دقيقة و50/يوم لو مفيش رصيد "
                  "(1000/يوم لو اشتريت 10$ مرة واحدة) — راجع "
                  "openrouter.ai/docs/api-reference/limits")
        if current not in models and current != "(الافتراضي في الكود)":
            print(f"  ⚠ الموديل المكتوب في .env مش في القايمة — المتاح للكتابة: {chat[:3]}")
        elif chat:
            print(f"  مقترح للكتابة: {chat[:3]}")
    if not found_any:
        print("مفيش أي مفتاح في .env — حط GEMINI_API_KEY أو GROQ_API_KEY أو OPENROUTER_API_KEY")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
