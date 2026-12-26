"""task_manager.py — إدارة المهام + thread آمن + تقدم حي."""
import json
import os
import re
import threading
import time
import uuid
from datetime import datetime, timezone

from database import get_db, task_label

TASK_LOCK = threading.RLock()
STOP_EVENTS = {}
RUNNING_THREADS = {}

TERMINAL_STATUSES = {"completed", "stopped", "failed"}
VALID_STATUSES = {"created", "running", "stopping", "stopped", "completed", "failed", "interrupted"}

# الحصة المجانية: البحث بيتوقف محفوظاً ويرجع لوحده — مش بيفشل
MAX_AUTO_RESUMES = 6          # بعد كده بيستنى ضغطة استئناف من المستخدم
QUOTA_WAIT_BASE = 60          # أقل انتظار بين محاولتين (ثانية)
QUOTA_WAIT_CAP = 1800         # أقصى انتظار (نص ساعة)
RESUME_TIMERS = {}

# أي مفتاح ممكن يوصل للّوج أو لحقل error لازم يتشطب قبل التخزين —
# task_logs و/api/tasks بيرجعوا للمتصفح، وممكن حد يبعت اللوج لحد تاني.
_SECRET_PATTERNS = [
    (re.compile(r"(?i)([?&](?:key|api_key|apikey|token)=)[^&\s'\"]+"), r"\1***"),
    (re.compile(r"AIza[0-9A-Za-z_\-]{20,}"), "***"),
    (re.compile(r"\b(?:sk|gsk)[-_][A-Za-z0-9_\-]{16,}"), "***"),
    (re.compile(r"(?i)bearer\s+[A-Za-z0-9._\-]{12,}"), "Bearer ***"),
]


def redact(text):
    """يشيل أي مفتاح/توكن من نص قبل ما يتخزن أو يترجع."""
    if text is None:
        return None
    s = str(text)
    for pat, rep in _SECRET_PATTERNS:
        s = pat.sub(rep, s)
    return s


def now():
    return datetime.now(timezone.utc).isoformat()


def pdf_cache_path(task_id, template="ministry"):
    """مسار نسخة PDF محفوظة لمهمة معيّنة."""
    d = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "pdf_cache")
    try:
        os.makedirs(d, exist_ok=True)
    except Exception:
        return None
    safe = "".join(c for c in str(task_id) if c.isalnum() or c in "-_")[:60]
    # template بييجي من ?template= في الرابط، فبينضف بنفس طريقة task_id —
    # من غير كده ممكن يدخّل مسار كامل جوه اسم الملف.
    safe_tpl = "".join(c for c in str(template) if c.isalnum() or c in "-_")[:20]
    path = os.path.join(d, safe + "_" + safe_tpl + ".pdf")
    # تحقق أخير: الملف لازم يفضل جوه مجلد الكاش، وإلا مفيش مسار.
    try:
        root = os.path.realpath(d)
        real = os.path.realpath(path)
        if os.path.commonpath([root, real]) != root:
            return None
    except (ValueError, OSError):
        return None
    return path


def prebuild_pdf(task_id, result, delay=3.0):
    """يبني الـPDF في الخلفية أول ما البحث يخلص.

    التوليد بيبني المستند مرتين، فبدل ما الطالب يستنى وقت التحميل، بنعمله
    هنا مرة واحدة والملف يبقى جاهز لما يدوس.
    """
    try:
        if delay:
            time.sleep(delay)
        path = pdf_cache_path(task_id)
        if not path or os.path.exists(path):
            return
        from ministry_pdf import build_ministry_pdf_bytes
        data = build_ministry_pdf_bytes(result)
        if not data or len(data) < 800:
            return
        tmp = path + ".tmp"
        with open(tmp, "wb") as f:
            f.write(data)
        os.replace(tmp, path)
    except Exception:
        pass


