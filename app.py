import hmac
import json
import os
import ipaddress
from urllib.parse import urlparse
from flask import Flask, jsonify, request, render_template, Response
from config import HOST, PORT, GEMINI_MODEL, MAX_CONTENT_LENGTH
from database import init_db, get_db, get_all_settings, set_setting
import task_manager as tm

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = MAX_CONTENT_LENGTH
app.config["TEMPLATES_AUTO_RELOAD"] = True

ALLOW_LAN = os.getenv("QUREO_ALLOW_LAN", "0") == "1"
EXTRA_HOSTS = {h.strip().lower() for h in os.getenv("QUREO_EXTRA_HOSTS", "").split(",") if h.strip()}
BASIC_AUTH = os.getenv("QUREO_BASIC_AUTH", "").strip()
# fail closed: a tunnelled host must have auth unless explicitly waived
ALLOW_TUNNEL_NO_AUTH = os.getenv("QUREO_ALLOW_TUNNEL_NO_AUTH", "0") == "1"


def _is_private_ip(hostname):
    try:
        ip = ipaddress.ip_address(hostname)
        return (ip.is_private or ip.is_loopback or ip.is_link_local
                or ip in ipaddress.ip_network("100.64.0.0/10"))
    except ValueError:
        return False


def _tunnel_host(host_header):
    _h = (host_header or "").strip().lower().split(':')[0]
    return _h.endswith(('.pinggy.net', '.pinggy-free.link', '.pinggy.link'))


def _extra_allowed(hostname):
    _h = (hostname or '').strip().lower().split(':')[0]
    if _h.endswith(('.pinggy.net', '.pinggy-free.link', '.pinggy.link')):
        return True
    for pat in EXTRA_HOSTS:
        if pat.startswith("*.") and hostname.endswith(pat[1:]):
            return True
        if hostname == pat:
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


@app.before_request
def guard():
    if not _host_allowed(request.host):
        return jsonify({"error": "Host not allowed"}), 403
    origin = request.headers.get("Origin")
    if origin:
        try:
            netloc = urlparse(origin).netloc
        except Exception:
            netloc = ""
        if not _host_allowed(netloc):
            return jsonify({"error": "Origin not allowed"}), 403
    exposed = _tunnel_host(request.host) or bool(EXTRA_HOSTS)
    if exposed and not BASIC_AUTH and not ALLOW_TUNNEL_NO_AUTH:
        return jsonify({"error": "Set QUREO_BASIC_AUTH before exposing the app through a tunnel"}), 403
    if request.path.startswith('/api/research/topics') or request.path == '/health':
        return
    if BASIC_AUTH:
        auth = request.authorization
        given = f"{auth.username}:{auth.password}".encode() if auth else b""
        if not hmac.compare_digest(given, BASIC_AUTH.encode()):
            return Response("Authentication required", 401,
                            {"WWW-Authenticate": 'Basic realm="BahthLab"'})


@app.route("/", methods=["GET"])
def index():
    import json as _json
    from pathlib import Path as _P
    tp = _P(__file__).resolve().parent / "topics.json"
    topics = {}
    if tp.exists():
        try:
            topics = _json.loads(tp.read_text(encoding="utf-8"))
        except Exception:
            topics = {}
    return render_template("index.html", topics=topics)

@app.route("/health", methods=["GET"])
def health():
    return jsonify({"status": "ok", "service": "BahthLab by:waled", "host": HOST, "port": PORT, "model": GEMINI_MODEL})

