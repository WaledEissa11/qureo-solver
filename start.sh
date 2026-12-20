#!/data/data/com.termux/files/usr/bin/bash
cd ~/qureo-solver || exit 1
termux-wake-lock 2>/dev/null || true

ACTIVE=$(python3 -c 'import sqlite3; db=sqlite3.connect("data/qureo_v6.db"); print(db.execute("SELECT COUNT(*) FROM tasks WHERE status=?", ("running",)).fetchone()[0])' 2>/dev/null || echo 0)
if [ "$ACTIVE" -gt 0 ]; then
  echo "Warning: $ACTIVE running task(s). Restart will kill them. Press Enter to continue or Ctrl+C to cancel."
  read -r _
fi

pkill -f "python3 app.py" 2>/dev/null
sleep 1
export QUREO_EXTRA_HOSTS="*.ngrok-free.dev,*.lhr.life"
[ -f "$HOME/.qureo_env" ] && . "$HOME/.qureo_env"
export QUREO_ALLOW_LAN=1
nohup python3 app.py > server.log 2>&1 &
sleep 3
echo "=== health ==="
curl -s -u "$QUREO_BASIC_AUTH" http://127.0.0.1:5000/health
echo ""
echo "If ok shows above, server is running. Run 'bash tunnel.sh' for ngrok."