def create_task(initial_data=None, created_by="", origin_chat="", order_id=""):
    """origin_chat = الشات اللي طلب البحث، وorder_id = رقم الطلب في بوت الطلبات.

    الاتنين بيتحفظوا جوه checkpoint_data مع باقي بيانات المهمة، فبيرجعوا مع
    original في الـworker من غير عمود جديد. المهمة اللي مالهاش طلب بتفضل
    شغالة عادي ومن غير order_id.
    """
    task_id = uuid.uuid4().hex[:12]
    ts = now()
    data = dict(initial_data) if initial_data else {}
    origin = str(origin_chat or data.get("origin_chat") or "").strip()[:40]
    if origin:
        data["origin_chat"] = origin
    order = str(order_id or data.get("order_id") or "").strip()[:40]
    if order:
        data["order_id"] = order
    cp = json.dumps(data, ensure_ascii=False)
    kind, title = task_label(data)
    who = str(created_by or data.get("created_by") or "").strip()[:40]
    with get_db() as db:
        db.execute(
            "INSERT INTO tasks (id, status, progress, created_at, updated_at, error, "
            "checkpoint_data, kind, title, created_by) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (task_id, "created", 0, ts, ts, None, cp, kind, title, who or None),
        )
    return task_id


def add_log(task_id, message):
    with get_db() as db:
        exists = db.execute("SELECT id FROM tasks WHERE id = ?", (task_id,)).fetchone()
        if not exists:
            raise ValueError("Task not found")
        db.execute(
            "INSERT INTO task_logs (task_id, message, created_at) VALUES (?, ?, ?)",
            (task_id, redact(message), now()),
        )


def update_task(task_id, status=None, progress=None, error=None):
    """بيحدّث الأعمدة المطلوبة بس.

    مش بيقرأ الصف ويكتبه تاني: تحديث التقدم كان ممكن يرجّع الحالة لـrunning
    لو المستخدم داس إيقاف في نفس اللحظة.
    """
    if status is not None and status not in VALID_STATUSES:
        raise ValueError("Invalid status")
    if progress is not None and not 0 <= progress <= 100:
        raise ValueError("Progress must be 0-100")
    sets, args = ["updated_at=?"], [now()]
    if status is not None:
        sets.append("status=?")
        args.append(status)
        if status == "running":
            sets.append("started_at=COALESCE(started_at, ?)")
            args.append(now())
        if status in TERMINAL_STATUSES:
            sets.append("finished_at=?")
            args.append(now())
    if progress is not None:
        sets.append("progress=?")
        args.append(progress)
    if error is not None:
        sets.append("error=?")
        args.append(redact(error))
    with get_db() as db:
        cur = db.execute(f"UPDATE tasks SET {', '.join(sets)} WHERE id=?",
                         (*args, task_id))
        if cur.rowcount == 0:
            raise ValueError("Task not found")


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


