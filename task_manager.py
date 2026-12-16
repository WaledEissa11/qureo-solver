"""task_manager.py — إدارة المهام + thread آمن + تقدم حي."""
import json
import threading
import uuid
from datetime import datetime, timezone

from database import get_db

TASK_LOCK = threading.RLock()
STOP_EVENTS = {}
RUNNING_THREADS = {}

TERMINAL_STATUSES = {"completed", "stopped", "failed"}
VALID_STATUSES = {"created", "running", "stopping", "stopped", "completed", "failed", "interrupted"}


def now():
    return datetime.now(timezone.utc).isoformat()


def create_task(initial_data=None):
    task_id = uuid.uuid4().hex[:12]
    ts = now()
    cp = json.dumps(initial_data if initial_data else {}, ensure_ascii=False)
    with get_db() as db:
        db.execute(
            "INSERT INTO tasks (id, status, progress, created_at, updated_at, error, checkpoint_data) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (task_id, "created", 0, ts, ts, None, cp),
        )
    return task_id


def add_log(task_id, message):
    with get_db() as db:
        exists = db.execute("SELECT id FROM tasks WHERE id = ?", (task_id,)).fetchone()
        if not exists:
            raise ValueError("Task not found")
        db.execute(
            "INSERT INTO task_logs (task_id, message, created_at) VALUES (?, ?, ?)",
            (task_id, str(message), now()),
        )


def update_task(task_id, status=None, progress=None, error=None):
    if status is not None and status not in VALID_STATUSES:
        raise ValueError("Invalid status")
    with get_db() as db:
        task = db.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
        if not task:
            raise ValueError("Task not found")
        new_status = status if status is not None else task["status"]
        new_progress = progress if progress is not None else task["progress"]
        new_error = error if error is not None else task["error"]
        if not 0 <= new_progress <= 100:
            raise ValueError("Progress must be 0-100")
        started_at = task["started_at"]
        finished_at = task["finished_at"]
        if new_status == "running" and started_at is None:
            started_at = now()
        if new_status in TERMINAL_STATUSES:
            finished_at = now()
        db.execute(
            "UPDATE tasks SET status=?, progress=?, updated_at=?, error=?, started_at=?, finished_at=? WHERE id=?",
            (new_status, new_progress, now(), new_error, started_at, finished_at, task_id),
        )


def save_checkpoint(task_id, checkpoint, data=None, progress=None):
    if not isinstance(checkpoint, int) or checkpoint < 0:
        raise ValueError("Invalid checkpoint")
    if progress is not None and not 0 <= progress <= 100:
        raise ValueError("Invalid progress")
    cp = json.dumps(data if data is not None else {}, ensure_ascii=False)
    with get_db() as db:
        task = db.execute("SELECT status FROM tasks WHERE id = ?", (task_id,)).fetchone()
        if not task:
            raise ValueError("Task not found")
        if task["status"] not in {"running", "stopping"}:
            raise RuntimeError("Task not running")
        if progress is None:
            db.execute(
                "UPDATE tasks SET checkpoint=?, checkpoint_data=?, updated_at=? WHERE id=?",
                (checkpoint, cp, now(), task_id),
            )
        else:
            db.execute(
                "UPDATE tasks SET checkpoint=?, checkpoint_data=?, progress=?, updated_at=? WHERE id=?",
                (checkpoint, cp, progress, now(), task_id),
            )


def get_task(task_id):
    with get_db() as db:
        row = db.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
        return dict(row) if row else None


def get_task_logs(task_id, limit=None):
    """Task log lines, oldest first. With limit, only the newest `limit` lines
    are read (the UI only shows the tail, so polling a long task stays small)."""
    with get_db() as db:
        if limit:
            rows = db.execute(
                "SELECT message, created_at FROM task_logs WHERE task_id = ? ORDER BY id DESC LIMIT ?",
                (task_id, int(limit)),
            ).fetchall()
            rows = list(reversed(rows))
        else:
            rows = db.execute(
                "SELECT message, created_at FROM task_logs WHERE task_id = ? ORDER BY id ASC",
                (task_id,),
            ).fetchall()
        return [dict(r) for r in rows]


