from pathlib import Path

new_ai_worker = '''def _ai_worker(task_id, stop_event):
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

            def progress_cb(step, total, msg):
                if stop_event.is_set():
                    raise RuntimeError("Stopped by user")
                pct = min(99, int((step / total) * 100)) if total else 50
                update_task(task_id, progress=pct)
                add_log(task_id, msg)

            result = engine.generate_project(task_data, progress_cb=progress_cb)
        else:
            from ai_engine import AIEngine
            result = AIEngine().analyze_and_solve(
                instructions=task_data.get("instructions", ""),
                current_code=task_data.get("current_code", ""),
                language_hint=task_data.get("language_hint", "auto")
            )

        if stop_event.is_set():
            update_task(task_id, status="stopped")
            return
        if "error" in result:
            raise Exception(result["error"])

        add_log(task_id, "تم استلام النتيجة بنجاح وحفظها.")
        save_checkpoint(task_id, checkpoint=1, data={"result": result, "original_data": task_data}, progress=100)
        update_task(task_id, status="completed", progress=100)
        add_log(task_id, "اكتملت المهمة بنجاح.")
    except Exception as exc:
        try:
            update_task(task_id, status="failed", error=str(exc))
            add_log(task_id, f"فشل التنفيذ: {exc}")
        except Exception:
            pass
    finally:
        with TASK_LOCK:
            STOP_EVENTS.pop(task_id, None)
            RUNNING_THREADS.pop(task_id, None)
'''

tm_p = Path("task_manager.py")
code = tm_p.read_text(encoding="utf-8")
start = code.find("def _ai_worker(")
end = code.find("def _launch_task(", start if start != -1 else 0)
if start == -1 or end == -1:
    raise SystemExit("ERROR: task_manager markers not found")
code = code[:start] + new_ai_worker + "\n\n" + code[end:]

if "def start_research_task" not in code:
    code += '''

def start_research_task(task_data):
    task_id = create_task(initial_data=task_data)
    if not _launch_task(task_id):
        raise RuntimeError("Could not start research task")
    return task_id
'''
tm_p.write_text(code, encoding="utf-8")
print("✅ task_manager.py patched")

app_p = Path("app.py")
acode = app_p.read_text(encoding="utf-8")

if "/api/research" not in acode:
    route = '''@app.route("/api/research", methods=["POST"])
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


'''
    acode = acode.replace('@app.route("/api/tasks/<task_id>", methods=["GET"])', route + '@app.route("/api/tasks/<task_id>", methods=["GET"])')
    print("✅ app.py: /api/research added")

if '@app.route("/api/tasks", methods=["GET"])' not in acode:
    marker = '@app.route("/api/tasks", methods=["POST"])'
    new_route = '''@app.route("/api/tasks", methods=["GET"])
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


''' + marker
    acode = acode.replace(marker, new_route)
    print("✅ app.py: GET /api/tasks added")

app_p.write_text(acode, encoding="utf-8")