def find_tasks_by_order(order_ids):
    """order_id -> أحدث مهمة اتعملت للطلب ده.

    مفيش عمود جديد: رقم الطلب محفوظ جوه checkpoint_data مع بيانات المهمة.
    المهام اللي مالهاش order_id بتتخطى، فمابتظهرش على أي طلب. أي خطأ في
    القراءة بيرجّع {} — البوت بيفضل شغال من غير حالة الورقة.
    """
    wanted = set()
    for oid in (order_ids or []):
        oid = str(oid or "").strip()
        if oid:
            wanted.add(oid)
    if not wanted:
        return {}
    out = {}
    try:
        with get_db() as db:
            rows = db.execute(
                "SELECT id, status, progress, title, created_at, checkpoint_data "
                "FROM tasks ORDER BY created_at DESC").fetchall()
    except Exception:
        return {}
    for row in rows:
        try:
            data = json.loads(row["checkpoint_data"] or "{}")
        except Exception:
            continue
        if not isinstance(data, dict):
            continue
        oid = str(data.get("order_id") or "").strip()
        if oid not in wanted:
            continue
        entry = out.get(oid)
        if entry is None:
            out[oid] = {"id": row["id"], "status": row["status"],
                        "progress": row["progress"], "title": row["title"],
                        "count": 1}
        else:
            entry["count"] += 1
    return out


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
        # بعد أول checkpoint، task_data بقت wrapper فيه original_data وstate.
        # original لازم يتعرّف قبل أي فرع — مش جوه فرع الأبحاث بس.
        original = task_data.get("original_data") or task_data
        add_log(task_id, "بدء الاتصال بمحرك الذكاء الاصطناعي...")
        if stop_event.is_set():
            update_task(task_id, status="stopped")
            return

        if task_data.get("task_type") == "research":
            from ai_providers import QuotaExhausted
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

            resume_state = task_data.get("state") or None
            resume_attempts = int(task_data.get("resume_attempts") or 0)

            def checkpoint_cb(state_now):
                """كل قسم بيخلص بيتحفظ — البحث بيكمّل من هنا مش من الأول."""
                done = len(state_now.get("individual") or [])
                save_checkpoint(
                    task_id, checkpoint=1,
                    data={"task_type": "research", "original_data": original,
                          "state": state_now, "resume_attempts": resume_attempts},
                    progress=min(95, 10 + 10 * done),
                )

            try:
                result = engine.generate_project(
                    original, progress_cb=progress_cb,
                    checkpoint_cb=checkpoint_cb, resume=resume_state)
            except QuotaExhausted as exc:
                # مش فشل: بنحفظ الحالة ونسيبه يرجع لوحده
                _park_for_quota(task_id, original, exc, resume_attempts)
                return
        else:
            from ai_engine import AIEngine
            result = AIEngine().analyze_and_solve(
                instructions=original.get("instructions", ""),
                current_code=original.get("current_code", ""),
                language_hint=original.get("language_hint", "auto"),
            )

        if stop_event.is_set():
            update_task(task_id, status="stopped")
            return
        if "error" in result:
            raise Exception(result["error"])

        add_log(task_id, "تم استلام النتيجة بنجاح وحفظها.")
        save_checkpoint(
            task_id, checkpoint=1,
            data={"result": result, "original_data": original},
            progress=100,
        )
        update_task(task_id, status="completed", progress=100)
        add_log(task_id, "اكتملت المهمة بنجاح.")
        # بوابة التسليم: مفيش ورقة بتوصل لحد غير وهي عدّاة. الفحص بيحصل مرة
        # واحدة هنا، والنتيجة هي اللي بتقرر مين ياخد إيه:
        #   عدّت  = إشعار الطالب + ملفات صاحب الموقع.
        #   وقفت = تنبيه لصاحب الموقع بس، والطالب مش بيوصله أي حاجة.
        _is_paper = (task_data.get("task_type") == "research"
                     or "individual_research" in (result or {}))
        _gate_ok, _gate_fails, _gate_pdf = True, [], None
        if _is_paper:
            try:
                import delivery_gate as _gate
                _gate_ok, _gate_fails, _gate_pdf = _gate.gate_result(result, task_id)
            except Exception as _g_e:
                add_log(task_id, "تعذر تشغيل بوابة التسليم: " + str(_g_e)[:120])
        if _gate_ok:
            try:
                import tg_notify
                tg_notify.notify_task_done(task_id, result, original, pdf=_gate_pdf)
            except Exception as _tg_e:
                add_log(task_id, "تعذر إرسال تيليجرام: " + str(_tg_e)[:120])
            # إشعار الشات اللي طلب البحث (لو مسجّل) + شات صاحب الموقع، باسم صاحب البحث
            try:
                import tg_bot
                _ttl = str((result or {}).get("title") or task.get("title") or "").strip()
                _by = str(task.get("created_by")
                          or original.get("created_by") or "").strip()
                _origin = str(task.get("origin_chat")
                              or original.get("origin_chat") or "").strip()
                if _ttl:
                    tg_bot.notify(_ttl, _by, _origin)
            except Exception:
                pass
        else:
            try:
                import tg_notify
                tg_notify.notify_blocked(task_id, _gate_fails)
            except Exception as _b_e:
                add_log(task_id, "تعذر إرسال تنبيه البوابة: " + str(_b_e)[:120])
            add_log(task_id, "بوابة التسليم وقفت الورقة: مفيش ملفات اتبعتت.")
        # بناء الـPDF في الخلفية عشان يبقى جاهز لما يدوس تحميل
        if _gate_ok and task_data.get("task_type") == "research":
            try:
                threading.Thread(target=prebuild_pdf, args=(task_id, result),
                                 daemon=True).start()
            except Exception:
                pass
    except Exception as exc:
        try:
            if stop_event.is_set():
                update_task(task_id, status="stopped")
                add_log(task_id, "تم إيقاف المهمة بناءً على طلب المستخدم.")
            else:
                detail = redact(exc)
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