# ---------- worker ----------
def _ai_worker(task_id, stop_event):
    try:
        task = get_task(task_id)
        if not task:
            raise ValueError("Task not found")
        task_data = json.loads(task["checkpoint_data"]) if task["checkpoint_data"] else {}
        add_log(task_id, "بدء الاتصال بمحرك الذكاء الاصطناعي...")
        if stop_event.is_set():
            update_task(task_id, status="stopped")
            return

        if task_data.get("task_type") == "research":
            from research_engine import ResearchEngine
            engine = ResearchEngine()

            def progress_cb(step, total, msg, pct=None):
                if stop_event.is_set():
                    raise RuntimeError("Stopped by user")
                if pct is None and total:
                    pct = min(99, int((step / total) * 100))
                if pct is not None:
                    update_task(task_id, progress=pct)
                add_log(task_id, msg)

            result = engine.generate_project(task_data, progress_cb=progress_cb)
        else:
            from ai_engine import AIEngine
            result = AIEngine().analyze_and_solve(
                instructions=task_data.get("instructions", ""),
                current_code=task_data.get("current_code", ""),
                language_hint=task_data.get("language_hint", "auto"),
            )

        if stop_event.is_set():
            update_task(task_id, status="stopped")
            return
        if "error" in result:
            raise Exception(result["error"])

        add_log(task_id, "تم استلام النتيجة بنجاح وحفظها.")
        save_checkpoint(
            task_id, checkpoint=1,
            data={"result": result, "original_data": task_data},
            progress=100,
        )
        update_task(task_id, status="completed", progress=100)
        add_log(task_id, "اكتملت المهمة بنجاح.")
    except Exception as exc:
        try:
            if stop_event.is_set():
                update_task(task_id, status="stopped")
                add_log(task_id, "تم إيقاف المهمة بناءً على طلب المستخدم.")
            else:
                detail = str(exc)
                headline = detail.split("||")[0].strip()
                update_task(task_id, status="failed", error=headline or detail)
                add_log(task_id, f"فشل التنفيذ: {detail}")
        except Exception:
            pass
    finally:
        with TASK_LOCK:
            STOP_EVENTS.pop(task_id, None)
            RUNNING_THREADS.pop(task_id, None)
        # a task must never be left in a non-terminal state: if the worker died
        # before it could record an outcome, close it here instead of leaving the
        # UI polling a task that will never move again.
        try:
            task = get_task(task_id)
            if task and task["status"] in {"running", "stopping", "created"}:
                update_task(task_id, status="failed",
                            error="توقف غير متوقع في التنفيذ — جرّب توليد المشروع تاني")
                add_log(task_id, "توقف غير متوقع في التنفيذ. المهمة اتقفلت كفاشلة بدل ما تفضل معلقة.")
        except Exception:
            pass


def _launch_task(task_id):
    with TASK_LOCK:
        if task_id in RUNNING_THREADS:
            return False
        with get_db() as db:
            task = db.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
            if not task:
                raise ValueError("Task not found")
            if task["status"] not in {"created", "interrupted", "stopped"}:
                return False
            db.execute(
                "UPDATE tasks SET status='running', attempts=attempts+1, "
                "started_at=COALESCE(started_at, ?), finished_at=NULL, error=NULL, updated_at=? "
                "WHERE id=?",
                (now(), now(), task_id),
            )
        stop_event = threading.Event()
        thread = threading.Thread(
            target=_ai_worker, args=(task_id, stop_event),
            daemon=True, name=f"task-{task_id}",
        )
        STOP_EVENTS[task_id] = stop_event
        RUNNING_THREADS[task_id] = thread
        try:
            thread.start()
        except Exception as exc:
            STOP_EVENTS.pop(task_id, None)
            RUNNING_THREADS.pop(task_id, None)
            update_task(task_id, status="failed", error=str(exc))
            raise
        return True


def start_ai_task(task_data):
    task_id = create_task(initial_data=task_data)
    if not _launch_task(task_id):
        raise RuntimeError("Could not start task")
    return task_id


def start_research_task(task_data):
    task_id = create_task(initial_data=task_data)
    if not _launch_task(task_id):
        raise RuntimeError("Could not start research task")
    return task_id


def resume_task(task_id):
    return _launch_task(task_id)


def recover_interrupted_tasks():
    recovered = []
    with get_db() as db:
        rows = db.execute("SELECT id FROM tasks WHERE status IN ('running', 'stopping')").fetchall()
        for row in rows:
            tid = row["id"]
            db.execute("UPDATE tasks SET status='interrupted', updated_at=? WHERE id=?", (now(), tid))
            db.execute(
                "INSERT INTO task_logs (task_id, message, created_at) VALUES (?, ?, ?)",
                (tid, "تم اكتشاف انقطاع سابق. المهمة جاهزة للمراجعة والاستئناف.", now()),
            )
            recovered.append(tid)
    return recovered


def stop_task(task_id):
    with TASK_LOCK:
        event = STOP_EVENTS.get(task_id)
        if event is None:
            return False
        task = get_task(task_id)
        if not task or task["status"] != "running":
            return False
        update_task(task_id, status="stopping")
        add_log(task_id, "تم استلام طلب الإيقاف.")
        event.set()
        return True
