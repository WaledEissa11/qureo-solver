import hmac
import json
import os
import re
import ipaddress
import threading
from datetime import datetime, timezone
from urllib.parse import urlparse
from flask import Flask, jsonify, request, render_template, Response
from config import HOST, PORT, GEMINI_MODEL, MAX_CONTENT_LENGTH
from database import init_db, get_db, get_all_settings, set_setting
import research_spec
import task_manager as tm

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = MAX_CONTENT_LENGTH
app.config["TEMPLATES_AUTO_RELOAD"] = True

ALLOW_LAN = os.getenv("QUREO_ALLOW_LAN", "0") == "1"
EXTRA_HOSTS = {h.strip().lower() for h in os.getenv("QUREO_EXTRA_HOSTS", "").split(",") if h.strip()}
BASIC_AUTH = os.getenv("QUREO_BASIC_AUTH", "").strip()


def _current_user():
    """يوزر الدخول الحالي — بيتمسك مع كل بحث عشان الإحصاء يفرّق مين عمل إيه."""
    try:
        a = request.authorization
        return ((getattr(a, "username", "") or "") if a else "").strip()[:80]
    except Exception:
        return ""
# fail closed: a tunnelled host must have auth unless explicitly waived
ALLOW_TUNNEL_NO_AUTH = os.getenv("QUREO_ALLOW_TUNNEL_NO_AUTH", "0") == "1"


# ---- topics.json: parsed once, re-read only when the file changes ----
_TOPICS_CACHE = {"mtime": None, "data": {}}


