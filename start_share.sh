#!/data/data/com.termux/files/usr/bin/bash
cd "$(dirname "$0")" || exit 1   # يشتغل من أي مجلد المشروع فيه
termux-wake-lock 2>/dev/null || true
pkill -f "python app.py" 2>/dev/null
sleep 1

export QUREO_HOST=0.0.0.0
export QUREO_ALLOW_LAN=1
export QUREO_BASIC_AUTH=""   # ← غيّر الباسورد قبل التشغيل

nohup python app.py > server.log 2>&1 &
sleep 2

IP=$(python -c "import socket; s=socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.connect(('8.8.8.8',80)); print(s.getsockname()[0])" 2>/dev/null)

echo ""
echo "✅ Sharing ON"
echo "   Local  : http://127.0.0.1:5000"
echo "   Network: http://${IP:-<phone-ip>}:5000"
echo "   Login  : walid / 123456  (عدّل QUREO_BASIC_AUTH)"
echo "   Hotspot: جرّب http://192.168.43.1:5000"
echo ""
