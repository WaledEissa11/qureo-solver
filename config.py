import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent

# على استضافة فيها Volume (زي /data على Railway) بنكتب فيه، وإلا بنرجع
# لنفس المسار القديم جنب الكود. مفيش متغير بيئة مطلوب، ومفيش تغيير سلوك
# لما ميكونش فيه Volume.
VOLUME_DIR = Path(os.getenv("QUREO_VOLUME_DIR") or "/data")


def resolve_data_dir(volume=None, fallback=None):
    """مجلد البيانات: الـVolume لو موجود وبيتكتب فيه، وإلا المجلد جنب الكود."""
    volume = Path(volume) if volume is not None else VOLUME_DIR
    fallback = Path(fallback) if fallback is not None else (BASE_DIR / "data")
    try:
        if volume.is_dir() and os.access(str(volume), os.W_OK):
            return volume
    except Exception:
        pass
    return fallback


DATA_DIR = resolve_data_dir()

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
# PORT بيتحدد من المنصة (Railway بيحط PORT)، وQUREO_PORT بيفضل يغلب محليًا
PORT = _int_env("QUREO_PORT", _int_env("PORT", 5000))

GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash")
GEMINI_TIMEOUT = _int_env("GEMINI_TIMEOUT", 90)

MAX_CONTENT_LENGTH = _int_env("QUREO_MAX_CONTENT_LENGTH", 2 * 1024 * 1024)

def ensure_directories():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    LOG_DIR.mkdir(parents=True, exist_ok=True)

ensure_directories()
