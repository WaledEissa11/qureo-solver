from pathlib import Path

# تحديث app.py
app_p = Path("app.py")
app_t = app_p.read_text(encoding="utf-8")
if "/api/research" not in app_t:
    route = '''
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

'''
    app_t = app_t.replace('@app.route("/api/tasks/<task_id>", methods=["GET"])', route + '@app.route("/api/tasks/<task_id>", methods=["GET"])')
    app_p.write_text(app_t, encoding="utf-8")

# تحديث task_manager.py
tm_p = Path("task_manager.py")
tm_t = tm_p.read_text(encoding="utf-8")
if "start_research_task" not in tm_t:
    old_block = '''        from ai_engine import AIEngine
        engine = AIEngine()

        # تشغيل Gemini
        result = engine.analyze_and_solve(
            instructions=task_data.get("instructions", ""),
            current_code=task_data.get("current_code", ""),
            language_hint=task_data.get("language_hint", "auto")
        )'''
    new_block = '''        if task_data.get("task_type") == "research":
            from research_engine import ResearchEngine
            engine = ResearchEngine()
            result = engine.generate_project(task_data)
        else:
            from ai_engine import AIEngine
            engine = AIEngine()
            result = engine.analyze_and_solve(
                instructions=task_data.get("instructions", ""),
                current_code=task_data.get("current_code", ""),
                language_hint=task_data.get("language_hint", "auto")
            )'''
    if old_block in tm_t:
        tm_t = tm_t.replace(old_block, new_block)
    else:
        # لو النسخة مختلفة شوية نستبدل _ai_worker بالكامل ببساطة
        import re
        pattern = r"def _ai_worker\(task_id, stop_event\):.*?finally:"
        replacement = '''def _ai_worker(task_id, stop_event):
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
            result = ResearchEngine().generate_project(task_data)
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
        add_log(task_id, "تم استلام النتيجة بنجاح.")
        save_checkpoint(task_id, checkpoint=1, data={"result": result, "original_data": task_data}, progress=100)
        update_task(task_id, status="completed", progress=100)
        add_log(task_id, "اكتملت المهمة بنجاح.")
    except Exception as exc:
        try:
            update_task(task_id, status="failed", error=str(exc))
            add_log(task_id, f"فشل التنفيذ: {exc}")
        except Exception:
            pass
    finally:'''
        tm_t = re.sub(pattern, replacement, tm_t, flags=re.S)

    if "def start_research_task" not in tm_t:
        tm_t += '''

def start_research_task(task_data):
    task_id = create_task(initial_data=task_data)
    if not _launch_task(task_id):
        raise RuntimeError("Could not start research task")
    return task_id
'''
    tm_p.write_text(tm_t, encoding="utf-8")

print("PATCH DONE")