def quota_wait_seconds(exc, attempt):
    """قد إيه نستنى قبل ما نجرب تاني — بيحترم Retry-After ويكبر تدريجياً."""
    try:
        asked = float(getattr(exc, "retry_after", None) or 0)
    except (TypeError, ValueError):
        asked = 0.0  # المزوّد رجّع Retry-After نص مش رقم
    base = max(float(QUOTA_WAIT_BASE) * 0.5, asked if asked > 0 else float(QUOTA_WAIT_BASE))
    return min(float(QUOTA_WAIT_CAP), base * (2 ** max(0, int(attempt))))


def _park_for_quota(task_id, original_data, exc, attempts_done):
    """الحصة خلصت: بنحفظ آخر قسم خلص، وبنجدول رجوع تلقائي بدل الفشل."""
    state = getattr(exc, "state", None) or {}
    wait = quota_wait_seconds(exc, attempts_done)
    resume_attempts = attempts_done + 1
    done = len(state.get("individual") or [])
    try:
        save_checkpoint(
            task_id, checkpoint=1,
            data={"task_type": "research", "original_data": original_data,
                  "state": state, "resume_attempts": resume_attempts,
                  "retry_at": time.time() + wait},
        )
    except Exception:
        pass
    auto = resume_attempts <= MAX_AUTO_RESUMES
    message = (
        f"الحصة المجانية خلصت عند كل المزوّدين. البحث محفوظ عند آخر قسم خلص "
        f"({done} أبحاث فردية). "
        + (f"هيكمّل لوحده بعد {int(wait)} ثانية." if auto else
           f"وصلنا حد المحاولات التلقائية ({MAX_AUTO_RESUMES}). اضغط استئناف لما الحصة ترجع.")
    )
    try:
        update_task(task_id, status="interrupted", error=message)
        add_log(task_id, message)
    except Exception:
        pass
    if not auto:
        return
    _schedule_resume(task_id, wait)


def _schedule_resume(task_id, wait):
    """تايمر بيرجع المهمة لوحدها لما الحصة تفضى."""
    with TASK_LOCK:
        old = RESUME_TIMERS.pop(task_id, None)
        if old is not None:
            try:
                old.cancel()
            except Exception:
                pass
        timer = threading.Timer(max(1.0, float(wait)), _auto_resume, args=(task_id,))
        timer.daemon = True
        RESUME_TIMERS[task_id] = timer
        timer.start()


def _auto_resume(task_id):
    with TASK_LOCK:
        RESUME_TIMERS.pop(task_id, None)
    try:
        task = get_task(task_id)
        if not task or task["status"] != "interrupted":
            return
        _launch_task(task_id)
    except Exception:
        pass


