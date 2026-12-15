import sqlite3
from contextlib import contextmanager

from config import DB_PATH, ensure_directories

SCHEMA_VERSION = 1


@contextmanager
def get_db():
    ensure_directories()
    db = sqlite3.connect(DB_PATH)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def _ensure_column(db, table, column, definition):
    columns = {
        row["name"]
        for row in db.execute(f"PRAGMA table_info({table})").fetchall()
    }
    if column not in columns:
        db.execute(
            f"ALTER TABLE {table} ADD COLUMN {column} {definition}"
        )


def init_db():
    with get_db() as db:
        db.execute("BEGIN IMMEDIATE")

        db.execute("""
            CREATE TABLE IF NOT EXISTS tasks (
                id TEXT PRIMARY KEY,
                status TEXT NOT NULL,
                progress INTEGER DEFAULT 0,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                error TEXT
            )
        """)

        db.execute("""
            CREATE TABLE IF NOT EXISTS task_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                task_id TEXT NOT NULL,
                message TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY(task_id) REFERENCES tasks(id)
            )
        """)

        _ensure_column(
            db, "tasks", "checkpoint",
            "INTEGER NOT NULL DEFAULT 0"
        )
        _ensure_column(
            db, "tasks", "checkpoint_data",
            "TEXT NOT NULL DEFAULT '{}'"
        )
        _ensure_column(
            db, "tasks", "attempts",
            "INTEGER NOT NULL DEFAULT 0"
        )
        _ensure_column(db, "tasks", "started_at", "TEXT")
        _ensure_column(db, "tasks", "finished_at", "TEXT")

        db.execute("""
            CREATE INDEX IF NOT EXISTS idx_task_logs_task_id
            ON task_logs(task_id)
        """)

        db.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")


def get_tables():
    with get_db() as db:
        rows = db.execute("""
            SELECT name FROM sqlite_master
            WHERE type = 'table'
            ORDER BY name
        """).fetchall()
        return [row["name"] for row in rows]
