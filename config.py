import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
LOG_DIR = BASE_DIR / "logs"
DB_PATH = DATA_DIR / "qureo_v6.db"

HOST = os.getenv("QUREO_HOST", "127.0.0.1")
PORT = int(os.getenv("QUREO_PORT", "5000"))

GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash")
GEMINI_TIMEOUT = int(os.getenv("GEMINI_TIMEOUT", "90"))

MAX_CONTENT_LENGTH = 16 * 1024

def ensure_directories():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    LOG_DIR.mkdir(parents=True, exist_ok=True)

ensure_directories()
