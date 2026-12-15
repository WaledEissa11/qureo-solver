import tempfile
from pathlib import Path
import time
import json
import database

with tempfile.TemporaryDirectory() as tmp:
    database.DB_PATH = Path(tmp) / "test_e2e.db"
    database.init_db()

    import app as flask_app
    flask_app.app.config['TESTING'] = True
    client = flask_app.app.test_client()
    allowed_headers = {'Host': f'localhost:{flask_app.PORT}'}

    print("===== E2E AI TASK TEST =====")

    payload = {
        "instructions": "Write a Python code to print 'QUREO Agent is Alive!'",
        "language_hint": "python"
    }

    print("1. Sending task to API...")
    res = client.post('/api/tasks', json=payload, headers=allowed_headers)
    print("   Status:", res.status_code)
    assert res.status_code == 201
    task_id = res.json['task_id']
    print("   Task ID:", task_id)

    print("\n2. Waiting for Gemini to solve...")
    max_retries = 15
    task = None
    for i in range(max_retries):
        time.sleep(2)
        res = client.get(f'/api/tasks/{task_id}', headers=allowed_headers)
        task = res.json['task']
        print(f"   Poll {i+1}: Status={task['status']}, Progress={task['progress']}%")
        if task['status'] in ['completed', 'failed']:
            break

    print("\n3. Final Result:")
    assert task['status'] == 'completed', f"Task failed with error: {task.get('error')}"
    
    result_data = json.loads(task['checkpoint_data'])
    solution = result_data['result']
    
    print(f"   Language: {solution['language']}")
    print(f"   Solution: {solution['proposed_solution']}")
    print(f"   Confidence: {solution['confidence']}%")
    
    print("\n===== E2E TEST PASSED SUCCESSFULLY =====")
