"""acceptance_dbguard.py — تحويل قاعدة البيانات لتستات، وإثبات إن قاعدة واليد ما اتلمستش.

الفكرة: قاعدة البيانات في التطبيق بتتقرا من `database.DB_PATH` عند كل استدعاء
(database.py:14)، فإحنا بنغيّر المتغير ده لعملية التست كلها بدل ما نلمس أي كود
منتج أو أي تست قديم.

    guard = Redirect(BASE)          # بيعمل ملف مؤقت + env للعمليات الفرعية
    guard.apply_in_process()        # للعملية الحالية
    env = guard.env()               # لأي subprocess (sitecustomize بيحوّل قبل أي import)
    ...
    guard.cleanup()

و`snapshot(path)` بياخد هاش `db` + `-wal` + `-shm` وعدد صفوف tasks/task_logs/settings،
عشان التأكيد يغطي الـWAL (القاعدة شغالة journal_mode=wal).
"""
import contextlib
import hashlib
import json
import os
import sqlite3
import tempfile
import threading
import time
from pathlib import Path

SITECUSTOMIZE = '''"""بيتحمّل تلقائيًا في أي عملية Python على PYTHONPATH — بيحوّل قاعدة البيانات لتست مؤقت."""
import os

try:
    import database
    _target = os.environ.get("QUREO_TEST_DB")
    if _target:
        import pathlib
        database.DB_PATH = pathlib.Path(_target)
        database.init_db()
except Exception:
    pass
'''


class Redirect:
    def __init__(self, base_dir):
        self.base_dir = Path(base_dir)
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "acceptance_redirect.db"
        self._site = Path(self.tmp.name) / "sitecustomize.py"
        self._site.write_text(SITECUSTOMIZE, encoding="utf-8")

    def apply_in_process(self):
        import database
        self._old = database.DB_PATH
        database.DB_PATH = self.db_path
        database.init_db()
        return self.db_path

    def restore_in_process(self):
        import database
        if getattr(self, "_old", None) is not None:
            database.DB_PATH = self._old

    def env(self, extra=None):
        env = dict(os.environ)
        env["PYTHONPATH"] = os.pathsep.join(
            [str(Path(self.tmp.name)), str(self.base_dir)] +
            ([env["PYTHONPATH"]] if env.get("PYTHONPATH") else []))
        env["QUREO_TEST_DB"] = str(self.db_path)
        env["QUREO_BASIC_AUTH"] = ""
        if extra:
            env.update(extra)
        return env

    def cleanup(self):
        self.restore_in_process()
        self.tmp.cleanup()


def snapshot(db_path):
    """هاش الملف + الـWAL + الـSHM، وعدد صفوف الجداول المهمة.

    بنقرا البايتات بـopen('rb') وبنعدّ على **نسخة** من الملف، عشان فتح القاعدة
    بـSQLite (حتى للقراءة) بيعمل/بيعدّل ملفات -wal و-shm، وساعتها هنقيس أثر
    إحنا سببنا فيه بدل ما نقيس أثر التستات.
    """
    db = Path(db_path)
    files, raw = {}, {}
    for suffix, label in (("", "db"), ("-wal", "wal"), ("-shm", "shm")):
        path = Path(str(db) + suffix)
        if path.exists():
            data = path.read_bytes()
            raw[label] = data
            files[label] = hashlib.sha256(data).hexdigest()
        else:
            files[label] = None
    counts = {}
    with tempfile.TemporaryDirectory() as tmpdir:
        copy = Path(tmpdir) / "copy.db"
        if "db" not in raw:
            return {"files": files, "counts": {"error": "قاعدة البيانات مش موجودة"}}
        copy.write_bytes(raw["db"])
        if "wal" in raw:
            Path(str(copy) + "-wal").write_bytes(raw["wal"])
        try:
            conn = sqlite3.connect(str(copy), timeout=10)
            try:
                for table in ("tasks", "task_logs", "settings"):
                    try:
                        counts[table] = conn.execute(
                            "SELECT count(*) FROM %s" % table).fetchone()[0]
                    except sqlite3.Error:
                        counts[table] = None
            finally:
                conn.close()
        except sqlite3.Error as exc:
            counts["error"] = str(exc)
    return {"files": files, "counts": counts}


