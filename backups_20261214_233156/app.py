import json

from flask import Flask, jsonify, request, render_template, send_file

from config import HOST, PORT, GEMINI_MODEL
from database import init_db, get_db, get_all_settings, set_setting
import task_manager as tm

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 16 * 1024

ALLOWED_HOSTS = {f"127.0.0.1:{PORT}", f"localhost:{PORT}"}


@app.before_request
def guard():
    if request.host not in ALLOWED_HOSTS:
        return jsonify({"error": "Host not allowed"}), 403
    origin = request.headers.get("Origin")
    if origin:
        allowed = {f"http://127.0.0.1:{PORT}", f"http://localhost:{PORT}"}
        if origin not in allowed:
            return jsonify({"error": "Origin not allowed"}), 403


@app.route("/", methods=["GET"])
def index():
    return render_template("index.html")


@app.route("/health", methods=["GET"])
def health():
    return jsonify({
        "status": "ok",
        "service": "QUREO Solver V6",
        "host": HOST,
        "port": PORT,
        "model": GEMINI_MODEL,
    })


# ---------- Research ----------
@app.route("/api/research", methods=["POST"])
def create_research_task():
    if not request.is_json:
        return jsonify({"error": "JSON required"}), 415
    data = request.get_json()
    if not data.get("title"):
        return jsonify({"error": "عنوان البحث مطلوب"}), 400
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


@app.route("/api/research/topics", methods=["GET"])
def research_topics():
    from topics_data import TOPICS
    subject = request.args.get("subject", "اللغة العربية")
    return jsonify({"subject": subject, "topics": TOPICS.get(subject, TOPICS["اللغة العربية"])})


# ---------- Tasks ----------
@app.route("/api/tasks", methods=["GET"])
def list_tasks():
    with get_db() as db:
        rows = db.execute(
            "SELECT id, status, progress, created_at, updated_at, finished_at, error, checkpoint_data "
            "FROM tasks ORDER BY created_at DESC LIMIT 50"
        ).fetchall()
    tasks = []
    for r in rows:
        t = dict(r)
        kind = "unknown"
        title = ""
        try:
            cd = json.loads(t["checkpoint_data"]) if t["checkpoint_data"] else {}
            orig = cd.get("original_data") or cd
            if orig.get("task_type") == "research" or "title" in orig:
                kind = "research"
                title = orig.get("title", "")
            elif "instructions" in orig:
                kind = "code"
                title = (orig.get("instructions", "")[:60] + "...") if orig.get("instructions") else ""
        except Exception:
            pass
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
    if not task:
        return jsonify({"error": "Task not found"}), 404
    return jsonify({"task": task, "logs": tm.get_task_logs(task_id)})


@app.route("/api/tasks/<task_id>", methods=["DELETE"])
def task_delete(task_id):
    task = tm.get_task(task_id)
    if not task:
        return jsonify({"error": "Task not found"}), 404
    if task["status"] in ("running", "stopping", "created"):
        return jsonify({"error": "Cannot delete active task"}), 409
    with get_db() as db:
        db.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
    return jsonify({"success": True})


@app.route("/api/tasks/<task_id>/stop", methods=["POST"])
def task_stop(task_id):
    task = tm.get_task(task_id)
    if not task:
        return jsonify({"error": "Task not found"}), 404
    stopped = tm.stop_task(task_id)
    if not stopped:
        return jsonify({"success": False, "message": "Task is not running"}), 409
    return jsonify({"success": True, "message": "Stop accepted"})


# ---------- Export docx ----------
@app.route("/api/tasks/<task_id>/docx", methods=["GET"])
def task_docx(task_id):
    task = tm.get_task(task_id)
    if not task or task["status"] != "completed" or not task["checkpoint_data"]:
        return jsonify({"error": "Task not completed"}), 404
    try:
        result = json.loads(task["checkpoint_data"]).get("result") or {}
        if "individual_research" not in result:
            return jsonify({"error": "Not a research task"}), 400
        from docx_builder import build_docx
        blob = build_docx(result)
        from io import BytesIO
        return send_file(
            BytesIO(blob),
            mimetype="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            as_attachment=True,
            download_name=f"مشروع_بحث_{task_id}.docx",
        )
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ---------- Stats & settings ----------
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
    if not request.is_json:
        return jsonify({"error": "JSON required"}), 415
    data = request.get_json()
    if not isinstance(data, dict):
        return jsonify({"error": "Invalid body"}), 400
    allowed = {"default_team", "default_subject", "default_mode", "default_language"}
    for k, v in data.items():
        if k in allowed:
            set_setting(k, str(v))
    return jsonify({"success": True, "settings": get_all_settings()})


# ---------- Errors ----------
@app.errorhandler(404)
def e404(error):
    return jsonify({"error": "Not found"}), 404


@app.errorhandler(413)
def e413(error):
    return jsonify({"error": "Request too large"}), 413


@app.errorhandler(500)
def e500(error):
    app.logger.exception("Internal error")
    return jsonify({"error": "Internal server error"}), 500


if __name__ == "__main__":
    init_db()
    tm.recover_interrupted_tasks()
    print("=" * 44)
    print("QUREO SOLVER V6 — Baccalaureate Research Studio")
    print(f"LOCAL SERVER: http://{HOST}:{PORT}")
    print(f"MODEL: {GEMINI_MODEL}")
    print("=" * 44)
    app.run(host=HOST, port=PORT, debug=False, threaded=True)
