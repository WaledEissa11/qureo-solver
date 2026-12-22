#!/data/data/com.termux/files/usr/bin/bash
cd "$(dirname "$0")" || exit 1
termux-wake-lock 2>/dev/null || true

# Load the project-local environment, with legacy home config as fallback.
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

# هذا السكريبت يفعّل الوصول عبر الشبكة؛ لذلك المصادقة إلزامية.
if [ -z "${QUREO_BASIC_AUTH:-}" ]; then
  echo "ERROR: Set QUREO_BASIC_AUTH=username:strong-password in .env before enabling LAN or tunnel access."
  exit 1
fi
export QUREO_ALLOW_TUNNEL_NO_AUTH=0

ACTIVE=$(python3 -c 'import sqlite3; db=sqlite3.connect("data/qureo_v6.db"); print(db.execute("SELECT COUNT(*) FROM tasks WHERE status IN (?,?)", ("running", "stopping")).fetchone()[0])' 2>/dev/null || echo 0)
if [ "$ACTIVE" -gt 0 ]; then
  echo "Warning: $ACTIVE active task(s). Restart will interrupt them. Press Enter to continue or Ctrl+C to cancel."
  read -r _
fi

pkill -f "python3 app.py" 2>/dev/null || true
pkill -f "python app.py" 2>/dev/null || true
sleep 1
export QUREO_EXTRA_HOSTS="${QUREO_EXTRA_HOSTS:-*.ngrok-free.dev,*.lhr.life}"
export QUREO_HOST=0.0.0.0
export QUREO_ALLOW_LAN=1
mkdir -p logs
nohup python3 app.py > logs/server.log 2>&1 &
sleep 3
echo "=== health ==="
curl -fsS ${QUREO_BASIC_AUTH:+-u "$QUREO_BASIC_AUTH"} http://127.0.0.1:"${QUREO_PORT:-5000}"/health || {
  echo "Server did not become healthy; inspect logs/server.log"
  exit 1
}
echo ""
echo "Server is running. شغّل tunnel.sh عشان تطلع اللينك."
