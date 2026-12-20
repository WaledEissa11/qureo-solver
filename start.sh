#!/data/data/com.termux/files/usr/bin/bash
cd ~/qureo-solver || exit 1
termux-wake-lock 2>/dev/null || true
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
echo "لو ظهر ok يبقى شغال. ngrok شغّله بـ bash tunnel.sh"
