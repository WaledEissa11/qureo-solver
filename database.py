"""SQLite schema v3 — tasks, logs, settings."""
import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone

from config import DB_PATH

SCHEMA_VERSION = 4


@contextmanager
def get_db():
    conn = sqlite3.connect(str(DB_PATH), timeout=30)
    conn.row_factory = sqlite3.Row
    # busy_timeout قبل journal_mode — لأن journal_mode بياخد قفل، ولو اتصال تاني
    # ماسك القاعدة كان بيرمي "database is locked" فورًا بدل ما يستنى.
    conn.execute("PRAGMA busy_timeout = 30000")
    try:
        conn.execute("PRAGMA journal_mode = WAL")
    except sqlite3.OperationalError:
        pass  # WAL متظبط أصلاً على القاعدة، مش لازم يتظبط كل اتصال
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _ensure_column(db, table, column, definition):
    cols = [r[1] for r in db.execute(f"PRAGMA table_info({table})").fetchall()]
    if column not in cols:
        db.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")


def now_iso():
    return datetime.now(timezone.utc).isoformat()


def _owner_name():
    """صاحب الموقع: QUREO_OWNER، وإلا يوزر الـbasic auth."""
    n = os.getenv("QUREO_OWNER", "").strip()
    if not n:
        a = os.getenv("QUREO_BASIC_AUTH", "").strip()
        if ":" in a:
            n = a.split(":", 1)[0].strip()
    return n[:80]


def _backfill_owner(db):
    """مرة واحدة: الأبحاث اللي اتسجلت قبل عمود owner بتتنسب لصاحب الموقع."""
    n = _owner_name()
    if not n:
        return
    try:
        done = db.execute(
            "SELECT value FROM settings WHERE key='owner_backfill'").fetchone()
        if done:
            return
        db.execute("UPDATE tasks SET owner=? WHERE owner IS NULL OR owner=''", (n,))
        db.execute(
            "INSERT OR REPLACE INTO settings (key, value, updated_at) VALUES (?, ?, ?)",
            ("owner_backfill", n, now_iso()))
        print("  [backfill] الأبحاث القديمة اتنسبت لـ " + n)
    except Exception:
        pass


def _migrate_legacy_db():
    """أول تشغيل مع Volume: ننقل قاعدة البيانات القديمة بدل ما نبدأ فاضية.

    من غير كده، أول ما Volume يتركب، الموقع بيشوف /data فاضي ويعمل قاعدة
    جديدة، وكل مهام صاحب الموقع تختفي من الشاشة وهي موجودة في الريبو.
    """
    try:
        from config import BASE_DIR, DATA_DIR
        legacy = BASE_DIR / "data" / "qureo_v6.db"
        target = DATA_DIR / "qureo_v6.db"
        if str(legacy) == str(target) or not legacy.exists() or target.exists():
            return False
        target.parent.mkdir(parents=True, exist_ok=True)
        import shutil
        shutil.copy2(str(legacy), str(target))
        print("  [migrate] قاعدة البيانات اتنسخت لـ " + str(target))
        return True
    except Exception as e:
        print("  [migrate] تعذر نسخ قاعدة البيانات القديمة (%s)" % type(e).__name__)
        return False


def init_db():
    _migrate_legacy_db()
    with get_db() as db:
        # نسخة السكيما: لو القاعدة أحدث من الكود، التشغيل بيكتب في جداول
        # مش فاهمها. نوقف برسالة واضحة بدل ما نخرب الداتا.
        found = db.execute("PRAGMA user_version").fetchone()[0]
        if found > SCHEMA_VERSION:
            raise RuntimeError(
                f"قاعدة البيانات نسخة {found} والكود بيفهم نسخة {SCHEMA_VERSION}. "
                f"حدّث البرنامج (git pull) أو استخدم نسخة احتياطية أقدم."
            )
        db.execute("""
            CREATE TABLE IF NOT EXISTS tasks (
                id TEXT PRIMARY KEY,
                status TEXT NOT NULL DEFAULT 'created',
                progress INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                error TEXT,
                checkpoint INTEGER NOT NULL DEFAULT 0,
                checkpoint_data TEXT,
                attempts INTEGER NOT NULL DEFAULT 0,
                started_at TEXT,
                finished_at TEXT,
                kind TEXT,
                title TEXT
            )
        """)
        db.execute("""
            CREATE TABLE IF NOT EXISTS task_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                task_id TEXT NOT NULL,
                message TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY (task_id) REFERENCES tasks(id) ON DELETE CASCADE
            )
        """)
        db.execute("""
            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
        """)
        for col, d in [
            ("checkpoint", "INTEGER NOT NULL DEFAULT 0"),
            ("checkpoint_data", "TEXT"),
            ("attempts", "INTEGER NOT NULL DEFAULT 0"),
            ("started_at", "TEXT"),
            ("finished_at", "TEXT"),
            ("kind", "TEXT"),
            ("title", "TEXT"),
            # مين عمل البحث فعلاً. قبل كده الواجهة كانت بتعرض اسم اللي فاتح
            # الصفحة دلوقتي، فكل المهام كانت بتظهر باسم واحد.
            ("created_by", "TEXT"),
        ]:
            _ensure_column(db, "tasks", col, d)
        db.execute("CREATE INDEX IF NOT EXISTS idx_task_logs_task ON task_logs(task_id)")
        db.execute("CREATE INDEX IF NOT EXISTS idx_tasks_status ON tasks(status)")
        db.execute("CREATE INDEX IF NOT EXISTS idx_tasks_created ON tasks(created_at DESC)")
        # ترحيل مرة واحدة: المهام اللي اتسجلت قبل ما نضيف العمودين.
        for row in db.execute(
                "SELECT id, checkpoint_data FROM tasks WHERE kind IS NULL").fetchall():
            try:
                _k, _t = task_label(json.loads(row["checkpoint_data"] or "{}"))
            except Exception:
                _k, _t = "unknown", ""
            db.execute("UPDATE tasks SET kind=?, title=? WHERE id=?", (_k, _t, row["id"]))
        db.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")


def task_label(data):
    """(kind, title) من بيانات المهمة.

    السجل كان بيسحب checkpoint_data كامل — ونص البحث كله جواه — عشان يطلّع
    سطر عنوان. دلوقتي التسمية بتتحسب مرة واحدة وقت الإنشاء.
    """
    d = data if isinstance(data, dict) else {}
    orig = d.get("original_data") or d
    if not isinstance(orig, dict):
        return "unknown", ""
    if orig.get("task_type") == "research" or "title" in orig:
        return "research", str(orig.get("title") or "")
    if "instructions" in orig:
        ins = str(orig.get("instructions") or "")
        return "code", (ins[:60] + "...") if ins else ""
    return "unknown", ""


def get_setting(key, default=None):
    with get_db() as db:
        row = db.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
        return row["value"] if row else default


def set_setting(key, value):
    with get_db() as db:
        db.execute(
            "INSERT INTO settings (key, value, updated_at) VALUES (?, ?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at",
            (key, str(value), now_iso())
        )


def get_all_settings():
    with get_db() as db:
        rows = db.execute("SELECT key, value FROM settings").fetchall()
        return {r["key"]: r["value"] for r in rows}
