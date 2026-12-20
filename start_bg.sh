#!/data/data/com.termux/files/usr/bin/bash
cd "$(dirname "$0")" || exit 1
termux-wake-lock 2>/dev/null || true
export QUREO_HOST=127.0.0.1
export QUREO_ALLOW_LAN=0
export QUREO_EXTRA_HOSTS=""
pkill -f "python3 app.py" 2>/dev/null || true
pkill -f "python app.py" 2>/dev/null || true
sleep 1
mkdir -p logs
nohup python3 app.py > logs/server.log 2>&1 &
sleep 2
echo ""
echo "BahthLab local server started"
echo "PID: $(pgrep -f 'python3 app.py' | head -1)"
echo "URL: http://127.0.0.1:${QUREO_PORT:-5000}"
echo "This script is local-only; use a protected launcher for LAN/tunnel access."
