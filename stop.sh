#!/data/data/com.termux/files/usr/bin/bash
pkill -f "python3 app.py" 2>/dev/null
pkill -f "python app.py" 2>/dev/null
pkill -f ngrok 2>/dev/null
pkill -f cloudflared 2>/dev/null
termux-wake-unlock 2>/dev/null || true
sleep 1
echo "=== اللي لسه شغال ==="
ps -A 2>/dev/null | grep -E "app\.py|ngrok|cloudflared" | grep -v grep || echo "كله اتقفل — مفيش حاجة شغالة"
echo "wake lock: اتحرر"