def schedule_pending_resumes():
    """مهام مستنية الحصة — بترجع لوحدها بعد أي إعادة تشغيل للتطبيق."""
    scheduled = []
    with get_db() as db:
        rows = db.execute(
            "SELECT id, checkpoint_data FROM tasks WHERE status='interrupted'").fetchall()
    for row in rows:
        try:
            data = json.loads(row["checkpoint_data"] or "{}")
        except Exception:
            continue
        retry_at = data.get("retry_at")
        if not retry_at:
            continue
        # السقف لازم يتطبّق هنا كمان، وإلا كل إعادة تشغيل بتفتح محاولات جديدة.
        try:
            if int(data.get("resume_attempts") or 0) > MAX_AUTO_RESUMES:
                continue
        except (TypeError, ValueError):
            continue
        _schedule_resume(row["id"], max(1.0, float(retry_at) - time.time()))
        scheduled.append(row["id"])
    return scheduled


# سقف المهام المتزامنة. على تليفون (Termux) كل مهمة = thread + نداء شبكة
# لمزوّد AI. من غير سقف، عشر مهام في نفس الوقت بيخلصوا الكوتة ويعلّقوا الجهاز.
# 3 مهام في نفس الوقت — الموقع بيستخدمه أكتر من موبايل، وكان 2
# فالتالت يستنى أو يترفض.
MAX_CONCURRENT_TASKS = int(os.getenv("QUREO_MAX_TASKS", "3"))


def _running_count():
    with get_db() as db:
        row = db.execute(
            "SELECT COUNT(*) AS n FROM tasks WHERE status IN ('running','stopping')"
        ).fetchone()
    return int(row["n"] or 0) if row else 0


def reconcile_task(task):
    """مهمة مكتوب عليها running ومفيش thread ليها في العملية دي = ماتت.

    لما التطبيق يتقفل أو الموبايل يقتله والمهمة شغالة، الصف بيفضل running
    للأبد: الشاشة بتفضل واقفة على 66% ومفيش زرار استئناف ومفيش رسالة خطأ.
    هنا بنحوّلها interrupted عشان زرار الاستئناف يظهر والمحتوى المحفوظ يتحمّل.
    """
    if not task:
        return task
    if task.get("status") not in ("running", "stopping"):
        return task
    tid = task.get("id")
    if not tid or tid in RUNNING_THREADS:
        return task
    msg = ("المهمة وقفت قبل ما تخلص (التطبيق أو الموبايل قفلها). "
           "اللي خلص محفوظ — اضغط استئناف وهي تكمل من نفس المكان.")
    try:
        update_task(tid, status="interrupted", error=msg)
        add_log(tid, msg)
    except Exception:
        pass
    return get_task(tid)


def _launch_task(task_id):
    with TASK_LOCK:
        if task_id in RUNNING_THREADS:
            return False
        with get_db() as _db:
            _st = _db.execute("SELECT status FROM tasks WHERE id=?", (task_id,)).fetchone()
        if not _st:
            raise ValueError("Task not found")
        if _st["status"] not in {"created", "interrupted", "stopped"}:
            return False
        if _running_count() >= MAX_CONCURRENT_TASKS:
            raise RuntimeError(
                f"في {MAX_CONCURRENT_TASKS} مهام شغالة بالفعل. استنى واحدة تخلص "
                f"أو قف واحدة الأول.")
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
            update_task(task_id, status="failed", error=redact(exc))
            raise
        return True


def _create_and_launch(task_data, label="task"):
    # Serialize capacity check + row creation + launch. Otherwise two concurrent
    # requests can both pass the limit check and leave an orphaned 'created' row.
    with TASK_LOCK:
        if _running_count() >= MAX_CONCURRENT_TASKS:
            raise RuntimeError(
                f"في {MAX_CONCURRENT_TASKS} مهام شغالة بالفعل. استنى واحدة تخلص أو قف واحدة الأول.")
        task_id = create_task(initial_data=task_data,
                              created_by=task_data.get("created_by") or "",
                              origin_chat=task_data.get("origin_chat") or "",
                              order_id=task_data.get("order_id") or "")
        try:
            if not _launch_task(task_id):
                raise RuntimeError(f"Could not start {label}")
        except Exception as exc:
            try:
                update_task(task_id, status="failed", error=redact(exc) or f"تعذر بدء {label}")
                add_log(task_id, f"تعذر بدء المهمة: {redact(exc)}")
            except Exception:
                pass
            raise
        return task_id