@contextlib.contextmanager
def redirected(base_dir):
    """سياق بيحوّل القاعدة ويرجّع كل حاجة في finally — حتى لو اللي جواه رمى استثناء."""
    redirect = Redirect(base_dir)
    redirect.apply_in_process()
    try:
        yield redirect
    finally:
        redirect.cleanup()


def open_handles(db_path):
    """أي file descriptor في العملية الحالية فاتح على القاعدة الحقيقية أو ملفاتها الجانبية."""
    db = Path(db_path).resolve()
    fd_dir = Path("/proc/self/fd")
    if not fd_dir.exists():
        return None  # مش لينكس
    hits = []
    for fd in fd_dir.iterdir():
        try:
            target = os.readlink(fd)
        except OSError:
            continue
        if str(db) in target:
            hits.append(target)
    return hits


def integrity_check(db_path):
    """PRAGMA integrity_check على **نسخة** من الملف — من غير أي لمس للأصل."""
    db = Path(db_path)
    if not db.exists():
        return "missing"
    raw = db.read_bytes()
    with tempfile.TemporaryDirectory() as tmpdir:
        copy = Path(tmpdir) / "copy.db"
        copy.write_bytes(raw)
        for suffix in ("-wal", "-shm"):
            side = Path(str(db) + suffix)
            if side.exists():
                Path(str(copy) + suffix).write_bytes(side.read_bytes())
        conn = sqlite3.connect(str(copy), timeout=10)
        try:
            return conn.execute("PRAGMA integrity_check").fetchone()[0]
        except sqlite3.Error as exc:
            return "error: %s" % exc
        finally:
            conn.close()


def file_hashes(db_path):
    """هاش الملفات التلاتة بس (قراءة بايتات، من غير أي فتح بـSQLite). سريع للـwatchdog."""
    db = Path(db_path)
    out = {}
    for suffix, label in (("", "db"), ("-wal", "wal"), ("-shm", "shm")):
        path = Path(str(db) + suffix)
        out[label] = hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else None
    return out


class Watchdog:
    """بيراقب ملفات قاعدة واليد أثناء التشغيل، وأول تغيير بيتسجّل فورًا."""

    def __init__(self, db_path, interval=0.5):
        self.db_path = Path(db_path)
        self.interval = interval
        self.baseline = file_hashes(self.db_path)
        self.violation = None
        self.polls = 0
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True, name="dbguard-watchdog")

    def _run(self):
        while not self._stop.is_set():
            self.polls += 1
            now = file_hashes(self.db_path)
            if now != self.baseline:
                self.violation = {"at": time.strftime("%H:%M:%S"), "before": self.baseline,
                                  "after": now}
                return
            self._stop.wait(self.interval)

    def start(self):
        self._thread.start()
        return self

    def stop(self):
        self._stop.set()
        self._thread.join(timeout=5)


def compare(before, after):
    files_match = {k: before["files"].get(k) == after["files"].get(k)
                   for k in ("db", "wal", "shm")}
    counts_match = {k: before["counts"].get(k) == after["counts"].get(k)
                    for k in ("tasks", "task_logs", "settings")}
    return {
        "files_match": files_match,
        "counts_match": counts_match,
        "all_files_match": all(files_match.values()),
        "all_counts_match": all(counts_match.values()),
        "before": before,
        "after": after,
    }


def describe(report):
    b, a = report["before"]["counts"], report["after"]["counts"]
    return ("tasks %s→%s | logs %s→%s | settings %s→%s | db %s | wal %s | shm %s" % (
        b.get("tasks"), a.get("tasks"), b.get("task_logs"), a.get("task_logs"),
        b.get("settings"), a.get("settings"),
        "مطابق" if report["files_match"]["db"] else "مختلف",
        "مطابق" if report["files_match"]["wal"] else "مختلف",
        "مطابق" if report["files_match"]["shm"] else "مختلف"))


if __name__ == "__main__":
    print(json.dumps(snapshot(Path(__file__).resolve().parent / "data" / "qureo_v6.db"),
                     ensure_ascii=False, indent=1))