@app.route("/api/tasks", methods=["POST"])
def create_code_task():
    if not request.is_json: return jsonify({"error": "JSON required"}), 415
    data = request.get_json()
    if not data.get("instructions"): return jsonify({"error": "Instructions are required"}), 400
    try:
        task_id = tm.start_ai_task({
            "instructions": data.get("instructions", ""),
            "current_code": data.get("current_code", ""),
            "language_hint": data.get("language_hint", "auto"),
        })
        return jsonify({"success": True, "task_id": task_id, "message": "AI task started"}), 201
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/api/research", methods=["POST"])
def create_research_task():
    if not request.is_json: return jsonify({"error": "JSON required"}), 415
    data = request.get_json()
    if not data.get("title"): return jsonify({"error": "عنوان البحث مطلوب"}), 400
    task_data = {
        "task_type": "research",
        "title": data.get("title", ""),
        "sub_questions": data.get("sub_questions", ""),
        "subject": data.get("subject", "اللغة العربية"),
        "output_language": data.get("output_language", "العربية"),
        "team": data.get("team", ""),
        "mode": data.get("mode", "express"),
        "theme_color": data.get("theme_color", "أخضر زيتي / ذهبي"),
    }
    try:
        task_id = tm.start_research_task(task_data)
        return jsonify({"success": True, "task_id": task_id, "message": "Research task started"}), 201
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/api/tasks", methods=["GET"])
def list_tasks():
    with get_db() as db:
        rows = db.execute(
            "SELECT id, status, progress, created_at, updated_at, finished_at, error, checkpoint_data "
            "FROM tasks ORDER BY created_at DESC LIMIT 50"
        ).fetchall()
    tasks = []
    for r in rows:
        t = dict(r); kind = "unknown"; title = ""
        try:
            cd = json.loads(t["checkpoint_data"]) if t["checkpoint_data"] else {}
            orig = cd.get("original_data") or cd
            if orig.get("task_type") == "research" or "title" in orig:
                kind = "research"; title = orig.get("title", "")
            elif "instructions" in orig:
                kind = "code"; title = (orig.get("instructions", "")[:60] + "...") if orig.get("instructions") else ""
        except Exception: pass
        tasks.append({
            "id": t["id"], "status": t["status"], "progress": t["progress"],
            "created_at": t["created_at"], "updated_at": t["updated_at"],
            "finished_at": t["finished_at"], "error": t["error"],
            "kind": kind, "title": title,
        })
    return jsonify({"tasks": tasks})

@app.route("/api/tasks/<task_id>", methods=["GET"])
def task_detail(task_id):
    task = tm.get_task(task_id)
    if not task: return jsonify({"error": "Task not found"}), 404
    return jsonify({"task": task, "logs": tm.get_task_logs(task_id)})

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

@app.route("/api/stats", methods=["GET"])
def api_stats():
    try:
        from stats import compute_stats
        return jsonify(compute_stats())
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/api/settings", methods=["GET"])
def api_get_settings():
    return jsonify(get_all_settings())

@app.route("/api/settings", methods=["POST"])
def api_set_settings():
    if not request.is_json: return jsonify({"error": "JSON required"}), 415
    data = request.get_json()
    if not isinstance(data, dict): return jsonify({"error": "Invalid body"}), 400
    allowed_keys = {"default_team", "default_subject", "default_mode", "default_language"}
    for k, v in data.items():
        if k in allowed_keys: set_setting(k, str(v))
    return jsonify({"success": True, "settings": get_all_settings()})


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
    from pathlib import Path as _P
    tp = _P(__file__).resolve().parent / "topics.json"
    if not tp.exists():
        return jsonify({"topics": []})
    try:
        data = json.loads(tp.read_text(encoding="utf-8"))
        return jsonify({"topics": data.get(subject, [])})
    except Exception as e:
        return jsonify({"topics": [], "error": str(e)}), 500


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
    try:
        from pdf_builder import build_pdf_bytes
        data = build_pdf_bytes(result)
    except Exception as e:
        return jsonify({"error": "PDF build failed: " + str(e)}), 500
    from flask import Response
    return Response(
        data,
        mimetype="application/pdf",
        headers={"Content-Disposition": 'attachment; filename="research_' + task_id + '.pdf"'}
    )



@app.after_request
def add_no_cache(resp):
    if resp.mimetype == "text/html":
        resp.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
        resp.headers["Pragma"] = "no-cache"
        resp.headers["Expires"] = "0"
    return resp

@app.errorhandler(404)
def e404(error): return jsonify({"error": "Not found"}), 404
@app.errorhandler(413)
def e413(error): return jsonify({"error": "Request too large"}), 413
@app.errorhandler(500)
def e500(error):
    app.logger.exception("Internal error")
    return jsonify({"error": "Internal server error"}), 500

if __name__ == "__main__":
    init_db()
    tm.recover_interrupted_tasks()
    print("=" * 40)
    print("QUREO SOLVER V6")
    print(f"LOCAL SERVER: http://{HOST}:{PORT}")
    print(f"MODEL: {GEMINI_MODEL}")
    print("MODE: LOCAL ONLY")
    print("=" * 40)
    app.run(host=HOST, port=PORT, debug=False, threaded=True)
