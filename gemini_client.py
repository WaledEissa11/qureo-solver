"""gemini_client.py — اختبار اتصال مباشر بـ Gemini.

سكربت اختبار بس — التطبيق بيستخدم ai_providers.py. متستوردوش من كود
شغّال: الاستيراد مش بيرمي ولا بيقفل العملية لو المفتاح ناقص.
"""
import os

import requests
from dotenv import load_dotenv

load_dotenv()

MODEL = "gemini-3.5-flash"
URL = f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent"


def _api_key():
    key = os.getenv("GEMINI_API_KEY", "") or ""
    if not key or "ضع_المفتاح" in key or "مفتاحك" in key:
        return None
    return key.strip()


def test_connection():
    """يرجّع 0 لو الاتصال نجح، 1 لو فشل. مبيرميش ومش بيقفل العملية."""
    api_key = _api_key()
    if not api_key:
        print("ERROR: يرجى وضع مفتاح Gemini الحقيقي في ملف .env أولاً!")
        return 1

    print("Connecting to Gemini API directly...")
    # المفتاح في الهيدر مش في الـURL — الـURL بيظهر كامل في رسائل الخطأ
    # ولو اتلوج بيتسرّب.
    headers = {"Content-Type": "application/json", "x-goog-api-key": api_key}
    data = {"contents": [{"parts": [{"text": "اكتب كلمة واحدة فقط: نجاح"}]}]}

    try:
        response = requests.post(URL, headers=headers, json=data, timeout=15)
        response.raise_for_status()
        text = response.json()["candidates"][0]["content"]["parts"][0]["text"]
        print("\n--- GEMINI RESPONSE ---")
        print(text.strip())
        print("-----------------------")
        print("\n=== GEMINI CONNECTION SUCCESSFUL ===")
        return 0
    except requests.RequestException as e:
        print("\n=== GEMINI CONNECTION FAILED ===")
        # نوع الاستثناء بس: نصه فيه الـURL، والـURL ممكن يشيل المفتاح
        print(f"Error: {type(e).__name__}")
        resp = getattr(e, "response", None)
        if resp is not None:
            print(f"HTTP {resp.status_code}: {resp.text[:300]}")
        return 1
    except (KeyError, IndexError, ValueError):
        print("\n=== GEMINI CONNECTION FAILED ===")
        print("رد غير متوقع من السيرفر.")
        return 1


if __name__ == "__main__":
    raise SystemExit(test_connection())
