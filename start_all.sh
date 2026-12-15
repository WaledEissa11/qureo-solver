#!/data/data/com.termux/files/usr/bin/bash
cd ~/qureo_solver_v6
termux-wake-lock 2>/dev/null || true
pkill -f cloudflared 2>/dev/null
pkill -f "python app.py" 2>/dev/null
sleep 1

export QUREO_HOST=0.0.0.0
export QUREO_ALLOW_LAN=1
export QUREO_EXTRA_HOSTS="*.trycloudflare.com"
export QUREO_BASIC_AUTH="walid:123456"

nohup python app.py > server.log 2>&1 &
sleep 2

nohup cloudflared tunnel --url http://127.0.0.1:5000 > tunnel.log 2>&1 &

URL=""
for i in $(seq 1 15); do
  sleep 1
  URL=$(grep -Eo 'https://[a-z0-9-]+\.trycloudflare\.com' tunnel.log | tail -1)
  [ -n "$URL" ] && break
done

echo "✅ شغال"
echo "Local: http://127.0.0.1:5000"
if [ -n "$URL" ]; then
  echo "Public: $URL"
else
  echo "⚠️ الرابط لسه مش ظاهر — شوف آخر tunnel.log تحت"
  tail -n 15 tunnel.log
fi