def start_ai_task(task_data):
    return _create_and_launch(task_data, "AI task")


def start_research_task(task_data):
    return _create_and_launch(task_data, "research task")


def start_research_tasks(task_data_items):
    """Start a batch only when capacity exists for the entire batch."""
    items = list(task_data_items or [])
    if not items:
        raise ValueError("At least one research task is required")
    with TASK_LOCK:
        available = max(0, MAX_CONCURRENT_TASKS - _running_count())
        if len(items) > available:
            raise RuntimeError(
                f"المتاح حاليًا تشغيل {available} مهمة فقط؛ قلّل عدد النسخ أو انتظر انتهاء مهمة.")
        ids = []
        for item in items:
            ids.append(_create_and_launch(item, "research task"))
        return ids


def resume_task(task_id):
    return _launch_task(task_id)


def recover_interrupted_tasks():
    recovered = []
    with get_db() as db:
        rows = db.execute("SELECT id, checkpoint_data FROM tasks WHERE status IN ('running', 'stopping')").fetchall()
        for row in rows:
            tid = row["id"]
            cp = {}
            try:
                cp = json.loads(row["checkpoint_data"] or "{}")
            except Exception:
                cp = {}
            state = cp.get("state") or {}
            has_state = bool(state.get("master") or state.get("individual"))
            if has_state:
                db.execute("UPDATE tasks SET status='interrupted', updated_at=? WHERE id=?", (now(), tid))
                msg = "انقطاع السيرفر — البحث محفوظ. اضغط استئناف للمتابعة."
            else:
                # مفيش حالة محفوظة، بس المهمة لسه قابلة للاستئناف من الأول — تسجيلها
                # "failed" بيمنع المستخدم من الاستئناف وبيضيّع سجل المهمة.
                db.execute("UPDATE tasks SET status='interrupted', updated_at=? WHERE id=?",
                           (now(), tid))
                msg = "انقطاع السيرفر قبل ما يبدأ التوليد — الاستئناف هيبدأ من الأول."
            db.execute("INSERT INTO task_logs (task_id, message, created_at) VALUES (?, ?, ?)",
                       (tid, msg, now()))
            recovered.append(tid)
    return recovered


def _clear_retry(task_id):
    """يشيل retry_at من الـcheckpoint — وإلا أول restart بيرجّع المهمة تشتغل."""
    task = get_task(task_id)
    try:
        data = json.loads((task or {}).get("checkpoint_data") or "{}")
    except Exception:
        return
    if data.pop("retry_at", None) is not None:
        with get_db() as db:
            db.execute("UPDATE tasks SET checkpoint_data=? WHERE id=?",
                       (json.dumps(data, ensure_ascii=False), task_id))


def stop_task(task_id):
    with TASK_LOCK:
        timer = RESUME_TIMERS.pop(task_id, None)
        if timer is not None:
            try:
                timer.cancel()
            except Exception:
                pass
        event = STOP_EVENTS.get(task_id)
    task = get_task(task_id)
    if not task:
        return False
    if event is None:
        # مهمة معلّقة على الحصة: مفيش thread يوقف، فبنلغي الاستئناف ونقفلها.
        if task["status"] == "interrupted":
            _clear_retry(task_id)
            update_task(task_id, status="stopped")
            add_log(task_id, "تم إيقاف المهمة المعلّقة وإلغاء الاستئناف التلقائي.")
            return True
        return False
    if task["status"] != "running":
        return False
    update_task(task_id, status="stopping")
    add_log(task_id, "تم استلام طلب الإيقاف.")
    event.set()
    return True
