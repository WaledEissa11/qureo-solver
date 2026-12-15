from flask import Flask, jsonify, request, render_template
from config import HOST, PORT
from database import init_db
import task_manager as tm

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 16 * 1024

ALLOWED_HOSTS = {f"127.0.0.1:{PORT}", f"localhost:{PORT}"}

@app.before_request
def protect_local_service():
    if request.host not in ALLOWED_HOSTS:
        return jsonify({"error": "Host not allowed"}), 403
    origin = request.headers.get("Origin")
    if origin:
        allowed_origins = {f"http://127.0.0.1:{PORT}", f"http://localhost:{PORT}"}
        if origin not in allowed_origins:
            return jsonify({"error": "Origin not allowed"}), 403

@app.route("/", methods=["GET"])
def index():
    return render_template("index.html")

@app.route("/health", methods=["GET"])
def health():
    return jsonify({"status": "ok", "service": "QUREO Solver V6", "host": HOST, "port": PORT})

@app.route("/api/tasks", methods=["GET"])
def list_tasks():
    import json as _json
    from database import get_db
    with get_db() as db:
        rows = db.execute(
            "SELECT id, status, progress, created_at, updated_at, started_at, finished_at, error, checkpoint_data FROM tasks ORDER BY created_at DESC LIMIT 50"
        ).fetchall()
    tasks = []
    for r in rows:
        t = dict(r)
        kind = "unknown"; title = ""
        try:
            cd = _json.loads(t["checkpoint_data"]) if t["checkpoint_data"] else {}
            original = cd.get("original_data") or cd
            if original.get("task_type") == "research" or "title" in original:
                kind = "research"; title = original.get("title", "")
            elif "instructions" in original:
                kind = "code"; title = (original.get("instructions", "")[:60] + "...") if original.get("instructions") else ""
        except Exception:
            pass
        tasks.append({
            "id": t["id"], "status": t["status"], "progress": t["progress"],
            "created_at": t["created_at"], "updated_at": t["updated_at"],
            "finished_at": t["finished_at"], "error": t["error"],
            "kind": kind, "title": title
        })
    return jsonify({"tasks": tasks})


@app.route("/api/tasks", methods=["POST"])
def create_task():
    if not request.is_json:
        return jsonify({"error": "JSON required"}), 415
    
    data = request.get_json()
    instructions = data.get("instructions", "")
    if not instructions:
        return jsonify({"error": "Instructions are required"}), 400

    task_data = {
        "instructions": instructions,
        "current_code": data.get("current_code", ""),
        "language_hint": data.get("language_hint", "auto")
    }

    try:
        task_id = tm.start_ai_task(task_data)
        return jsonify({
            "success": True,
            "task_id": task_id,
            "message": "AI Task started"
        }), 201
    except Exception as e:
        return jsonify({"error": str(e)}), 500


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
        "team": data.get("team", "Walid"),
        "mode": data.get("mode", "express"),
        "theme_color": data.get("theme_color", "أخضر زيتي / ذهبي")
    }
    try:
        task_id = tm.start_research_task(task_data)
        return jsonify({"success": True, "task_id": task_id, "message": "Research task started"}), 201
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/api/tasks/<task_id>", methods=["GET"])
def task_status(task_id):
    task = tm.get_task(task_id)
    if not task:
        return jsonify({"error": "Task not found"}), 404
    return jsonify({"task": task, "logs": tm.get_task_logs(task_id)})

@app.route("/api/tasks/<task_id>/stop", methods=["POST"])
def stop_task(task_id):
    task = tm.get_task(task_id)
    if not task:
        return jsonify({"error": "Task not found"}), 404
    stopped = tm.stop_task(task_id)
    if not stopped:
        return jsonify({"success": False, "message": "Task is not currently running"}), 409
    return jsonify({"success": True, "message": "Stop request accepted"})

@app.errorhandler(404)
def not_found(error):
    return jsonify({"error": "Not found"}), 404

@app.errorhandler(413)
def too_large(error):
    return jsonify({"error": "Request too large"}), 413

@app.errorhandler(500)
def server_error(error):
    app.logger.exception("Internal server error")
    return jsonify({"error": "Internal server error"}), 500

if __name__ == "__main__":
    init_db()
    tm.recover_interrupted_tasks()
    print("=" * 40)
    print("QUREO SOLVER V6")
    print(f"LOCAL SERVER: http://{HOST}:{PORT}")
    print("MODE: LOCAL ONLY")
    print("=" * 40)
    app.run(host=HOST, port=PORT, debug=False, threaded=True)
