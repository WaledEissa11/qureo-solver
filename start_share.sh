#!/data/data/com.termux/files/usr/bin/bash
cd "$(dirname "$0")" || exit 1
termux-wake-lock 2>/dev/null || true
if [ -f .env ]; then
  set -a
  . ./.env
  set +a
fi
# وجود .env مش معناه إن الباسورد فيه. لازم نسقط على ~/.qureo_env لو الباسورد
# لسه ناقص — مش elif، لأن elif معناها إن وجود .env بيمنع قراية الملف التاني
# حتى لو ناقص منه الباسورد، والسكربت بيقف على "الباسورد مطلوب" وهو موجود أصلًا.
if [ -z "${QUREO_BASIC_AUTH:-}" ] && [ -f "$HOME/.qureo_env" ]; then
  set -a
  . "$HOME/.qureo_env"
  set +a
fi
if [ -z "${QUREO_BASIC_AUTH:-}" ]; then
  echo "ERROR: Set QUREO_BASIC_AUTH=username:strong-password in .env before sharing."
  exit 1
fi
pkill -f "python3 app.py" 2>/dev/null || true
pkill -f "python app.py" 2>/dev/null || true
sleep 1
export QUREO_HOST=0.0.0.0
export QUREO_ALLOW_LAN=1
mkdir -p logs
nohup python3 app.py > logs/server.log 2>&1 &
sleep 2
IP=$(python3 -c "import socket; s=socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.connect(('8.8.8.8',80)); print(s.getsockname()[0])" 2>/dev/null)
echo ""
echo "LAN sharing enabled"
echo "Local: http://127.0.0.1:${QUREO_PORT:-5000}"
echo "Network: http://${IP:-<phone-ip>}:${QUREO_PORT:-5000}"
echo "Authentication is required; do not share credentials in chat or logs."