def load_topics():
    """Return topics.json as a dict. Cached by mtime so a page load or a
    topics request does not re-read and re-parse the file every time."""
    from pathlib import Path as _P
    tp = _P(__file__).resolve().parent / "topics.json"
    try:
        mtime = tp.stat().st_mtime
    except OSError:
        _TOPICS_CACHE["mtime"], _TOPICS_CACHE["data"] = None, {}
        return {}
    if _TOPICS_CACHE["mtime"] == mtime:
        return _TOPICS_CACHE["data"]
    try:
        data = json.loads(tp.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            data = {}
    except Exception as exc:
        app.logger.warning("topics.json could not be read: %s", exc)
        data = {}
    _TOPICS_CACHE["mtime"] = mtime
    _TOPICS_CACHE["data"] = data
    return data


LOG_TAIL = 200
MAX_TITLE_LEN = 300
MAX_NAME_LEN = 60
MAX_SUBQ_LEN = 2000


def split_team(raw):
    if not isinstance(raw, str):
        return []
    return [n.strip() for n in re.split(r"[,\n،;]+", raw) if n.strip()]


def validate_research_payload(data):
    """Return an Arabic error message for a bad payload, or None when it is fine."""
    if not isinstance(data, dict):
        return "بيانات غير صالحة"
    if not isinstance(data.get("title"), str):
        return "عنوان البحث لازم يكون نصًا"
    if not isinstance(data.get("team"), str):
        return "بيانات فريق البحث لازم تكون نصًا"
    sub_questions = data.get("sub_questions", "")
    if sub_questions is not None and not isinstance(sub_questions, str):
        return "الأسئلة الفرعية لازم تكون نصًا"
    title = data.get("title", "").strip()
    if not title:
        return "عنوان البحث مطلوب"
    if len(title) > MAX_TITLE_LEN:
        return f"عنوان البحث طويل جدًا — الحد {MAX_TITLE_LEN} حرف"
    names = split_team(data.get("team") or "")
    if len(names) < 1:
        return "أدخل اسم واحد على الأقل لفريق البحث"
    # TEAM_MAX (5) هو المدى الرسمي؛ TEAM_OPERATIONAL_MAX (6) تسامح تشغيلي
    # في المحرك بس. الطلب بيتقبل بالرسمي.
    if len(names) > research_spec.TEAM_MAX:
        return f"الحد الأقصى {research_spec.TEAM_MAX} طلاب في الفريق؛ لم يتم حذف أي اسم"
    seen = {}
    for n in names:
        if len(n) > MAX_NAME_LEN:
            return f"اسم طويل جدًا — الحد {MAX_NAME_LEN} حرف للاسم الواحد"
        if not re.search(r"[^\W\d_]", n, re.UNICODE):
            return f"اسم غير صالح: «{n}» — لازم يحتوي على حروف"
        key = re.sub(r"\s+", " ", n).casefold()
        seen[key] = seen.get(key, 0) + 1
    for n in names:
        if seen[re.sub(r"\s+", " ", n).casefold()] > 1:
            return f"في اسم متكرر في الفريق: «{n}»"
    if len(sub_questions or "") > MAX_SUBQ_LEN:
        return f"الأسئلة الفرعية طويلة جدًا — الحد {MAX_SUBQ_LEN} حرف"
    return None


def _is_private_ip(hostname):
    try:
        ip = ipaddress.ip_address(hostname)
        return (ip.is_private or ip.is_loopback or ip.is_link_local
                or ip in ipaddress.ip_network("100.64.0.0/10"))
    except ValueError:
        return False


def _hostname(host_header):
    value = (host_header or "").strip().lower()
    if value.startswith("[") and "]" in value:
        return value[1:value.index("]")]
    return value.rsplit(":", 1)[0] if value.count(":") == 1 else value


def _tunnel_host(host_header):
    host = _hostname(host_header)
    return host.endswith((".pinggy.net", ".pinggy-free.link", ".pinggy.link", ".ngrok-free.dev"))


def _extra_allowed(hostname):
    _h = _hostname(hostname)
    if _h.endswith(('.pinggy.net', '.pinggy-free.link', '.pinggy.link', '.ngrok-free.dev')):
        return True
    for pat in EXTRA_HOSTS:
        if not pat or pat in ("*", "*."):
            continue  # wildcard-all خطر أمني
        if pat.startswith("*.") and len(pat) > 2 and (_h.endswith(pat[1:]) and _h != pat[2:]):
            return True
        if _h == pat:
            return True
    return False


def _host_allowed(host_header):
    host_header = (host_header or "").lower()
    if not host_header:
        return False
    if ":" in host_header:
        hostname, port_s = host_header.rsplit(":", 1)
        port = int(port_s) if port_s.isdigit() else None
    else:
        hostname, port = host_header, None
    if hostname in ("127.0.0.1", "localhost"):
        return port == PORT
    if _extra_allowed(hostname):
        return True
    if ALLOW_LAN and _is_private_ip(hostname):
        return port == PORT
    return False


# ---------------------------------------------------------------- أمان
# كل الأخطاء بترجع رسالة عامة، والتفاصيل بتتكتب في اللوج بس.
# السبب: استثناء من مكتبة HTTP ممكن يكون فيه URL فيه ?key=... — ولو رجّعنا
# نصه زي ما هو، المفتاح يوصل للمتصفح.


def server_error(msg="Internal server error", status=500):
    app.logger.exception(msg)
    return jsonify({"error": msg}), status


def json_body():
    """بيرجّع dict أو None. request.get_json() بترجّع None لو الجسم null."""
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else None


# إعدادات مسموح تظهر للواجهة — أي مفتاح برّا المجموعة دي مابيتقراش ولا بيتكتب
ALLOWED_SETTING_KEYS = {
    "default_team", "default_subject", "default_mode", "default_language",
    "spec_words_min", "spec_words_max", "spec_citation_style", "check_sources",
}


@app.before_request
def guard():
    if not _host_allowed(request.host):
        return jsonify({"error": "Host not allowed"}), 403
    origin = request.headers.get("Origin")
    if origin:
        # لازم الـOrigin يطابق الهوست نفسه بالحرف.
        # قبل كده كان بيقبل أي نطاق بينتهي بـpinggy — وأي حد يقدر يعمل
        # subdomain على pinggy، فصفحته تقدر تبعت طلبات للسيرفر بتاعك (CSRF).
        try:
            netloc = (urlparse(origin).netloc or "").strip().lower()
        except Exception:
            netloc = ""
        if netloc != (request.host or "").strip().lower():
            return jsonify({"error": "Origin not allowed"}), 403
    _host_low = _hostname(request.host)
    _is_local = _host_low in ("127.0.0.1", "localhost")
    # Any non-local host accepted by the allowlist is externally reachable.
    # Do not let a newly supported tunnel domain skip the authentication gate.
    exposed = not _is_local and _host_allowed(request.host)
    if exposed and not BASIC_AUTH and not ALLOW_TUNNEL_NO_AUTH:
        return jsonify({"error": "Set QUREO_BASIC_AUTH before exposing the app through a tunnel"}), 403
    # مطابقة تامة: startswith كانت بتخلي أي مسار بيبدأ بالبادئة دي يعدي
    # من غير مصادقة.
    if request.path in ('/api/research/topics', '/health'):
        return
    if BASIC_AUTH:
        auth = request.authorization
        given = f"{auth.username}:{auth.password}".encode() if auth else b""
        if not hmac.compare_digest(given, BASIC_AUTH.encode()):
            return Response("Authentication required", 401,
                            {"WWW-Authenticate": 'Basic realm="BahthLab"'})


@app.route("/", methods=["GET"])
def index():
    return render_template("index.html", topics=load_topics(), app_user=(getattr(request.authorization, "username", "") or ""))

@app.route("/health", methods=["GET"])
def health():
    # من برّه: حالة بس. اسم الموديل والهوست والبورت مش معلومة عامة.
    # محليًا: التفاصيل كاملة، لأنها مفيدة في التشخيص ومش بتخرج.
    host = (request.host or "").strip().lower().split(":")[0]
    if host in ("127.0.0.1", "localhost"):
        return jsonify({"status": "ok", "service": "BahthLab by:waled",
                        "host": HOST, "port": PORT, "model": GEMINI_MODEL})
    return jsonify({"status": "ok"})

@app.route("/api/tasks", methods=["POST"])
def create_code_task():
    if not request.is_json: return jsonify({"error": "JSON required"}), 415
    data = json_body()
    if data is None:
        return jsonify({"error": "Invalid JSON body"}), 400
    instructions = data.get("instructions")
    current_code = data.get("current_code", "")
    if not isinstance(instructions, str) or not instructions.strip():
        return jsonify({"error": "Instructions are required"}), 400
    if not isinstance(current_code, str):
        return jsonify({"error": "current_code must be text"}), 400
    if len(instructions) > 8000 or len(current_code) > 200_000:
        return jsonify({"error": "Input too long"}), 413
    try:
        task_id = tm.start_ai_task({
            "instructions": instructions,
            "current_code": current_code,
            "language_hint": str(data.get("language_hint", "auto"))[:20],
            "created_by": str(data.get("by") or "").strip()[:40],
        })
        return jsonify({"success": True, "task_id": task_id, "message": "AI task started"}), 201
    except Exception:
        return server_error()

@app.route("/api/research", methods=["POST"])
def create_research_task():
    if not request.is_json: return jsonify({"error": "JSON required"}), 415
    data = json_body()
    if data is None:
        return jsonify({"error": "Invalid JSON body"}), 400
    problem = validate_research_payload(data)
    if problem:
        return jsonify({"error": problem}), 400
    try:
        variants = int(data.get("variants") or 1)
    except (TypeError, ValueError):
        variants = 1
    variants = max(1, min(5, variants))
    task_data_base = {
        "task_type": "research",
        "title": (data.get("title") or "").strip(),
        "sub_questions": data.get("sub_questions", ""),
        "subject": data.get("subject", "اللغة العربية"),
        "output_language": data.get("output_language", "العربية"),
        "team": ", ".join(split_team(data.get("team") or "")),
        "mode": data.get("mode", "express"),
        "theme_color": data.get("theme_color", "أخضر زيتي / ذهبي"),
        # أرقام الطالب الحقيقية للتطبيق العملي — لو موجودة، التحليل بيتكتب حوالينها
        "practical_data": str(data.get("practical_data") or "").strip()[:2000],
        "owner": _current_user(),
        # اسم اللي بيعمل البحث — بيتعرض في السجل بدل اسم اللي فاتح الصفحة
        "created_by": str(data.get("by") or "").strip()[:40],
    }
    try:
        task_items = []
        for i in range(variants):
            td = dict(task_data_base)
            td["variation_index"] = i
            task_items.append(td)
        task_ids = tm.start_research_tasks(task_items)
        resp = {
            "success": True,
            "task_id": task_ids[0],
            "variants": variants,
            "message": ("Research task started" if variants == 1
                        else f"Started {variants} variants"),
        }
        if variants > 1:
            resp["task_ids"] = task_ids
        return jsonify(resp), 201
    except RuntimeError as e:
        return jsonify({"success": False, "error": str(e)}), 409
    except Exception:
        return server_error()

@app.route("/api/tasks", methods=["GET"])
def list_tasks():
    # بنقرا الأعمدة الخفيفة بس. قبل كده كان بيجيب checkpoint_data كامل
    # (ونص البحث كله جواه) لـ50 صف عشان يطلّع سطر عنوان واحد.
    with get_db() as db:
        rows = db.execute(
            "SELECT id, status, progress, created_at, updated_at, finished_at, error, kind, title, created_by "
            "FROM tasks ORDER BY created_at DESC LIMIT 50"
        ).fetchall()
    tasks = []
    for r in rows:
        t = dict(r)
        t["kind"] = t.get("kind") or "unknown"
        t["title"] = t.get("title") or ""
        # مهمة ميتة لسه متسجلة running بتاخد مكان من حد المهام المتزامنة،
        # فبتمنع استئناف أي مهمة تانية. بننضّفها هنا ووقت فتح السجل.
        if t.get("status") in ("running", "stopping"):
            t = tm.reconcile_task(t) or t
        tasks.append(t)
    return jsonify({"tasks": tasks})

@app.route("/api/tasks/<task_id>", methods=["GET"])
def task_detail(task_id):
    # لو المهمة ماتت مع إغلاق التطبيق، بنحوّلها interrupted هنا عشان
    # الشاشة تعرض زرار الاستئناف بدل ما تفضل واقفة على نفس النسبة.
    task = tm.reconcile_task(tm.get_task(task_id))
    if not task: return jsonify({"error": "Task not found"}), 404
    return jsonify({"task": task, "logs": tm.get_task_logs(task_id, limit=LOG_TAIL)})

@app.route("/api/tasks/<task_id>", methods=["DELETE"])
def task_delete(task_id):
    task = tm.get_task(task_id)
    if not task: return jsonify({"error": "Task not found"}), 404
    if task["status"] in ("running", "stopping", "created"):
        return jsonify({"error": "Cannot delete active task"}), 409
    with get_db() as db:
        db.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
    return jsonify({"success": True})

@app.route("/api/tasks/<task_id>/stop", methods=["POST"])
def task_stop(task_id):
    task = tm.get_task(task_id)
    if not task: return jsonify({"error": "Task not found"}), 404
    stopped = tm.stop_task(task_id)
    if not stopped: return jsonify({"success": False, "message": "Task is not running"}), 409
    return jsonify({"success": True, "message": "Stop accepted"})

@app.route("/api/tasks/<task_id>/resume", methods=["POST"])
def task_resume(task_id):
    if not tm.get_task(task_id):
        return jsonify({"error": "Task not found"}), 404
    try:
        started = tm.resume_task(task_id)
    except RuntimeError as e:
        return jsonify({"success": False, "message": str(e)}), 409
    except Exception:
        return server_error()
    if not started:
        return jsonify({"success": False, "message": "Task cannot be resumed"}), 409
    return jsonify({"success": True, "message": "Resume accepted"})

@app.route("/api/stats", methods=["GET"])
def api_stats():
    try:
        from stats import compute_stats
        return jsonify(compute_stats())
    except Exception as e:
        return server_error()

@app.route("/api/settings", methods=["GET"])
def api_get_settings():
    return jsonify({k: v for k, v in get_all_settings().items()
                    if k in ALLOWED_SETTING_KEYS})

@app.route("/api/settings", methods=["POST"])
def api_set_settings():
    if not request.is_json: return jsonify({"error": "JSON required"}), 415
    data = json_body()
    if data is None:
        return jsonify({"error": "Invalid body"}), 400
    int_ranges = {"spec_words_min": (0, 20000), "spec_words_max": (0, 20000)}
    for k, v in data.items():
        if k not in ALLOWED_SETTING_KEYS:
            continue
        if k in int_ranges:
            try:
                n = int(v)
            except (TypeError, ValueError):
                return jsonify({"error": f"{k} must be an integer"}), 400
            lo, hi = int_ranges[k]
            if not lo <= n <= hi:
                return jsonify({"error": f"{k} out of range"}), 400
            v = n
        elif len(str(v)) > 200:
            return jsonify({"error": f"{k} too long"}), 400
        if k == "check_sources":
            # الواجهة ممكن تبعت false فبتتخزن "False" — والمحرك كان بيقراها
            # كـ!= "0" فيفضل الفحص شغال. بنوحّدها لـ"0"/"1".
            v = "0" if str(v).strip().lower() in ("0", "false", "off", "no") else "1"
        set_setting(k, str(v))
    return jsonify({"success": True,
                    "settings": {k: v for k, v in get_all_settings().items()
                                 if k in ALLOWED_SETTING_KEYS}})


@app.route("/api/tasks/<task_id>/docx", methods=["GET"])
def task_docx(task_id):
    task = tm.get_task(task_id)
    if not task:
        return jsonify({"error": "Task not found"}), 404
    if task["status"] != "completed" or not task.get("checkpoint_data"):
        return jsonify({"error": "Task not completed"}), 400
    try:
        cd = json.loads(task["checkpoint_data"])
        result = cd.get("result") or {}
        if "individual_research" not in result:
            return jsonify({"error": "Not a research task"}), 400
    except Exception:
        return jsonify({"error": "Invalid task data"}), 400

    template = (request.args.get("template") or "ministry").strip().lower()
    # بوابة التسليم: الـWord برضه ورقة بتوصل للطالب، فبيتفحص بنفس الـPDF.
    try:
        _paper = _pdf_bytes_for(result, template,
                                _pdf_cache_file(task_id, template))
    except Exception:
        return server_error("PDF build failed")
    _blocked = _gate_or_503(_paper, result, task_id)
    if _blocked is not None:
        return _blocked
    from docx_builder import build_docx_bytes
    data = build_docx_bytes(result)
    from flask import Response
    return Response(
        data,
        mimetype="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={"Content-Disposition": f'attachment; filename="research_{task_id}.docx"'}
    )


@app.route("/api/research/topics", methods=["GET"])
def research_topics():
    subject = request.args.get("subject", "اللغة العربية")
    return jsonify({"topics": load_topics().get(subject, [])})


def _pdf_cache_file(task_id, template):
    """مسار نسخة PDF محفوظة — التوليد بيبني المستند مرتين (مرة لأرقام
    الصفحات ومرة للطباعة)، وده بياخد وقت على الموبايل. بنحفظ الناتج
    أول مرة (وفي الخلفية أول ما البحث يخلص) ونقدّمه على طول بعدها."""
    return tm.pdf_cache_path(task_id, template)


GATE_BLOCKED_MESSAGE = "الملف لسه بيتجهز، جرّب تاني بعد شوية."


def _gate_pdf_or_block(pdf_bytes, result, task_id):
    """بوابة التسليم: الورقة متخرجش للطالب غير وهي عدّاة.

    أي عطل في البوابة نفسها = منع، مش تعدية. الفشل بيروح للأدمن بس.
    """
    try:
        import delivery_gate as _gate

        def _notify(msg):
            try:
                import order_bot
                order_bot._notify_owner(msg)
            except Exception:
                pass

        return _gate.gate_or_block(pdf_bytes, result, task_id, notify=_notify)
    except Exception:
        return False, [{"check": "gate_crash", "page": 0, "detail": "بوابة التسليم وقعت"}]


def _pdf_bytes_for(result, template="ministry", cache=None):
    """الـPDF اللي البوابة بتقراه — من الكاش لو موجود، وإلا بنبنيه."""
    if cache:
        try:
            if os.path.exists(cache) and os.path.getsize(cache) > 800:
                with open(cache, "rb") as f:
                    return f.read()
        except Exception:
            pass
    if template == "ministry":
        try:
            from ministry_pdf import build_ministry_pdf_bytes
            return build_ministry_pdf_bytes(result)
        except Exception:
            pass
    from pdf_builder import build_pdf_bytes
    return build_pdf_bytes(result)


def _gate_or_503(pdf_bytes, result, paper_id):
    """رد 503 لو الورقة اتوقفت، وNone لو عدّت. كل مسار بيسلّم ورقة بيعدي من هنا."""
    _ok, _fails = _gate_pdf_or_block(pdf_bytes, result, paper_id)
    if not _ok:
        return jsonify({"error": GATE_BLOCKED_MESSAGE}), 503
    return None


@app.route("/api/tasks/<task_id>/pdf", methods=["GET"])
def task_pdf(task_id):
    task = tm.get_task(task_id)
    if not task:
        return jsonify({"error": "Task not found"}), 404
    if task["status"] != "completed" or not task.get("checkpoint_data"):
        return jsonify({"error": "Task not completed"}), 400
    try:
        cd = json.loads(task["checkpoint_data"])
        result = cd.get("result") or {}
        if "individual_research" not in result:
            return jsonify({"error": "Not a research task"}), 400
    except Exception:
        return jsonify({"error": "Invalid task data"}), 400
    template = (request.args.get("template") or "ministry").strip().lower()
    cache = _pdf_cache_file(task_id, template)
    if cache:
        try:
            if os.path.exists(cache) and os.path.getsize(cache) > 800:
                with open(cache, "rb") as f:
                    data = f.read()
                _ok, _fails = _gate_pdf_or_block(data, result, task_id)
                if not _ok:
                    return jsonify({"error": GATE_BLOCKED_MESSAGE}), 503
                from flask import Response
                return Response(
                    data, mimetype="application/pdf",
                    headers={"Content-Disposition": 'attachment; filename="research_'
                             + task_id + '.pdf"'})
        except Exception:
            pass
    try:
        if template == "ministry":
            try:
                from ministry_pdf import build_ministry_pdf_bytes
                data = build_ministry_pdf_bytes(result)
            except Exception:
                from pdf_builder import build_pdf_bytes
                data = build_pdf_bytes(result)
        else:
            from pdf_builder import build_pdf_bytes
            data = build_pdf_bytes(result)
    except Exception as e:
        return server_error("PDF build failed")
    if cache:
        try:
            with open(cache, "wb") as f:
                f.write(data)
        except Exception:
            pass
    _ok, _fails = _gate_pdf_or_block(data, result, task_id)
    if not _ok:
        return jsonify({"error": GATE_BLOCKED_MESSAGE}), 503
    from flask import Response
    return Response(
        data,
        mimetype="application/pdf",
        headers={"Content-Disposition": 'attachment; filename="research_' + task_id + '.pdf"'}
    )



@app.route("/api/tasks/<task_id>/json", methods=["GET"])
def task_json(task_id):
    task = tm.get_task(task_id)
    if not task:
        return jsonify({"error": "Task not found"}), 404
    if task["status"] != "completed" or not task.get("checkpoint_data"):
        return jsonify({"error": "Task not completed"}), 400
    try:
        cd = json.loads(task["checkpoint_data"])
        result = cd.get("result") or {}
    except Exception:
        return jsonify({"error": "Invalid task data"}), 400
    payload = json.dumps({
        "task_id": task_id,
        "saved_at": datetime.now(timezone.utc).isoformat(),
        "original_data": cd.get("original_data") or {},
        "result": result,
    }, ensure_ascii=False, indent=2)
    return Response(
        payload,
        mimetype="application/json",
        headers={"Content-Disposition": f'attachment; filename="research_{task_id}.json"'}
    )




def _library_dir():
    """مجلد المكتبة الجاهزة (data/ready_projects)."""
    from pathlib import Path as _P
    return _P(__file__).resolve().parent / "data" / "ready_projects"


def _safe_id(value, limit=80):
    """معرّف آمن لاسم ملف: حروف وأرقام و- و_ بس.

    معرّفات المكتبة الحقيقية 12 حرف hex (scripts/build_library.py)، فمفيش
    حاجة مشروعة بتتأثر بالتنضيف ده.
    """
    return "".join(c for c in str(value or "") if c.isalnum() or c in "-_")[:limit]


def _library_file(project_id, variant):
    """مسار نسخة جاهزة، بشرط إنه يفضل جوه مجلد المكتبة.

    project_id جاي من الرابط، فمن غير التنضيف ده أي حد يقدر يخرج بره المجلد
    بمسار زي ..\\..\\ أو بأي فاصل تاني.
    """
    pid = _safe_id(project_id)
    if not pid:
        return None
    base = _library_dir()
    f = base / ("%s_v%d.json" % (pid, int(variant)))
    try:
        root = os.path.realpath(base)
        real = os.path.realpath(f)
        if os.path.commonpath([root, real]) != root:
            return None
    except (ValueError, OSError):
        return None
    return f


@app.route("/api/library", methods=["GET"])
def library_list():
    """قائمة المكتبة الجاهزة: موضوعات مع عدد النسخ."""
    import json as _j
    idx = _library_dir() / "index.json"
    if not idx.exists():
        return jsonify({"projects": []})
    try:
        return jsonify(_j.loads(idx.read_text(encoding="utf-8")))
    except Exception as e:
        return server_error()


@app.route("/api/library/project/<project_id>/variant/<int:variant>", methods=["GET"])
def library_variant(project_id, variant):
    """يرجّع نتيجة نسخة جاهزة كاملة."""
    import json as _j
    f = _library_file(project_id, variant)
    if f is None or not f.exists():
        return jsonify({"error": "Variant not found"}), 404
    try:
        _r = _j.loads(f.read_text(encoding="utf-8"))
        from variant_score import score_result as _score
        return jsonify({"result": _r, "score": _score(_r)})
    except Exception as e:
        return server_error()


@app.route("/api/library/project/<project_id>/variant/<int:variant>/pdf", methods=["GET"])
def library_variant_pdf(project_id, variant):
    """PDF للمكتبة الجاهزة (يدعم ?template=ministry)."""
    import json as _j
    from flask import Response as _R
    f = _library_file(project_id, variant)
    if f is None or not f.exists():
        return jsonify({"error": "Variant not found"}), 404
    try:
        result = _j.loads(f.read_text(encoding="utf-8"))
        template = (request.args.get("template") or "ministry").strip().lower()
        data = _pdf_bytes_for(result, template)
        _blocked = _gate_or_503(data, result, "library:%s:v%d" % (
            _safe_id(project_id) or "project", variant))
        if _blocked is not None:
            return _blocked
        return _R(data, mimetype="application/pdf",
                  headers={"Content-Disposition":
                           f'attachment; filename="library_{_safe_id(project_id) or "project"}_v{variant}.pdf"'})
    except Exception as e:
        return server_error("PDF build failed")


@app.route("/sw.js")
def service_worker():
    """يخدم الـ Service Worker من الجذر (مطلوب لـ scope)."""
    from flask import send_from_directory
    return send_from_directory("static", "sw.js",
                               mimetype="application/javascript")


@app.route("/api/library/project/<project_id>/variant/<int:variant>/docx", methods=["GET"])
def library_variant_docx(project_id, variant):
    import json as _j
    from flask import Response as _R
    f = _library_file(project_id, variant)
    if f is None or not f.exists():
        return jsonify({"error": "Variant not found"}), 404
    try:
        result = _j.loads(f.read_text(encoding="utf-8"))
        template = (request.args.get("template") or "ministry").strip().lower()
        _paper = _pdf_bytes_for(result, template)
        _blocked = _gate_or_503(_paper, result, "library:%s:v%d" % (
            _safe_id(project_id) or "project", variant))
        if _blocked is not None:
            return _blocked
        from docx_builder import build_docx_bytes
        data = build_docx_bytes(result)
        return _R(data,
                  mimetype="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                  headers={"Content-Disposition":
                           f'attachment; filename="library_{_safe_id(project_id) or "project"}_v{variant}.docx"'})
    except Exception as e:
        return server_error("DOCX build failed")


