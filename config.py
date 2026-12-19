import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"

# .env بيتقرأ قبل أي os.getenv — عشان الإعدادات اللي فيه تشتغل فعلًا
try:
    from dotenv import load_dotenv
    load_dotenv(BASE_DIR / ".env")
    _home_env = Path.home() / ".bahthlab.env"
    if _home_env.exists():
        load_dotenv(_home_env)
except Exception:
    pass
LOG_DIR = BASE_DIR / "logs"
DB_PATH = DATA_DIR / "qureo_v6.db"

def _int_env(name, default):
    """قراءة رقم من البيئة — لو القيمة مش رقم، رسالة واضحة بدل Traceback عند الإقلاع."""
    raw = (os.getenv(name) or "").strip()
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError:
        raise RuntimeError(
            f"الإعداد {name} في .env لازم يكون رقم، لكن قيمته «{raw}»."
        ) from None


HOST = os.getenv("QUREO_HOST", "127.0.0.1")
PORT = _int_env("QUREO_PORT", 5000)

GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash")
GEMINI_TIMEOUT = _int_env("GEMINI_TIMEOUT", 90)

MAX_CONTENT_LENGTH = _int_env("QUREO_MAX_CONTENT_LENGTH", 2 * 1024 * 1024)

def ensure_directories():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    LOG_DIR.mkdir(parents=True, exist_ok=True)

ensure_directories()
