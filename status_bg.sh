#!/data/data/com.termux/files/usr/bin/bash
PID=$(pgrep -f "python app.py" | head -1)
[ -n "$PID" ] && echo "✅ RUNNING (PID $PID) — http://127.0.0.1:5000" || echo "❌ NOT running"
