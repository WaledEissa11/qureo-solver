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
  echo "ERROR: Set QUREO_BASIC_AUTH=username:strong-password in .env before starting a public tunnel."
  exit 1
fi
pkill -f "python3 app.py" 2>/dev/null || true
pkill -f "python app.py" 2>/dev/null || true
pkill -f cloudflared 2>/dev/null || true
sleep 1
export QUREO_HOST=0.0.0.0
export QUREO_ALLOW_LAN=1
export QUREO_EXTRA_HOSTS="${QUREO_EXTRA_HOSTS:+$QUREO_EXTRA_HOSTS,}*.trycloudflare.com"
mkdir -p logs
nohup python3 app.py > logs/server.log 2>&1 &
sleep 2
echo ""
echo "BahthLab server started; opening Cloudflare tunnel..."
cloudflared tunnel --url "http://127.0.0.1:${QUREO_PORT:-5000}"
