#!/data/data/com.termux/files/usr/bin/bash
cd ~/qureo_solver_v6
termux-wake-lock 2>/dev/null || true
pkill -f "python app.py" 2>/dev/null
pkill -f cloudflared 2>/dev/null
sleep 1

export QUREO_HOST=0.0.0.0
export QUREO_ALLOW_LAN=1
export QUREO_EXTRA_HOSTS="*.trycloudflare.com"
export QUREO_BASIC_AUTH="walid:123456"

nohup python app.py > server.log 2>&1 &
sleep 2

echo ""
echo "✅ السيرفر شغال — جاري إنشاء الرابط العام..."
echo ""
cloudflared tunnel --url http://127.0.0.1:5000