@app.route("/api/tasks/<task_id>/score", methods=["GET"])
def task_score(task_id):
    task = tm.get_task(task_id)
    if not task:
        return jsonify({"error": "Task not found"}), 404
    try:
        cd = json.loads(task.get("checkpoint_data") or "{}")
        result = cd.get("result") or {}
    except Exception:
        return jsonify({"error": "Invalid task data"}), 400
    from variant_score import score_result
    return jsonify(score_result(result))


@app.route("/api/variants/score", methods=["GET"])
def variants_score():
    ids = [s.strip() for s in (request.args.get("ids") or "").split(",") if s.strip()]
    from variant_score import score_result
    out = []
    for tid in ids:
        task = tm.get_task(tid)
        if not task:
            out.append({"task_id": tid, "error": "not found"})
            continue
        try:
            cd = json.loads(task.get("checkpoint_data") or "{}")
            result = cd.get("result") or {}
        except Exception:
            out.append({"task_id": tid, "error": "invalid"})
            continue
        sc = score_result(result)
        sc["task_id"] = tid
        sc["status"] = task.get("status")
        sc["title"] = result.get("title") or ""
        sc["word_count"] = result.get("word_count_estimate")
        out.append(sc)
    valid = [o for o in out if isinstance(o.get("score"), int)]
    best_id = max(valid, key=lambda o: o["score"])["task_id"] if valid else None
    for o in out:
        o["best"] = (o.get("task_id") == best_id)
    return jsonify({"variants": out, "best": best_id})


