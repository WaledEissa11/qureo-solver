#!/data/data/com.termux/files/usr/bin/bash
pkill -f "python app.py" 2>/dev/null && echo "🛑 Server stopped" || echo "Not running"
termux-wake-unlock 2>/dev/null || true
