"""stats.py — إحصائيات حقيقية من قاعدة البيانات."""
import json
from datetime import datetime
from database import get_db

def _iso(s):
    if not s: return None
    try: return datetime.fromisoformat(s.replace("Z", "+00:00"))
    except Exception: return None

def compute_stats():
    with get_db() as db:
        rows = db.execute(
            "SELECT id, status, progress, created_at, started_at, finished_at, checkpoint_data FROM tasks"
        ).fetchall()

    total = len(rows)
    by_status = {}
    for r in rows:
        s = r["status"]
        by_status[s] = by_status.get(s, 0) + 1

    completed = by_status.get("completed", 0)
    failed = by_status.get("failed", 0)
    running = by_status.get("running", 0) + by_status.get("created", 0) + by_status.get("stopping", 0)
    interrupted = by_status.get("interrupted", 0) + by_status.get("stopped", 0)
    success_rate = round((completed / total * 100) if total else 0, 1)

    total_words = 0
    subjects = {}
    bad_rows = 0
    for r in rows:
        if r["status"] != "completed" or not r["checkpoint_data"]:
            continue
        try:
            cd = json.loads(r["checkpoint_data"])
            res = cd.get("result") or {}
            if isinstance(res, dict) and "individual_research" in res:
                total_words += int(res.get("word_count_estimate", 0) or 0)
                subj = res.get("subject") or ""
                if subj:
                    subjects[subj] = subjects.get(subj, 0) + 1
        except Exception:
            bad_rows += 1

    most_subject = max(subjects, key=subjects.get) if subjects else None

    durations = []
    for r in rows:
        if r["status"] != "completed": continue
        st = _iso(r["started_at"]); fn = _iso(r["finished_at"])
        if st and fn:
            d = (fn - st).total_seconds()
            if 0 < d < 3600:
                durations.append(d)
    avg_duration = round(sum(durations) / len(durations), 1) if durations else 0

    return {
        "total": total, "completed": completed, "failed": failed,
        "running": running, "interrupted": interrupted,
        "success_rate": success_rate, "total_words": total_words,
        "most_used_subject": most_subject,
        "avg_duration_seconds": avg_duration, "by_status": by_status,
        "bad_rows": bad_rows,
    }