@app.after_request
def add_no_cache(resp):
    if resp.mimetype == "text/html" or request.path.startswith("/static/"):
        resp.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
        resp.headers["Pragma"] = "no-cache"
        resp.headers["Expires"] = "0"
    return resp

@app.errorhandler(404)
def e404(error): return jsonify({"error": "Not found"}), 404
@app.errorhandler(405)
def e405(error): return jsonify({"error": "Method not allowed"}), 405
@app.errorhandler(413)
def e413(error): return jsonify({"error": "Request too large"}), 413
@app.errorhandler(500)
def e500(error):
    app.logger.exception("Internal error")
    return jsonify({"error": "Internal server error"}), 500

_db_ready = False
_db_lock = threading.Lock()


@app.before_request
def _ensure_db_once():
    """تهيئة القاعدة والمهام المتوقفة مهما كانت طريقة التشغيل.

    قبل كده كانت جوه `if __name__ == "__main__"` — يعني لو شغّلت التطبيق
    بـ waitress أو gunicorn أو flask run، الجداول عمرها ما بتتعمل والمهام
    اللي اتقطعت عمرها ما بترجع. دلوقتي بتتنفّذ مرة واحدة عند أول طلب.
    """
    global _db_ready
    if _db_ready:
        return
    with _db_lock:
        if _db_ready:
            return
        init_db()
        try:
            tm.recover_interrupted_tasks()
            tm.schedule_pending_resumes()
        except Exception:
            app.logger.exception("تعذّر استرجاع المهام المتوقفة")
        _db_ready = True


if __name__ == "__main__":
    init_db()
    tm.recover_interrupted_tasks()
    tm.schedule_pending_resumes()
    print("=" * 40)
    print("BAHTHLAB by:waled")
    print(f"LOCAL SERVER: http://{HOST}:{PORT}")
    print(f"MODEL: {GEMINI_MODEL}")
    print("MODE: LOCAL ONLY")
    print("=" * 40)
    try:
        import tg_bot
        tg_bot.start()
    except Exception:
        pass
    app.run(host=HOST, port=PORT, debug=False, threaded=True)
