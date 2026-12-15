from pathlib import Path

app_p = Path("app.py")
code = app_p.read_text(encoding="utf-8")

if '/api/tasks/<task_id>/docx' not in code:
    docx_route = '''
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

'''
    code = code.replace('@app.errorhandler(404)', docx_route + '@app.errorhandler(404)')
    print("✅ /api/tasks/<id>/docx added")

if '/api/research/topics' not in code:
    topics_route = '''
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

'''
    code = code.replace('@app.errorhandler(404)', topics_route + '@app.errorhandler(404)')
    print("✅ /api/research/topics added")

app_p.write_text(code, encoding="utf-8")
